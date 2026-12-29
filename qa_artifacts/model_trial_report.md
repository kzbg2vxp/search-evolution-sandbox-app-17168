# Model Trial Report

## Setup

The trial ran in a clean temporary directory containing only `app/` and
`instruction.md`, mirroring the solve container mount. The CLI was exercised
first, then the untouched baseline was graded with the full behavior only
suite. The solution patches were not read during the trial. No external
model API is available inside this offline sandbox, so the trial records the
isolated starting point a solver faces and the measured difficulty gap,
rather than inventing a model transcript. Token figures in
`model_trial_log.jsonl` are labeled estimates from character counts;
durations and test counts are measured.

## Measured outcome

1. CLI inspection exit code: 0.
2. Baseline grading: 24 of 52 tests passed, 27 failures, 1 errors.
3. Grading wall time: 192 ms.

## Interpretation

The baseline substring search satisfies only the simplest catalog and CLI
behavior. Ranking quality, filters, typo tolerance, personalization,
diversity, incremental updates, and metric definitions all require real
implementation work across the four milestones. A naive keyword counting
partial attempt is separately shown to be rejected by the negative control
runner in `qa_artifacts/negative_rejects.log`, which confirms that partial
credit shortcuts do not pass the suite.
