"""Live integration checks against real PostgreSQL, Redis, and HTTP.

These tests run only when the compose stack provides the services,
signalled by REQUIRE_LIVE_INFRA=1 or a configured PGHOST. They talk
to the database with the native pg8000 driver, to the cache with the
native redis client, and to the api service over real TCP HTTP, so a
passing run proves the whole stack rather than any in process stand
in. Every write uses unique ids and cleans up after itself, and
assertions use deltas where a reused stack could already hold state.
"""

import json
import os
import time
import unittest
import urllib.error
import urllib.request
import uuid

LIVE = os.environ.get("REQUIRE_LIVE_INFRA") == "1" or bool(
    os.environ.get("PGHOST"))
API_BASE = os.environ.get("API_BASE_URL", "http://api:8080")


def http_json(method, path, payload=None, timeout=10):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        API_BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(
                response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def wait_for_health(deadline_seconds=60):
    deadline = time.time() + deadline_seconds
    last = None
    while time.time() < deadline:
        try:
            status, payload = http_json("GET", "/health", timeout=5)
            if status == 200 and payload.get("status") == "ok":
                return payload
            last = (status, payload)
        except Exception as exc:
            last = exc
        time.sleep(1.0)
    raise AssertionError("api health never became ok: %r" % (last,))


@unittest.skipUnless(LIVE, "live infrastructure not configured")
class TestLiveIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pg8000.dbapi
        import redis
        cls.pg = pg8000.dbapi
        cls.redis_lib = redis
        cls.health = wait_for_health()

    def pg_connect(self):
        deadline = time.time() + 30
        last = None
        while time.time() < deadline:
            try:
                return self.pg.connect(
                    host=os.environ.get("PGHOST", "db"),
                    port=int(os.environ.get("PGPORT", "5432")),
                    user=os.environ.get("PGUSER", "search_lab"),
                    password=os.environ.get("PGPASSWORD", "search_lab_pw"),
                    database=os.environ.get("PGDATABASE", "search_lab"),
                    timeout=5, ssl_context=False)
            except Exception as exc:
                last = exc
                time.sleep(0.5)
        raise AssertionError("postgres connect failed: %r" % (last,))

    def redis_client(self):
        return self.redis_lib.Redis(
            host=os.environ.get("REDIS_HOST", "cache"),
            port=int(os.environ.get("REDIS_PORT", "6379")),
            socket_connect_timeout=5, socket_timeout=5,
            decode_responses=True)

    def test_health_reports_real_backends(self):
        self.assertEqual(self.health["status"], "ok")
        self.assertEqual(self.health["database"]["backend"], "postgres")
        self.assertTrue(self.health["database"]["ok"])
        self.assertEqual(self.health["cache"]["backend"], "redis")
        self.assertTrue(self.health["cache"]["ok"])
        self.assertGreaterEqual(self.health["documents"], 60)

    def test_postgres_schema_and_seed_rows(self):
        connection = self.pg_connect()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "SELECT table_name FROM information_schema.tables"
                    " WHERE table_schema = 'public'")
                tables = {row[0] for row in list(cursor.fetchall())}
                self.assertTrue(
                    {"search_documents", "search_events", "catalog_meta"}
                    <= tables)
                cursor.execute(
                    "SELECT data_type FROM information_schema.columns"
                    " WHERE table_name = 'search_documents'"
                    " AND column_name = 'payload'")
                self.assertEqual(cursor.fetchone()[0], "jsonb")
                cursor.execute("SELECT COUNT(*) FROM search_documents")
                self.assertGreaterEqual(int(cursor.fetchone()[0]), 60)
                cursor.execute(
                    "SELECT id FROM search_documents WHERE id = %s",
                    ("missing-" + uuid.uuid4().hex,))
                self.assertEqual(list(cursor.fetchall()), [])
                cursor.execute("SELECT 1")
                self.assertEqual(cursor.fetchone()[0], 1)
            finally:
                cursor.close()
        finally:
            connection.close()

    def test_redis_keys_ttl_and_command_growth(self):
        status, payload = http_json(
            "GET", "/search?q=wireless%20headphones&limit=5")
        self.assertEqual(status, 200)
        self.assertTrue(payload["results"])
        self.assertEqual(payload["results"][0]["category"], "audio")
        client = self.redis_client()
        try:
            self.assertTrue(client.ping())
            keys = list(client.scan_iter(match="search:result:*"))
            self.assertTrue(keys, "search result was not cached in redis")
            self.assertGreater(client.ttl(keys[0]), 0)
            categories = client.smembers("search:categories")
            self.assertIn("audio", categories)
            before = int(client.info("stats")["total_commands_processed"])
            probe = "search:probe:" + uuid.uuid4().hex
            client.setex(probe, 30, "probe")
            self.assertEqual(client.get(probe), "probe")
            self.assertGreater(client.ttl(probe), 0)
            client.delete(probe)
            after = int(client.info("stats")["total_commands_processed"])
            self.assertGreater(after, before)
        finally:
            client.close()

    def test_http_write_search_delete_roundtrip(self):
        suffix = uuid.uuid4().hex[:12]
        doc_id = "live-" + suffix
        document = {
            "id": doc_id,
            "title": "zephyrquill wireless headphones",
            "body": "zephyrquill studio sound with deep bass",
            "category": "audio",
            "tags": ["zephyrquill", "bluetooth"],
            "price_cents": 12345,
            "popularity": 999,
            "updated_day": 119,
        }
        try:
            status, payload = http_json("POST", "/documents", document)
            self.assertEqual(status, 200, payload)
            status, payload = http_json(
                "GET", "/search?q=zephyrquill&limit=5")
            self.assertEqual(status, 200)
            self.assertTrue(payload["results"])
            self.assertEqual(payload["results"][0]["id"], doc_id)
            connection = self.pg_connect()
            try:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        "SELECT payload FROM search_documents WHERE id = %s",
                        (doc_id,))
                    row = cursor.fetchone()
                    self.assertIsNotNone(row)
                    stored = row[0]
                    if isinstance(stored, str):
                        stored = json.loads(stored)
                    self.assertEqual(stored["title"], document["title"])
                finally:
                    cursor.close()
            finally:
                connection.close()
        finally:
            http_json("DELETE", "/documents/" + doc_id)
        status, payload = http_json("GET", "/search?q=zephyrquill&limit=5")
        self.assertEqual(status, 200)
        self.assertNotIn(doc_id, [row["id"] for row in payload["results"]])

    def test_live_ranking_title_beats_body(self):
        suffix = uuid.uuid4().hex[:12]
        body_doc = {
            "id": "aaa-live-body-" + suffix,
            "title": "plain storage crate",
            "body": "quillfeather notes for the workshop shelf",
            "category": "office", "tags": ["storage"],
            "price_cents": 1000, "popularity": 10, "updated_day": 50,
        }
        title_doc = {
            "id": "zzz-live-title-" + suffix,
            "title": "quillfeather desk lamp",
            "body": "warm light for the workshop shelf",
            "category": "office", "tags": ["lighting"],
            "price_cents": 1000, "popularity": 10, "updated_day": 50,
        }
        try:
            for document in (body_doc, title_doc):
                status, payload = http_json("POST", "/documents", document)
                self.assertEqual(status, 200, payload)
            status, payload = http_json(
                "GET", "/search?q=quillfeather&limit=5")
            self.assertEqual(status, 200)
            ids = [row["id"] for row in payload["results"]]
            self.assertIn(title_doc["id"], ids)
            self.assertIn(body_doc["id"], ids)
            self.assertLess(ids.index(title_doc["id"]),
                            ids.index(body_doc["id"]))
        finally:
            http_json("DELETE", "/documents/" + body_doc["id"])
            http_json("DELETE", "/documents/" + title_doc["id"])


if __name__ == "__main__":
    unittest.main()
