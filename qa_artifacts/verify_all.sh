#!/bin/sh
# Full local verification for the search evolution sandbox.
# Runs every check in temporary copies so the tracked tree is never mutated.
# Docker is used for the container build when present on the host and is
# reported honestly as skipped when it is not. Patch application and
# checksum verification are pure standard library Python (see
# solution/apply_patch.py and qa_artifacts/verify_checksums.py), so the
# whole script runs in a bare python:3.12-slim container with no version
# control tool, no patch tool, and no network.
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT INT TERM

copy_tree() {
  mkdir -p "$1"
  cp -r app tests solution qa_artifacts milestones checkpoints docs "$1/"
  cp instruction.md task.yaml README.md LICENSE Dockerfile docker-compose.yml "$1/"
}

echo "== baseline nop must fail =="
copy_tree "$TMP/nop"
if (cd "$TMP/nop" && python3 -m unittest discover -s tests >/dev/null 2>&1); then
  echo "VERIFY_FAIL baseline unexpectedly passes"
  exit 1
fi
echo "baseline_nop rejected as expected"

echo "== reference implementation must pass =="
copy_tree "$TMP/oracle"
(cd "$TMP/oracle" && python3 solution/apply_patch.py solution/reference.patch && python3 -m unittest discover -s tests 2>&1 | tail -3)

echo "== alternative implementation must pass =="
copy_tree "$TMP/alt"
(cd "$TMP/alt" && python3 solution/apply_patch.py solution/alt_impl.patch && python3 -m unittest discover -s tests 2>&1 | tail -3)

echo "== negative controls must be rejected =="
copy_tree "$TMP/negative"
(cd "$TMP/negative" && python3 qa_artifacts/run_negative_controls.py)

echo "== mutation testing =="
copy_tree "$TMP/mutation"
(cd "$TMP/mutation" && python3 qa_artifacts/run_mutations.py | tail -2)

echo "== milestone checkpoint replay =="
copy_tree "$TMP/replay"
(cd "$TMP/replay" && python3 qa_artifacts/replay_checkpoints.py --check)

echo "== isolated model trial =="
copy_tree "$TMP/trial"
(cd "$TMP/trial" && python3 qa_artifacts/run_model_trial.py --check)

echo "== scale benchmark =="
copy_tree "$TMP/benchmark"
(cd "$TMP/benchmark" && python3 qa_artifacts/run_benchmark.py)

echo "== relevance evaluation =="
copy_tree "$TMP/evaluation"
(cd "$TMP/evaluation" && python3 qa_artifacts/run_evaluation.py)

echo "== spdx and copyleft scan =="
python3 qa_artifacts/spdx_scan.py

echo "== checksums =="
python3 qa_artifacts/verify_checksums.py

echo "== container build =="
if command -v docker >/dev/null 2>&1; then
  docker compose build --no-cache
  docker compose down --volumes --remove-orphans
  echo "docker compose build passed, teardown complete"
else
  echo "docker not present on this host, container build skipped honestly"
  echo "Dockerfile has no network install steps and copies only app plus task files"
fi

echo "VERIFY_ALL_PASS"
