"""Offline relevance evaluation across baseline, reference, and alternative.

Judged gains are derived from the seeded catalog itself: a document whose
title contains every query token has gain 3, one token gain 2, and a tag or
body only match gain 1. Mean nDCG at 10, MRR, and recall at 10 are measured
for each implementation in a fresh temporary copy and written to
qa_artifacts/evaluation_report.json.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUERIES = ["wireless headphones", "trail running shoes", "cast iron skillet",
           "ergonomic desk chair", "yoga mat", "portable speaker",
           "rain jacket", "espresso maker", "mechanical keyboard",
           "resistance band", "solar lantern", "electric kettle"]


def judged_gains(documents, query, tokenize):
    tokens = set(tokenize(query))
    gains = {}
    for doc in documents:
        title_tokens = set(tokenize(doc["title"]))
        other_tokens = set(tokenize(doc["body"] + " " + " ".join(doc["tags"])))
        if tokens and tokens <= title_tokens:
            gains[doc["id"]] = 3.0
        elif tokens & title_tokens:
            gains[doc["id"]] = 2.0
        elif tokens & other_tokens:
            gains[doc["id"]] = 1.0
    return gains


def evaluate(label, patch_name):
    with tempfile.TemporaryDirectory(prefix="evaluation-") as tmp:
        shutil.copytree(os.path.join(ROOT, "app"), os.path.join(tmp, "app"))
        if patch_name:
            applied = subprocess.run(
                [sys.executable, os.path.join(ROOT, "solution", "apply_patch.py"),
                 os.path.join(ROOT, "solution", patch_name)],
                cwd=tmp, capture_output=True, text=True)
            if applied.returncode != 0:
                raise RuntimeError(applied.stderr)
        sys.path.insert(0, tmp)
        for module in list(sys.modules):
            if module == "app" or module.startswith("app."):
                del sys.modules[module]
        from app.data_gen import generate_catalog
        from app.searchsvc import SearchEngine, mrr, ndcg, recall_at_k, tokenize
        documents = generate_catalog()["documents"]
        engine = SearchEngine(documents)
        totals = {"ndcg_at_10": 0.0, "mrr": 0.0, "recall_at_10": 0.0}
        for query in QUERIES:
            gains = judged_gains(documents, query, tokenize)
            relevant = {doc_id for doc_id, gain in gains.items() if gain >= 2.0}
            ranked = [row["id"] for row in engine.search(query, limit=10,
                                                         now_day=120)]
            totals["ndcg_at_10"] += ndcg(ranked, gains, 10)
            totals["mrr"] += mrr(ranked, relevant)
            totals["recall_at_10"] += recall_at_k(ranked, relevant, 10)
        sys.path.remove(tmp)
        return {key: round(value / len(QUERIES), 4)
                for key, value in totals.items()}


def main():
    report = {
        "queries": len(QUERIES),
        "catalog_documents": 60,
        "gain_rule": "title all tokens 3, title one token 2, body or tag 1",
        "baseline": evaluate("baseline", None),
        "reference": evaluate("reference", "reference.patch"),
        "alternative": evaluate("alternative", "alt_impl.patch"),
    }
    with open(os.path.join(ROOT, "qa_artifacts", "evaluation_report.json"),
              "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    for label in ("baseline", "reference", "alternative"):
        row = report[label]
        print("EVAL %s ndcg_at_10=%.4f mrr=%.4f recall_at_10=%.4f"
              % (label, row["ndcg_at_10"], row["mrr"], row["recall_at_10"]))
    if report["reference"]["ndcg_at_10"] <= report["baseline"]["ndcg_at_10"]:
        print("EVALUATION_FAIL reference does not beat baseline")
        return 1
    print("EVALUATION_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
