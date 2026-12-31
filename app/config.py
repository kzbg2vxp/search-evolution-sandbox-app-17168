"""Runtime configuration read from the environment.

One Settings object carries every tunable the service needs: ranking
weights, matching thresholds, persistence endpoints, and HTTP binding.
Values come from environment variables with conservative defaults so the
same code runs in a bare checkout, in the solve container, and in the
full compose stack where the database and cache hosts are injected.
"""

import os

from app.errors import ConfigurationError

FIELD_WEIGHTS = {"title": 5.0, "tags": 3.0, "body": 1.0}
STOPWORD_MIN_LENGTH = 2
PREFIX_MIN_LENGTH = 3
TYPO_MIN_LENGTH = 5
HISTORY_HALF_LIFE_DAYS = 14.0
DEFAULT_LIMIT = 10
MAX_LIMIT = 500
CACHE_TTL_SECONDS = 60


def _env_int(env, name, default):
    raw = env.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        raise ConfigurationError("%s must be an integer" % name)


def _env_float(env, name, default):
    raw = env.get(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        raise ConfigurationError("%s must be a number" % name)


class Settings:
    """Resolved service settings with a plain attribute surface."""

    def __init__(self, env=None):
        env = dict(os.environ if env is None else env)
        self.pg_host = env.get("PGHOST") or None
        self.pg_port = _env_int(env, "PGPORT", 5432)
        self.pg_user = env.get("PGUSER", "search_lab")
        self.pg_password = env.get("PGPASSWORD", "search_lab_pw")
        self.pg_database = env.get("PGDATABASE", "search_lab")
        self.redis_host = env.get("REDIS_HOST") or None
        self.redis_port = _env_int(env, "REDIS_PORT", 6379)
        self.http_host = env.get("HTTP_HOST", "0.0.0.0")
        self.http_port = _env_int(env, "HTTP_PORT", 8080)
        self.require_live_infra = env.get("REQUIRE_LIVE_INFRA") == "1"
        self.fixtures_dir = env.get("FIXTURES_DIR") or None
        self.field_weights = dict(FIELD_WEIGHTS)
        self.prefix_min_length = _env_int(
            env, "SEARCH_PREFIX_MIN_LENGTH", PREFIX_MIN_LENGTH)
        self.typo_min_length = _env_int(
            env, "SEARCH_TYPO_MIN_LENGTH", TYPO_MIN_LENGTH)
        self.history_half_life_days = _env_float(
            env, "SEARCH_HISTORY_HALF_LIFE_DAYS", HISTORY_HALF_LIFE_DAYS)
        self.cache_ttl_seconds = _env_int(
            env, "SEARCH_CACHE_TTL_SECONDS", CACHE_TTL_SECONDS)
        self.default_limit = _env_int(env, "SEARCH_DEFAULT_LIMIT", DEFAULT_LIMIT)
        self.max_limit = _env_int(env, "SEARCH_MAX_LIMIT", MAX_LIMIT)
        self.validate()

    def validate(self):
        if not 1 <= self.pg_port <= 65535:
            raise ConfigurationError("PGPORT out of range")
        if not 1 <= self.redis_port <= 65535:
            raise ConfigurationError("REDIS_PORT out of range")
        if not 1 <= self.http_port <= 65535:
            raise ConfigurationError("HTTP_PORT out of range")
        if self.history_half_life_days <= 0:
            raise ConfigurationError("history half life must be positive")
        if self.cache_ttl_seconds < 1:
            raise ConfigurationError("cache ttl must be positive")
        if self.default_limit < 1 or self.max_limit < self.default_limit:
            raise ConfigurationError("limit settings are inconsistent")
        return self

    @property
    def live_database(self):
        return bool(self.pg_host)

    @property
    def live_cache(self):
        return bool(self.redis_host)

    def public_summary(self):
        """Settings safe to print in logs and health responses."""
        return {
            "pg_host": self.pg_host,
            "pg_port": self.pg_port,
            "pg_database": self.pg_database,
            "redis_host": self.redis_host,
            "redis_port": self.redis_port,
            "http_host": self.http_host,
            "http_port": self.http_port,
            "require_live_infra": self.require_live_infra,
            "field_weights": dict(self.field_weights),
            "prefix_min_length": self.prefix_min_length,
            "typo_min_length": self.typo_min_length,
            "history_half_life_days": self.history_half_life_days,
            "cache_ttl_seconds": self.cache_ttl_seconds,
        }


def load_settings(env=None):
    return Settings(env)


def clamp_limit(limit, settings=None):
    """Normalize a caller limit against the configured bounds."""
    settings = settings or load_settings()
    if limit is None:
        return settings.default_limit
    if isinstance(limit, bool) or not isinstance(limit, int):
        return settings.default_limit
    if limit <= 0:
        return 0
    return min(limit, settings.max_limit)
