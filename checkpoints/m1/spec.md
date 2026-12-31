# Checkpoint M1: Core inverted index and BM25 ranking

Depends on: nothing.
Replay check: `sh checkpoints/m1/verify.sh` applies the reference implementation in a temporary copy and runs `tests.test_searchsvc.TestM1CoreRanking`.

## State

Machine readable state lives in `checkpoint.json` beside this file. The milestone is verified only when its test class passes against the reference implementation and the full suite passes against both implementations in the records under `qa_artifacts/`.
