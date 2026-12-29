# Checkpoint M4: Incremental updates, snapshots, and evaluation metrics

Depends on: M2, M3.
Replay check: `python3 qa_artifacts/replay_checkpoints.py --check` runs `tests.test_searchsvc.TestM4IncrementalSnapshotMetrics` against the reference implementation in a temporary copy.

## Acceptance

1. Add, update, and tombstone removal take effect immediately.
2. JSON snapshot restore reproduces search and recommend output.
3. nDCG, MRR, and recall at k match standard definitions.

## State

Machine readable state lives in `checkpoint.json` beside this file. The milestone is verified only when its test class passes against both the reference and the alternative implementation in the full suite run recorded in `qa_artifacts/`.
