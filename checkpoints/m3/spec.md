# Checkpoint M3: Personalization, diversity caps, and experiment bucketing

Depends on: M1, M2.
Replay check: `python3 qa_artifacts/replay_checkpoints.py --check` runs `tests.test_searchsvc.TestM3PersonalizationDiversityExperiments` against the reference implementation in a temporary copy.

## Acceptance

1. Decayed category and tag affinity with a fourteen day half life.
2. Strict per category diversity cap.
3. Deterministic balanced experiment bucketing and freshness boost.

## State

Machine readable state lives in `checkpoint.json` beside this file. The milestone is verified only when its test class passes against both the reference and the alternative implementation in the full suite run recorded in `qa_artifacts/`.
