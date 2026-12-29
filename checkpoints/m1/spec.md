# Checkpoint M1: Core inverted index and BM25 ranking

Depends on: nothing.
Replay check: `python3 qa_artifacts/replay_checkpoints.py --check` runs `tests.test_searchsvc.TestM1CoreRanking` against the reference implementation in a temporary copy.

## Acceptance

1. Field weighted ranking with title above tags above body.
2. Rare term idf advantage and length normalization.
3. Deterministic tie breaks and empty query popularity order.

## State

Machine readable state lives in `checkpoint.json` beside this file. The milestone is verified only when its test class passes against both the reference and the alternative implementation in the full suite run recorded in `qa_artifacts/`.
