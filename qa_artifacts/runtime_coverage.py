"""Runtime call coverage over every application module.

Runs a representative offline workload (engine search, recommend,
snapshot, metrics, evaluation, health, HTTP application calls, and
the CLI) under sys.settrace and asserts that every module in app/
executed at least one line. This complements the static import graph
check with evidence that no module is dead filler. The report goes
to --out-dir when given.
"""

import contextlib
import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
for name in ("PGHOST", "REDIS_HOST", "REQUIRE_LIVE_INFRA"):
    os.environ.pop(name, None)

APP_DIR = os.path.join(ROOT, "app")
executed = set()


def tracer(frame, event, arg):
    filename = os.path.abspath(frame.f_code.co_filename)
    if filename.startswith(APP_DIR) and filename.endswith(".py"):
        executed.add(os.path.basename(filename))
    return tracer


def workload():
    from app import cli, searchsvc
    from app.data_gen import generate_catalog
    from app.http_service import SearchApplication

    engine = searchsvc.SearchEngine(generate_catalog()["documents"])
    engine.search("wireless headphones", limit=5, now_day=120)
    engine.search("", limit=5, category="audio")
    engine.recommend(limit=5, now_day=120)
    engine.stats()
    restored = searchsvc.SearchEngine.restore(engine.snapshot())
    restored.search("trail shoes", limit=5)
    searchsvc.tokenize("The Quick, brown-fox!")
    searchsvc.ab_variant("user-1", "ranking-v2")
    searchsvc.ndcg(["a", "b"], {"a": 2.0, "b": 1.0}, 2)
    searchsvc.mrr(["x", "a"], {"a"})
    searchsvc.recall_at_k(["a", "x"], {"a", "b"}, 2)
    searchsvc.evaluate_queries(engine)
    searchsvc.catalog_overview()
    searchsvc.service_health()
    searchsvc.build_engine()
    application = SearchApplication()
    application.health()
    application.search("wireless headphones", limit=3)
    application.recommend(limit=3)
    application.list_documents()
    application.upsert_document({
        "id": "coverage-doc", "title": "coverage lamp", "body": "bright",
        "category": "office", "tags": ["lighting"], "price_cents": 100,
        "popularity": 1, "updated_day": 1})
    application.delete_document("coverage-doc")
    with contextlib.redirect_stdout(io.StringIO()):
        cli.main(["trail", "shoes"])
        cli.main(["--catalog"])
        cli.main(["--health"])


def main(argv):
    out_dir = None
    if "--out-dir" in argv:
        out_dir = argv[argv.index("--out-dir") + 1]
    modules = sorted(name for name in os.listdir(APP_DIR)
                     if name.endswith(".py"))
    sys.settrace(tracer)
    try:
        workload()
    finally:
        sys.settrace(None)
    missing = [name for name in modules if name not in executed]
    report = {"modules": modules, "executed": sorted(executed),
              "missing": missing, "coverage": (
                  (len(modules) - len(missing)) / len(modules)
                  if modules else 0.0)}
    target_dir = out_dir or os.path.join(ROOT, "qa_artifacts")
    os.makedirs(target_dir, exist_ok=True)
    with open(os.path.join(target_dir, "runtime_coverage.json"), "w",
              encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    if missing:
        print("RUNTIME_COVERAGE_FAIL missing=%s" % ",".join(missing))
        return 1
    print("RUNTIME_COVERAGE_PASS modules=%d coverage=1.0000" % len(modules))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
