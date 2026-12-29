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
    ("title_weight_flat", "TITLE_WEIGHT = 3.0", "TITLE_WEIGHT = 1.0"),
    ("tag_weight_flat", "TAG_WEIGHT = 2.0", "TAG_WEIGHT = 1.0"),
    ("body_weight_dominant", "BODY_WEIGHT = 1.0", "BODY_WEIGHT = 6.0"),
    ("tf_linear_no_saturation", "K1 = 1.2", "K1 = 1000.0"),
    ("no_length_normalization", "B = 0.75", "B = 0.0"),
    ("idf_flat", "idf = math.log(1.0 + (total_docs - df + 0.5) / (df + 0.5))",
     "idf = 1.0"),
    ("prefix_factor_full", "PREFIX_FACTOR = 0.6", "PREFIX_FACTOR = 1.0"),
    ("typo_factor_full", "TYPO_FACTOR = 0.4", "TYPO_FACTOR = 1.0"),
    ("prefix_min_len_two", "PREFIX_MIN_LEN = 3", "PREFIX_MIN_LEN = 2"),
    ("typo_min_len_four", "TYPO_MIN_LEN = 5", "TYPO_MIN_LEN = 4"),
    ("category_filter_ignored",
     'if category is not None and doc.get("category") != category:',
     "if False:"),
    ("price_boundary_exclusive", 'doc.get("price_cents", 0) > max_price_cents',
     'doc.get("price_cents", 0) >= max_price_cents'),
    ("tags_filter_ignored",
     'if tags_any and not (set(doc.get("tags", [])) & set(tags_any)):',
     "if False:"),
    ("diversity_cap_ignored",
     "if diversity_cap is not None and per_category[doc.get(\"category\")] >= diversity_cap:",
     "if False:"),
    ("personalization_sign_flip", "personal = 1.0 + 0.25 * min(affinity, 3.0)",
     "personal = 1.0 - 0.25 * min(affinity, 3.0)"),
    ("history_decay_removed", "decay = 0.5 ** (age / HALF_LIFE_DAYS)",
     "decay = 1.0"),
    ("half_life_inflated", "HALF_LIFE_DAYS = 14.0", "HALF_LIFE_DAYS = 1400.0"),
    ("tag_affinity_zero", "tag_aff[tag] += decay * 0.5", "tag_aff[tag] += 0.0"),
    ("freshness_sign_flip", "return 1.0 + 0.1 * math.exp(-age / 30.0)",
     "return 1.0 - 0.1 * math.exp(-age / 30.0)"),
    ("popularity_sign_flip", "+ 0.05 * math.log1p(doc.get(\"popularity\", 0)))",
     "- 0.05 * math.log1p(doc.get(\"popularity\", 0)))"),
    ("tombstone_keeps_document", "del self.documents[doc_id]", "pass"),
    ("update_is_noop",
     "def update_document(self, doc):\n        self.add_document(doc)",
     "def update_document(self, doc):\n        pass"),
    ("limit_off_by_one", "if len(results) >= limit:", "if len(results) > limit:"),
    ("empty_query_order_reversed",
     'ordered = sorted(pool, key=lambda d: (-d.get("popularity", 0), d["id"]))',
     'ordered = sorted(pool, key=lambda d: (d.get("popularity", 0), d["id"]))'),
    ("ndcg_no_discount", "gains.get(doc_id, 0.0) / math.log2(rank + 2)",
     "gains.get(doc_id, 0.0)"),
    ("mrr_off_by_one", "return 1.0 / (index + 1)", "return 1.0 / (index + 2)"),
    ("recall_wrong_denominator",
     "return len(set(ranked_ids[:k]) & relevant) / len(relevant)",
     "return len(set(ranked_ids[:k]) & relevant) / max(1, k)"),
    ("ab_always_treatment", "int(digest[:8], 16) % 100 < 50",
     "int(digest[:8], 16) % 100 < 100"),
    ("snapshot_drops_documents", "for key in sorted(self.documents)]",
     "for key in []]"),
    ("recommend_includes_history", 'if doc["id"] in seen:', "if False:"),
    ("stopwords_kept", "if tok not in STOPWORDS and len(tok) >= 2",
     "if len(tok) >= 2"),
    ("case_sensitive_tokenize", 'return [tok for tok in _TOKEN_RE.findall((text or "").lower())',
     'return [tok for tok in _TOKEN_RE.findall(text or "")'),
    ("recommend_popularity_flip", "+ 0.01 * math.log1p(doc.get(\"popularity\", 0))",
     "- 0.01 * math.log1p(doc.get(\"popularity\", 0))"),
]


def build_reference_tree(tmp):
    shutil.copytree(os.path.join(ROOT, "app"), os.path.join(tmp, "app"))
    shutil.copytree(os.path.join(ROOT, "tests"), os.path.join(tmp, "tests"))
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
                handle.write(source.replace(old, new, 1))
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
    return 0 if report["kill_rate"] >= 0.85 else 1


if __name__ == "__main__":
    raise SystemExit(main())
