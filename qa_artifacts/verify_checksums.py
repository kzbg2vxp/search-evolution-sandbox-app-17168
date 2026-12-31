#!/usr/bin/env python3
"""Verify qa_artifacts/checksums.sha256 with the Python standard library.

Replaces the external sha256sum command so the full verification path
runs inside a bare python:3.12-slim container. Each manifest line is
"<sha256>  <relative path>" resolved from the repository root.
"""

import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    manifest = os.path.join(ROOT, "qa_artifacts", "checksums.sha256")
    checked = 0
    failures = []
    with open(manifest, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            digest, _, rel = line.partition("  ")
            path = os.path.join(ROOT, rel.strip())
            if not os.path.isfile(path):
                failures.append("missing " + rel.strip())
                continue
            hasher = hashlib.sha256()
            with open(path, "rb") as blob:
                for chunk in iter(lambda: blob.read(65536), b""):
                    hasher.update(chunk)
            if hasher.hexdigest() != digest.strip():
                failures.append("mismatch " + rel.strip())
            checked += 1
    if failures:
        for failure in failures:
            print("CHECKSUM_FAIL " + failure)
        return 1
    print("checksums verified files=%d" % checked)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
