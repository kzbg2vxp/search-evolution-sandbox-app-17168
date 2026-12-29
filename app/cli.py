"""Command line entrypoint: search the seeded catalog and print JSON."""

import json
import os
import sys

from app.searchsvc import SearchEngine

_CATALOG = os.path.join(os.path.dirname(__file__), "catalog.json")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    query = " ".join(argv) if argv else "wireless headphones"
    with open(_CATALOG, "r", encoding="utf-8") as handle:
        catalog = json.load(handle)
    engine = SearchEngine(catalog["documents"])
    print(json.dumps({"query": query, "results": engine.search(query, limit=5)},
                     indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
