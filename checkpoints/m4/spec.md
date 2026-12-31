# Checkpoint M4: Incremental updates, snapshots, and evaluation metrics

Depends on: M2, M3.
Replay check: `sh checkpoints/m4/verify.sh` applies the reference implementation in a temporary copy and runs `tests.test_searchsvc.TestM4IncrementalSnapshotMetrics`.

## State

Machine readable state lives in `checkpoint.json` beside this file. The milestone is verified only when its test class passes against the reference implementation and the full suite passes against both implementations in the records under `qa_artifacts/`.
