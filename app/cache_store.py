"""Result cache backed by Redis when configured.

When REDIS_HOST is set the cache talks to a real Redis server through
the redis client library: search results are stored with SETEX, the
category index is a Redis set maintained with SADD, and health is a
real PING over TCP. Without a host the same interface keeps entries in
process memory with the same expiry semantics for offline runs.
Clients close in finally blocks on every path.
"""

import hashlib
import json
import time

from app.config import load_settings
from app.errors import CacheError

try:
    import redis as redis_lib
except ImportError:
    redis_lib = None

CATEGORY_KEY = "search:categories"
RESULT_PREFIX = "search:result:"


def result_key(query, category=None, limit=10):
    raw = "%s|%s|%s" % (query, category or "", limit)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
    return RESULT_PREFIX + digest


class ResultCache:
    """Search result and category cache over Redis or memory."""

    def __init__(self, settings=None):
        self.settings = settings or load_settings()
        self._memory = {}
        self._memory_categories = set()

    @property
    def backend(self):
        return "redis" if self.settings.live_cache else "memory"

    def _client(self):
        if redis_lib is None:
            raise CacheError("redis driver is not installed")
        return redis_lib.Redis(
            host=self.settings.redis_host,
            port=self.settings.redis_port,
            socket_connect_timeout=5,
            socket_timeout=5,
            decode_responses=True,
        )

    def _run(self, work, attempts=6):
        last_error = None
        for attempt in range(attempts):
            client = None
            try:
                client = self._client()
                return work(client)
            except CacheError:
                raise
            except Exception as exc:
                last_error = exc
                if attempt + 1 < attempts:
                    time.sleep(min(0.5 * (2 ** attempt), 4.0))
            finally:
                if client is not None:
                    try:
                        client.close()
                    except Exception:
                        pass
        raise CacheError("cache operation failed") from last_error

    def health(self):
        if not self.settings.live_cache:
            return {"ok": True, "backend": "memory",
                    "entries": len(self._memory)}
        try:
            pong = self._run(lambda client: client.ping(), attempts=3)
            return {"ok": bool(pong), "backend": "redis"}
        except CacheError as exc:
            return {"ok": False, "backend": "redis", "error": str(exc)}

    def put_result(self, query, rows, category=None, limit=10, ttl=None):
        key = result_key(query, category, limit)
        ttl = ttl or self.settings.cache_ttl_seconds
        payload = json.dumps(rows, sort_keys=True)
        if not self.settings.live_cache:
            self._memory[key] = (time.time() + ttl, payload)
            return key
        self._run(lambda client: client.setex(key, ttl, payload))
        return key

    def get_result(self, query, category=None, limit=10):
        key = result_key(query, category, limit)
        if not self.settings.live_cache:
            entry = self._memory.get(key)
            if entry is None:
                return None
            expires, payload = entry
            if time.time() > expires:
                del self._memory[key]
                return None
            return json.loads(payload)
        payload = self._run(lambda client: client.get(key))
        return json.loads(payload) if payload else None

    def invalidate(self, query=None, category=None, limit=10):
        if query is None:
            if not self.settings.live_cache:
                removed = len(self._memory)
                self._memory.clear()
                return removed
            def clear(client):
                keys = list(client.scan_iter(match=RESULT_PREFIX + "*"))
                if keys:
                    client.delete(*keys)
                return len(keys)
            return self._run(clear)
        key = result_key(query, category, limit)
        if not self.settings.live_cache:
            return 1 if self._memory.pop(key, None) is not None else 0
        return int(self._run(lambda client: client.delete(key)))

    def publish_categories(self, categories):
        values = sorted({str(value) for value in categories if value})
        if not self.settings.live_cache:
            self._memory_categories = set(values)
            return sorted(self._memory_categories)

        def work(client):
            client.delete(CATEGORY_KEY)
            if values:
                client.sadd(CATEGORY_KEY, *values)
            return sorted(client.smembers(CATEGORY_KEY))
        return self._run(work)

    def categories(self):
        if not self.settings.live_cache:
            return sorted(self._memory_categories)
        return sorted(self._run(
            lambda client: client.smembers(CATEGORY_KEY)))

    def ttl_of(self, key):
        if not self.settings.live_cache:
            entry = self._memory.get(key)
            if entry is None:
                return -2
            return max(0, int(entry[0] - time.time()))
        return int(self._run(lambda client: client.ttl(key)))
