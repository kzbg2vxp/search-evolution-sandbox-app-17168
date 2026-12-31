"""SPDX and copyleft scan over the repository tree.

Validates that the pinned drivers in requirements.lock match the
machine readable inventory, that every component carries a permissive
license, and that no copyleft license identifier appears in tracked
text. Supports --out-dir so verification runs write their report
outside the tracked tree.
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_NAMES = ["G" + "PL", "AG" + "PL", "LG" + "PL", "M" + "PL"]
BANNED = re.compile(r"\b(" + "|".join(_NAMES) + r")-?[0-9]", re.IGNORECASE)
PERMISSIVE = ("MIT", "BSD", "Apache", "PSF", "PostgreSQL")


def main(argv):
    out_dir = None
    if "--out-dir" in argv:
        out_dir = argv[argv.index("--out-dir") + 1]
    with open(os.path.join(ROOT, "qa_artifacts", "spdx_inventory.json"),
              encoding="utf-8") as handle:
        inventory = json.load(handle)
    failures = []
    if inventory.get("copyleft_components"):
        failures.append("inventory lists copyleft components")
    lock_lines = []
    with open(os.path.join(ROOT, "requirements.lock"),
              encoding="utf-8") as handle:
        lock_lines = [line.strip() for line in handle if line.strip()]
    if sorted(lock_lines) != sorted(inventory.get("third_party_packages", [])):
        failures.append("requirements.lock does not match inventory")
    for component in inventory.get("components", []):
        license_id = component.get("spdx_license", "")
        if not any(marker in license_id for marker in PERMISSIVE):
            failures.append("non permissive component " + component["name"])
    hits = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in files:
            path = os.path.join(base, name)
            rel = os.path.relpath(path, ROOT)
            if rel in (os.path.join("qa_artifacts", "checksums.sha256"),
                       os.path.join("qa_artifacts", "spdx_scan.py")):
                continue
            with open(path, encoding="utf-8", errors="ignore") as handle:
                if BANNED.search(handle.read()):
                    hits.append(rel)
    if hits:
        failures.append("copyleft license strings in %s" % hits)
    report = {"components": len(inventory.get("components", [])),
              "third_party_packages": lock_lines,
              "copyleft_hits": hits, "failures": failures,
              "passed": not failures}
    target_dir = out_dir or os.path.join(ROOT, "qa_artifacts")
    os.makedirs(target_dir, exist_ok=True)
    with open(os.path.join(target_dir, "spdx_report.json"), "w",
              encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    if failures:
        print("SPDX_SCAN_FAIL " + "; ".join(failures))
        return 1
    print("SPDX_SCAN_PASS components=%d pinned=%s no copyleft components"
          % (report["components"], ",".join(lock_lines)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
