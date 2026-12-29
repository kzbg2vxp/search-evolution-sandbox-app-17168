#!/bin/sh
# Apply the reference implementation to the candidate workspace.
# Usage: sh solution/solve.sh [repo_root]
set -eu
ROOT="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
cd "$ROOT"
if git apply --check solution/reference.patch 2>/dev/null; then
  git apply solution/reference.patch
else
  patch -p1 < solution/reference.patch
fi
echo "reference implementation applied in $ROOT"
