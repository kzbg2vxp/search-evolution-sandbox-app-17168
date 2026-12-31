"""Command line entrypoint for the search service.

With no flags it searches the seeded catalog and prints JSON results
for a query argument. The serve flag starts the HTTP service, the
health flag prints the store and cache health report, and the catalog
flag prints seed catalog statistics. All paths run offline against
the synthetic fixture unless database and cache hosts are configured.
"""

import json
import sys

from app.cache_store import ResultCache
from app.catalog import load_catalog, seed_documents
from app.config import load_settings
from app.data_gen import catalog_summary, generate_queries
from app.filters import describe_filters
from app.http_service import SearchApplication, serve
from app.reporting import catalog_report, health_report, search_report
from app.searchsvc import SearchEngine, service_health
from app.store_db import DocumentStore


def _print(payload):
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    settings = load_settings()
    if argv and argv[0] == "--serve":
        return serve(settings)
    if argv and argv[0] == "--health":
        return _print(service_health(settings))
    if argv and argv[0] == "--catalog":
        documents = seed_documents(settings)
        return _print({"summary": catalog_summary(load_catalog(settings)),
                       "report": catalog_report(documents),
                       "queries": generate_queries()})
    if argv and argv[0] == "--app-health":
        application = SearchApplication(
            settings, DocumentStore(settings), ResultCache(settings))
        _status, payload = application.health()
        return _print(payload)
    query = " ".join(argv) if argv else "wireless headphones"
    documents = seed_documents(settings)
    engine = SearchEngine(documents)
    rows = engine.search(query, limit=5)
    report = search_report(query, rows, describe_filters())
    return _print({"query": query, "results": rows,
                   "categories": report["categories"]})


if __name__ == "__main__":
    raise SystemExit(main())
