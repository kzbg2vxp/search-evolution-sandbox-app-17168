# Checkpoint M2: Faceted filters, prefix matching, and typo tolerance

Depends on: M1.
Replay check: `python3 qa_artifacts/replay_checkpoints.py --check` runs `tests.test_searchsvc.TestM2FiltersAndMatching` against the reference implementation in a temporary copy.

## Acceptance

1. Category, price, and tag filters combine with AND before ranking.
2. Prefix matches at reduced weight from three characters.
3. One edit typo matches at further reduced weight from five characters.

## State

Machine readable state lives in `checkpoint.json` beside this file. The milestone is verified only when its test class passes against both the reference and the alternative implementation in the full suite run recorded in `qa_artifacts/`.
