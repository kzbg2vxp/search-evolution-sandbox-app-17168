"""Scale benchmark for the reference implementation.

Builds a 5000 document synthetic catalog with the seeded generator, applies
the reference patch in a temporary copy, and measures index build time,
query latency percentiles over 200 mixed queries, recommendation latency,
and snapshot size. Writes qa_artifacts/benchmark_report.json.
"""

import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUERIES = ["wireless headphones", "trail shoes", "cast iron skillet",
           "ergonomic chair", "yoga mat", "headphons", "wireles speaker",
           "rain jacket", "espresso maker", "mechanical keyboard"]


def percentile(values, pct):
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round(pct / 100.0 * len(ordered))) - 1)
    return ordered[max(0, index)]


def main():
    with tempfile.TemporaryDirectory(prefix="benchmark-") as tmp:
        shutil.copytree(os.path.join(ROOT, "app"), os.path.join(tmp, "app"))
        applied = subprocess.run(
            [sys.executable, os.path.join(ROOT, "solution", "apply_patch.py"),
             os.path.join(ROOT, "solution", "reference.patch")],
            cwd=tmp, capture_output=True, text=True)
        if applied.returncode != 0:
            print("BENCHMARK_FAIL patch: " + applied.stderr.strip())
            return 1
        sys.path.insert(0, tmp)
        for module in list(sys.modules):
            if module == "app" or module.startswith("app."):
                del sys.modules[module]
        from app.data_gen import generate_catalog
        from app.searchsvc import SearchEngine

        documents = generate_catalog(5000)["documents"]
        start = time.time()
        engine = SearchEngine(documents)
        build_sec = time.time() - start

        latencies_ms = []
        for repeat in range(20):
            for query in QUERIES:
                start = time.time()
                results = engine.search(query, limit=10, now_day=120)
                latencies_ms.append((time.time() - start) * 1000)
                assert results, query
        history = [{"doc_id": documents[0]["id"], "day": 120}] * 3
        start = time.time()
        for _ in range(50):
            engine.recommend(user_history=history, limit=10, now_day=120)
        recommend_ms = (time.time() - start) * 1000 / 50.0
        start = time.time()
        snapshot = engine.snapshot()
        snapshot_bytes = len(json.dumps(snapshot).encode())
        snapshot_sec = time.time() - start
        restored = SearchEngine.restore(json.loads(json.dumps(snapshot)))
        assert [r["id"] for r in restored.search("wireless headphones")] == \
               [r["id"] for r in engine.search("wireless headphones")]

    report = {
        "documents": 5000,
        "queries_run": len(latencies_ms),
        "index_build_sec": round(build_sec, 3),
        "query_latency_ms_mean": round(statistics.mean(latencies_ms), 3),
        "query_latency_ms_p50": round(percentile(latencies_ms, 50), 3),
        "query_latency_ms_p95": round(percentile(latencies_ms, 95), 3),
        "recommend_latency_ms_mean": round(recommend_ms, 3),
        "snapshot_bytes": snapshot_bytes,
        "snapshot_sec": round(snapshot_sec, 3),
        "restore_search_matches": True,
    }
    with open(os.path.join(ROOT, "qa_artifacts", "benchmark_report.json"), "w",
              encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print("BENCHMARK documents=5000 build_sec=%.3f p50_ms=%.3f p95_ms=%.3f "
          "recommend_ms=%.3f snapshot_bytes=%d"
          % (build_sec, report["query_latency_ms_p50"],
             report["query_latency_ms_p95"], recommend_ms, snapshot_bytes))
    print("BENCHMARK_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
