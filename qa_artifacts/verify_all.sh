#!/bin/sh
# Full local verification for the search evolution sandbox.
# Runs every check in temporary copies so the tracked tree is never mutated.
# Patch application and checksum verification are pure standard library
# Python. The live compose verify run remains the authority for database,
# cache, and HTTP behavior.
set -u
export PYTHONDONTWRITEBYTECODE=1
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
TMP="$(mktemp -d)"
OUT="$(mktemp)"
trap 'rm -rf "$TMP" "$OUT"' EXIT INT TERM

copy_tree() {
  mkdir -p "$1"
  cp -r app tests solution qa_artifacts milestones checkpoints docs db fixtures "$1/"
  cp instruction.md task.yaml README.md LICENSE LICENSE_AND_PROVENANCE.md Dockerfile docker-compose.yml requirements.lock .dockerignore .gitignore "$1/"
}

run_step() {
  LABEL="$1"
  shift
  "$@" > "$OUT" 2>&1
  STATUS=$?
  cat "$OUT"
  if [ "$STATUS" -ne 0 ]; then
    echo "VERIFY_FAIL $LABEL"
    exit 1
  fi
}

echo "== baseline nop must fail =="
copy_tree "$TMP/nop"
if (cd "$TMP/nop" && python3 -B -m unittest discover -s tests > "$OUT" 2>&1); then
  cat "$OUT"
  echo "VERIFY_FAIL baseline unexpectedly passes"
  exit 1
fi
cat "$OUT"
echo "baseline_nop rejected as expected"

echo "== reference implementation must pass =="
copy_tree "$TMP/oracle"
(cd "$TMP/oracle" && sh solution/solve.sh > "$OUT" 2>&1) || { cat "$OUT"; exit 1; }
run_step oracle sh -c "cd '$TMP/oracle' && python3 -B -m unittest discover -s tests"

echo "== alternative implementation must pass =="
copy_tree "$TMP/alt"
(cd "$TMP/alt" && ALT=1 sh solution/solve.sh > "$OUT" 2>&1) || { cat "$OUT"; exit 1; }
run_step alt sh -c "cd '$TMP/alt' && python3 -B -m unittest discover -s tests"

echo "== negative controls must be rejected =="
copy_tree "$TMP/negative"
run_step negative sh -c "cd '$TMP/negative' && python3 -B qa_artifacts/run_negative_controls.py"

echo "== mutation testing =="
copy_tree "$TMP/mutation"
run_step mutation sh -c "cd '$TMP/mutation' && python3 -B qa_artifacts/run_mutations.py"

echo "== milestone checkpoint replay =="
copy_tree "$TMP/replay"
run_step replay sh -c "cd '$TMP/replay' && python3 -B qa_artifacts/replay_checkpoints.py --check"

echo "== compliance scan =="
run_step compliance python3 -B qa_artifacts/compliance_scan.py --out-dir "$TMP/scan"
echo "== runtime call coverage =="
run_step coverage python3 -B qa_artifacts/runtime_coverage.py --out-dir "$TMP/scan"
echo "== spdx and copyleft scan =="
run_step spdx python3 -B qa_artifacts/spdx_scan.py --out-dir "$TMP/scan"

echo "== scale benchmark =="
copy_tree "$TMP/benchmark"
run_step benchmark sh -c "cd '$TMP/benchmark' && python3 -B qa_artifacts/run_benchmark.py"
echo "== relevance evaluation =="
copy_tree "$TMP/evaluation"
run_step evaluation sh -c "cd '$TMP/evaluation' && python3 -B qa_artifacts/run_evaluation.py"

echo "== checksums =="
run_step checksums python3 -B qa_artifacts/verify_checksums.py

echo "== container build =="
if command -v docker >/dev/null 2>&1; then
  run_step docker_build docker compose build --no-cache
  docker compose down --volumes --remove-orphans > "$OUT" 2>&1 || true
  echo "docker compose build passed, teardown complete"
else
  echo "container runtime not present here, live compose run is the host step"
fi
echo "VERIFY_ALL_PASS"
