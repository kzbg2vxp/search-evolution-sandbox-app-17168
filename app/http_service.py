"""HTTP front end over the search engine, store, and cache.

A ThreadingHTTPServer listens on a real TCP port and exposes health,
search, recommendation, and document write endpoints. Each request
rebuilds the engine from the document store, so writes are visible to
the next search, and the engine module is reloaded when its file
changes on disk, which keeps a bind mounted source tree authoritative
over the code baked into the image. Search results are written
through the result cache and the category set is republished after
every catalog change.
"""

import importlib
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from app.cache_store import ResultCache
from app.catalog import seed_documents
from app.config import clamp_limit, load_settings
from app.documents import category_counts
from app.errors import ValidationError, error_payload
from app.filters import describe_filters
from app.reporting import health_report, search_report
from app.store_db import DocumentStore

_ENGINE_MODULE = "app.searchsvc"
_engine_mtime = None


def _engine_class():
    """Import the engine, reloading it when the source file changed."""
    global _engine_mtime
    module = importlib.import_module(_ENGINE_MODULE)
    path = getattr(module, "__file__", None)
    if path and os.path.isfile(path):
        mtime = os.path.getmtime(path)
        if _engine_mtime is None:
            _engine_mtime = mtime
        elif mtime != _engine_mtime:
            module = importlib.reload(module)
            _engine_mtime = mtime
    return module.SearchEngine


class SearchApplication:
    """Request handling logic kept separate from the socket layer."""

    def __init__(self, settings=None, store=None, cache=None):
        self.settings = settings or load_settings()
        self.store = store or DocumentStore(self.settings)
        self.cache = cache or ResultCache(self.settings)
        self._seeded = False

    def ensure_seeded(self):
        if self._seeded:
            return 0
        self.store.ensure_schema()
        seeded = self.store.seed_if_empty(seed_documents(self.settings))
        self._publish_categories()
        self._seeded = True
        return seeded

    def _publish_categories(self):
        documents = self.store.fetch_documents()
        return self.cache.publish_categories(
            list(category_counts(documents).keys()))

    def _engine(self):
        self.ensure_seeded()
        documents = self.store.fetch_documents()
        return _engine_class()(documents), documents

    def health(self):
        self.ensure_seeded()
        report = health_report(
            self.settings, self.store.health(), self.cache.health(),
            self.store.count())
        return 200 if report["status"] == "ok" else 503, report

    def search(self, query, limit=10, category=None,
               max_price_cents=None, tags_any=None, now_day=0):
        engine, _documents = self._engine()
        rows = engine.search(
            query, limit=limit, category=category,
            max_price_cents=max_price_cents, tags_any=tags_any,
            now_day=now_day)
        self.cache.put_result(query, rows, category=category, limit=limit)
        self.store.record_event("search", detail={"query": query,
                                                  "results": len(rows)})
        report = search_report(
            query, rows,
            describe_filters(category, max_price_cents, tags_any))
        return 200, report

    def recommend(self, limit=10, now_day=0, user_history=None):
        engine, _documents = self._engine()
        rows = engine.recommend(user_history=user_history, limit=limit,
                                now_day=now_day)
        return 200, {"results": rows, "result_count": len(rows)}

    def list_documents(self):
        self.ensure_seeded()
        documents = self.store.fetch_documents()
        return 200, {"documents": documents, "count": len(documents),
                     "categories": self.cache.categories()}

    def upsert_document(self, payload):
        self.ensure_seeded()
        entry = self.store.upsert_document(payload)
        self.cache.invalidate()
        self._publish_categories()
        return 200, {"document": entry, "documents": self.store.count()}

    def delete_document(self, doc_id):
        self.ensure_seeded()
        removed = self.store.delete_document(doc_id)
        if removed:
            self.cache.invalidate()
            self._publish_categories()
        return (200 if removed else 404), {
            "removed": removed, "id": doc_id,
            "documents": self.store.count()}


def _int_param(params, name, default=None):
    raw = params.get(name, [None])[0]
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        raise ValidationError("%s must be an integer" % name)


def make_handler(application):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            sys.stderr.write("http %s\n" % (fmt % args))

        def _send(self, status, payload):
            body = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _dispatch(self, method):
            parsed = urlparse(self.path)
            params = parse_qs(parsed.query)
            try:
                if method == "GET" and parsed.path == "/health":
                    status, payload = application.health()
                elif method == "GET" and parsed.path == "/search":
                    tags = params.get("tags", [""])[0]
                    status, payload = application.search(
                        params.get("q", [""])[0],
                        limit=clamp_limit(
                            _int_param(params, "limit", 10),
                            application.settings),
                        category=params.get("category", [None])[0] or None,
                        max_price_cents=_int_param(params, "max_price_cents"),
                        tags_any=[t for t in tags.split(",") if t] or None,
                        now_day=_int_param(params, "now_day", 0))
                elif method == "GET" and parsed.path == "/recommend":
                    status, payload = application.recommend(
                        limit=clamp_limit(
                            _int_param(params, "limit", 10),
                            application.settings),
                        now_day=_int_param(params, "now_day", 0))
                elif method == "GET" and parsed.path == "/documents":
                    status, payload = application.list_documents()
                elif method == "POST" and parsed.path == "/documents":
                    length = int(self.headers.get("Content-Length", 0))
                    raw = self.rfile.read(length) if length else b"{}"
                    status, payload = application.upsert_document(
                        json.loads(raw.decode("utf-8")))
                elif method == "DELETE" and parsed.path.startswith(
                        "/documents/"):
                    status, payload = application.delete_document(
                        parsed.path[len("/documents/"):])
                else:
                    status, payload = 404, {"error": "not_found",
                                            "path": parsed.path}
            except Exception as exc:
                status, payload = error_payload(exc)
            self._send(status, payload)

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

        def do_DELETE(self):
            self._dispatch("DELETE")

    return Handler


def serve(settings=None):
    settings = settings or load_settings()
    application = SearchApplication(settings)
    application.ensure_seeded()
    server = ThreadingHTTPServer(
        (settings.http_host, settings.http_port), make_handler(application))
    sys.stderr.write("listening on %s:%d\n" % (
        settings.http_host, settings.http_port))
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(serve())
