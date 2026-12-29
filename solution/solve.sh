#!/bin/sh
# Apply the reference implementation to the candidate workspace.
# Usage: sh solution/solve.sh [repo_root]
# Patch application is pure standard library Python, so this works in a
# bare python:3.12-slim container with no version control or patch tool.
set -eu
ROOT="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
cd "$ROOT"
python3 solution/apply_patch.py solution/reference.patch "$ROOT"
echo "reference implementation applied in $ROOT"
