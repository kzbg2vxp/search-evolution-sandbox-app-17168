"""Semantic mutation runner.

Each mutant is a single targeted edit to the reference implementation,
applied in a fresh temporary copy with the full behavior only suite run
against it. A mutant is killed when the suite fails. The report is written
to qa_artifacts/mutation_report.json next to this script's repository root.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MUTANTS = [
    ("title_weight_flat", "TITLE_WEIGHT = 5.0", "TITLE_WEIGHT = 1.0"),
    ("tag_weight_weak", "TAG_WEIGHT = 3.0", "TAG_WEIGHT = 0.5"),
    ("body_weight_dominant", "BODY_WEIGHT = 1.0", "BODY_WEIGHT = 6.0"),
    ("tf_linear_no_saturation", "K1 = 1.2", "K1 = 1000.0"),
    ("no_length_normalization", "B = 0.55", "B = 0.0"),
    ("idf_flat", "factor * idf * weighted", "factor * weighted"),
    ("prefix_factor_full", "PREFIX_FACTOR = 0.45", "PREFIX_FACTOR = 1.0"),
    ("prefix_factor_zero", "PREFIX_FACTOR = 0.45", "PREFIX_FACTOR = 0.0"),
    ("typo_factor_full", "TYPO_FACTOR = 0.30", "TYPO_FACTOR = 1.0"),
    ("typo_factor_zero", "TYPO_FACTOR = 0.30", "TYPO_FACTOR = 0.0"),
    ("prefix_min_len_two", "PREFIX_MIN_LEN = 3", "PREFIX_MIN_LEN = 2"),
    ("typo_min_len_four", "TYPO_MIN_LEN = 5", "TYPO_MIN_LEN = 4"),
    ("exact_factor_weak", "expansions.append((query_term, 1.0))",
     "expansions.append((query_term, 0.1))"),
    ("category_filter_ignored",
     "self._active_documents(), category, max_price_cents, tags_any",
     "self._active_documents(), None, max_price_cents, tags_any"),
    ("price_filter_ignored", "category, max_price_cents, tags_any)",
     "category, None, tags_any)"),
    ("tags_filter_ignored", "category, max_price_cents, tags_any)",
     "category, max_price_cents, None)"),
    ("diversity_cap_ignored",
     "diversity.cap_by_category(ranked, diversity_cap, limit)",
     "diversity.cap_by_category(ranked, None, limit)"),
    ("personalization_sign_flip",
     "affinity = personalization.affinity_for(",
     "affinity = -personalization.affinity_for("),
    ("history_decay_removed", "HALF_LIFE_DAYS = 14.0",
     "HALF_LIFE_DAYS = 1400.0"),
    ("tag_affinity_zero",
     "doc, category_affinity, tag_affinity)",
     "doc, category_affinity, tag_affinity, tag_weight=0.0)"),
    ("freshness_ignored",
     "final = scoring.combine(score, doc, now_day, affinity)",
     "final = scoring.combine(score, doc, doc.get('updated_day', 0), affinity)"),
    ("popularity_sign_flip",
     "final = scoring.combine(score, doc, now_day, affinity)",
     "final = scoring.combine(score, doc, now_day, affinity) / scoring.popularity_term(doc.get('popularity', 0)) ** 2"),
    ("tombstone_keeps_document", "del self.documents[doc_id]", "pass"),
    ("update_is_noop",
     "def update_document(self, doc):\n        return self.add_document(doc)",
     "def update_document(self, doc):\n        return doc['id']"),
    ("limit_off_by_one",
     "diversity.cap_by_category(ranked, diversity_cap, limit)",
     "diversity.cap_by_category(ranked, diversity_cap, limit + 1)"),
    ("empty_query_order_reversed",
     "ordered = sorted(pool, key=documents.sort_key_popularity)",
     "ordered = sorted(pool, key=lambda d: (d.get('popularity', 0), d['id']))"),
    ("ndcg_no_discount", "/ math.log2(rank + 2)", ""),
    ("mrr_off_by_one", "return 1.0 / (index + 1)",
     "return 1.0 / (index + 2)"),
    ("recall_wrong_denominator", "return len(set(ranked_ids[:k]) & relevant) / len(relevant)",
     "return len(set(ranked_ids[:k]) & relevant) / max(1, k)"),
    ("ab_always_treatment",
     "return experiments.variant_for(user_id, experiment)",
     "return 'treatment'"),
    ("snapshot_drops_documents",
     "return snapshot.encode_state(self._active_documents())",
     "return snapshot.encode_state([])"),
    ("recommend_includes_history", "if doc[\"id\"] in seen:", "if False:"),
    ("stopwords_kept", "drop_stopwords=True", "drop_stopwords=False"),
    ("token_min_length_one", "min_length=2", "min_length=1"),
    ("recommend_affinity_weak", "score = 8.0 * affinity",
     "score = 0.01 * affinity"),
]


def build_reference_tree(tmp):
    shutil.copytree(os.path.join(ROOT, "app"), os.path.join(tmp, "app"))
    shutil.copytree(os.path.join(ROOT, "tests"), os.path.join(tmp, "tests"))
    shutil.copytree(os.path.join(ROOT, "fixtures"), os.path.join(tmp, "fixtures"))
    patch = os.path.join(ROOT, "solution", "reference.patch")
    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, "solution", "apply_patch.py"),
         patch], cwd=tmp,
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError("reference patch failed: " + proc.stderr)


def run_suite(cwd):
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
        cwd=cwd, capture_output=True, text=True, timeout=120)
    return proc.returncode == 0


def main():
    started = time.time()
    results = []
    for name, old, new in MUTANTS:
        with tempfile.TemporaryDirectory(prefix="mutant-") as tmp:
            build_reference_tree(tmp)
            target = os.path.join(tmp, "app", "searchsvc.py")
            with open(target, encoding="utf-8") as handle:
                source = handle.read()
            if old not in source:
                results.append({"mutant": name, "status": "anchor_missing"})
                print("ANCHOR_MISSING %s" % name)
                continue
            with open(target, "w", encoding="utf-8") as handle:
                handle.write(source.replace(old, new))
            passed = run_suite(tmp)
            status = "survived" if passed else "killed"
            results.append({"mutant": name, "status": status})
            print("%s %s" % (status.upper(), name))
    killed = sum(1 for row in results if row["status"] == "killed")
    total = len(results)
    report = {
        "mutants_total": total,
        "mutants_killed": killed,
        "kill_rate": round(killed / total, 4) if total else 0.0,
        "elapsed_sec": round(time.time() - started, 2),
        "suite": "python3 -m unittest discover -s tests",
        "results": results,
    }
    report_path = os.path.join(ROOT, "qa_artifacts", "mutation_report.json")
    with open(report_path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print("MUTATION killed=%d/%d kill_rate=%.4f elapsed_sec=%.2f"
          % (killed, total, report["kill_rate"], report["elapsed_sec"]))
    return 0 if report["kill_rate"] >= 0.95 else 1


if __name__ == "__main__":
    raise SystemExit(main())
