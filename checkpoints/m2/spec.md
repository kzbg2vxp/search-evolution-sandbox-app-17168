# Checkpoint M2: Faceted filters, prefix matching, and typo tolerance

Depends on: M1.
Replay check: `sh checkpoints/m2/verify.sh` applies the reference implementation in a temporary copy and runs `tests.test_searchsvc.TestM2FiltersAndMatching`.

## State

Machine readable state lives in `checkpoint.json` beside this file. The milestone is verified only when its test class passes against the reference implementation and the full suite passes against both implementations in the records under `qa_artifacts/`.
