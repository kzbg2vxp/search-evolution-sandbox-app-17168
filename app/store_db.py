"""Document persistence backed by PostgreSQL when configured.

When PGHOST is set the store talks to a real PostgreSQL server through
the pg8000 DB-API driver: documents land in the search_documents table
with their full payload as jsonb, writes run in transactions, and
connections close in finally blocks on every path. Without a host the
same interface keeps documents in process memory so offline unit runs
exercise identical call paths.
"""

import json
import time

from app.config import load_settings
from app.documents import clone_document, normalize_document
from app.errors import StorageError

try:
    import pg8000.dbapi as pg_dbapi
except ImportError:
    pg_dbapi = None

SCHEMA_STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS search_documents ("
    " id TEXT PRIMARY KEY, category TEXT NOT NULL,"
    " price_cents INTEGER NOT NULL, popularity INTEGER NOT NULL,"
    " updated_day INTEGER NOT NULL, payload JSONB NOT NULL,"
    " recorded_at TIMESTAMPTZ NOT NULL DEFAULT now())",
    "CREATE TABLE IF NOT EXISTS search_events ("
    " id BIGSERIAL PRIMARY KEY, event_kind TEXT NOT NULL,"
    " document_id TEXT, detail JSONB NOT NULL DEFAULT '{}'::jsonb,"
    " recorded_at TIMESTAMPTZ NOT NULL DEFAULT now())",
    "CREATE TABLE IF NOT EXISTS catalog_meta ("
    " key TEXT PRIMARY KEY, value JSONB NOT NULL,"
    " recorded_at TIMESTAMPTZ NOT NULL DEFAULT now())",
    "CREATE INDEX IF NOT EXISTS idx_search_documents_category"
    " ON search_documents (category)",
    "CREATE INDEX IF NOT EXISTS idx_search_events_kind"
    " ON search_events (event_kind)",
)


def _connect_once(settings):
    if pg_dbapi is None:
        raise StorageError("pg8000 driver is not installed")
    return pg_dbapi.connect(
        host=settings.pg_host,
        port=settings.pg_port,
        user=settings.pg_user,
        password=settings.pg_password,
        database=settings.pg_database,
        timeout=5,
        ssl_context=False,
    )


def _connect(settings, attempts=8):
    """Connect with bounded backoff for container startup ordering."""
    last_error = None
    for attempt in range(attempts):
        try:
            return _connect_once(settings)
        except StorageError:
            raise
        except Exception as exc:
            last_error = exc
            if attempt + 1 < attempts:
                time.sleep(min(0.5 * (2 ** attempt), 4.0))
    raise StorageError("database connect failed") from last_error


class DocumentStore:
    """Document CRUD over PostgreSQL or an in process fallback."""

    def __init__(self, settings=None):
        self.settings = settings or load_settings()
        self._memory = {}
        self._memory_events = []

    @property
    def backend(self):
        return "postgres" if self.settings.live_database else "memory"

    def _run(self, work, attempts=8):
        connection = None
        try:
            connection = _connect(self.settings, attempts=attempts)
            cursor = connection.cursor()
            try:
                for statement in SCHEMA_STATEMENTS:
                    cursor.execute(statement)
                result = work(cursor)
                connection.commit()
                return result
            finally:
                cursor.close()
        except StorageError:
            raise
        except Exception as exc:
            if connection is not None:
                try:
                    connection.rollback()
                except Exception:
                    pass
            raise StorageError("database operation failed") from exc
        finally:
            if connection is not None:
                connection.close()

    def ensure_schema(self):
        if not self.settings.live_database:
            return {"backend": "memory", "tables": 3}
        self._run(lambda cursor: None)
        return {"backend": "postgres", "tables": 3}

    def health(self):
        if not self.settings.live_database:
            return {"ok": True, "backend": "memory",
                    "documents": len(self._memory)}
        try:
            def probe(cursor):
                cursor.execute("SELECT 1")
                row = cursor.fetchone()
                cursor.execute("SELECT COUNT(*) FROM search_documents")
                count_row = cursor.fetchone()
                return bool(row) and row[0] == 1, int(count_row[0])
            ok, count = self._run(probe, attempts=3)
            return {"ok": ok, "backend": "postgres", "documents": count}
        except StorageError as exc:
            return {"ok": False, "backend": "postgres", "error": str(exc)}

    def upsert_document(self, doc):
        entry = normalize_document(doc)
        if not self.settings.live_database:
            self._memory[entry["id"]] = clone_document(entry)
            return clone_document(entry)

        def work(cursor):
            cursor.execute(
                "INSERT INTO search_documents"
                " (id, category, price_cents, popularity, updated_day, payload)"
                " VALUES (%s, %s, %s, %s, %s, %s::jsonb)"
                " ON CONFLICT (id) DO UPDATE SET"
                " category = EXCLUDED.category,"
                " price_cents = EXCLUDED.price_cents,"
                " popularity = EXCLUDED.popularity,"
                " updated_day = EXCLUDED.updated_day,"
                " payload = EXCLUDED.payload",
                (entry["id"], entry["category"], entry["price_cents"],
                 entry["popularity"], entry["updated_day"],
                 json.dumps(entry, sort_keys=True)))
            cursor.execute(
                "INSERT INTO search_events (event_kind, document_id, detail)"
                " VALUES (%s, %s, %s::jsonb)",
                ("upsert", entry["id"],
                 json.dumps({"category": entry["category"]})))
            return clone_document(entry)
        return self._run(work)

    def upsert_many(self, documents):
        entries = [normalize_document(doc) for doc in documents]
        if not self.settings.live_database:
            for entry in entries:
                self._memory[entry["id"]] = clone_document(entry)
            return len(entries)

        def work(cursor):
            for entry in entries:
                cursor.execute(
                    "INSERT INTO search_documents"
                    " (id, category, price_cents, popularity, updated_day,"
                    " payload) VALUES (%s, %s, %s, %s, %s, %s::jsonb)"
                    " ON CONFLICT (id) DO UPDATE SET"
                    " category = EXCLUDED.category,"
                    " price_cents = EXCLUDED.price_cents,"
                    " popularity = EXCLUDED.popularity,"
                    " updated_day = EXCLUDED.updated_day,"
                    " payload = EXCLUDED.payload",
                    (entry["id"], entry["category"], entry["price_cents"],
                     entry["popularity"], entry["updated_day"],
                     json.dumps(entry, sort_keys=True)))
            return len(entries)
        return self._run(work)

    def fetch_documents(self):
        if not self.settings.live_database:
            return [clone_document(self._memory[key])
                    for key in sorted(self._memory)]

        def work(cursor):
            cursor.execute(
                "SELECT payload FROM search_documents ORDER BY id")
            rows = list(cursor.fetchall())
            documents = []
            for row in rows:
                payload = row[0]
                if isinstance(payload, str):
                    payload = json.loads(payload)
                documents.append(normalize_document(payload))
            return documents
        return self._run(work)

    def fetch_document(self, doc_id):
        if not self.settings.live_database:
            entry = self._memory.get(doc_id)
            return clone_document(entry) if entry else None

        def work(cursor):
            cursor.execute(
                "SELECT payload FROM search_documents WHERE id = %s",
                (doc_id,))
            row = cursor.fetchone()
            if not row:
                return None
            payload = row[0]
            if isinstance(payload, str):
                payload = json.loads(payload)
            return normalize_document(payload)
        return self._run(work)

    def delete_document(self, doc_id):
        if not self.settings.live_database:
            return self._memory.pop(doc_id, None) is not None

        def work(cursor):
            cursor.execute(
                "DELETE FROM search_documents WHERE id = %s", (doc_id,))
            removed = cursor.rowcount
            cursor.execute(
                "INSERT INTO search_events (event_kind, document_id, detail)"
                " VALUES (%s, %s, %s::jsonb)",
                ("delete", doc_id, json.dumps({"removed": removed})))
            return removed > 0
        return self._run(work)

    def count(self):
        if not self.settings.live_database:
            return len(self._memory)

        def work(cursor):
            cursor.execute("SELECT COUNT(*) FROM search_documents")
            return int(cursor.fetchone()[0])
        return self._run(work)

    def seed_if_empty(self, documents):
        if self.count() > 0:
            return 0
        return self.upsert_many(documents)

    def record_event(self, kind, document_id=None, detail=None):
        if not self.settings.live_database:
            self._memory_events.append(
                {"kind": kind, "document_id": document_id,
                 "detail": detail or {}})
            return len(self._memory_events)

        def work(cursor):
            cursor.execute(
                "INSERT INTO search_events (event_kind, document_id, detail)"
                " VALUES (%s, %s, %s::jsonb)",
                (kind, document_id, json.dumps(detail or {})))
            cursor.execute("SELECT COUNT(*) FROM search_events")
            return int(cursor.fetchone()[0])
        return self._run(work)
