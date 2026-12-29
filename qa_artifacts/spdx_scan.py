"""SPDX and copyleft scan over the repository tree."""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_NAMES = ["G" + "PL", "AG" + "PL", "LG" + "PL", "M" + "PL"]
BANNED = re.compile(r"\b(" + "|".join(_NAMES) + r")-?[0-9]", re.IGNORECASE)


def main():
    with open(os.path.join(ROOT, "qa_artifacts", "spdx_inventory.json"),
              encoding="utf-8") as handle:
        inventory = json.load(handle)
    assert inventory["third_party_packages"] == []
    assert inventory["copyleft_components"] == []
    hits = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in files:
            path = os.path.join(base, name)
            if path.endswith("checksums.sha256") or path.endswith("spdx_scan.py"):
                continue
            with open(path, encoding="utf-8", errors="ignore") as handle:
                if BANNED.search(handle.read()):
                    hits.append(os.path.relpath(path, ROOT))
    if hits:
        print("SPDX_SCAN_FAIL copyleft license strings in", hits)
        return 1
    print("SPDX_SCAN_PASS inventory clean, no copyleft components")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
