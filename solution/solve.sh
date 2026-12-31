#!/bin/sh
# Apply a reference implementation to the candidate workspace.
# Usage: sh solution/solve.sh [repo_root]
# Set ALT=1 to apply the alternative implementation instead.
# Patch application is pure standard library Python, so this works in a
# bare python:3.12-slim container with no version control or patch tool.
set -eu
export PYTHONDONTWRITEBYTECODE=1
ROOT="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
cd "$ROOT"
if [ "${ALT:-0}" = "1" ]; then
  python3 -B solution/apply_patch.py solution/alt_impl.patch "$ROOT"
  echo "alternative implementation applied in $ROOT"
else
  python3 -B solution/apply_patch.py solution/reference.patch "$ROOT"
  echo "reference implementation applied in $ROOT"
fi
