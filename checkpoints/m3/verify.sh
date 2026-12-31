#!/bin/sh
# Replay one milestone against the reference implementation in a temp copy.
set -u
export PYTHONDONTWRITEBYTECODE=1
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TMP="$(mktemp -d)"
OUT="$(mktemp)"
trap 'rm -rf "$TMP" "$OUT"' EXIT INT TERM
cp -r "$ROOT/app" "$ROOT/tests" "$ROOT/fixtures" "$ROOT/solution" "$TMP/"
cd "$TMP"
python3 -B solution/apply_patch.py solution/reference.patch > "$OUT" 2>&1
STATUS=$?
if [ "$STATUS" -ne 0 ]; then
  cat "$OUT"
  exit 1
fi
python3 -B -m unittest tests.test_searchsvc.TestM3PersonalizationDiversityExperiments > "$OUT" 2>&1
STATUS=$?
cat "$OUT"
if [ "$STATUS" -ne 0 ]; then
  exit 1
fi
echo "CHECKPOINT_PASS M3"
