# Checkpoint M3: Personalization, diversity caps, and experiment bucketing

Depends on: M1.
Replay check: `sh checkpoints/m3/verify.sh` applies the reference implementation in a temporary copy and runs `tests.test_searchsvc.TestM3PersonalizationDiversityExperiments`.

## State

Machine readable state lives in `checkpoint.json` beside this file. The milestone is verified only when its test class passes against the reference implementation and the full suite passes against both implementations in the records under `qa_artifacts/`.
