# Integrity Audit

## Scope

The audit covers the candidate workspace in `app/`, the grading suite in
`tests/`, and the isolation boundary of the solve service. It was run
against the baseline, the reference implementation, and the alternative
implementation, since all three share the same workspace layout.

## Checks performed

1. The AST scan in `tests/test_anti_cheat.py` checks imports against an
   allowlist built from the standard library module set minus a banned
   set, plus the pinned pg8000 and redis drivers and the app package.
   Path references are checked on code string constants with docstrings
   skipped, so English prose cannot trip the scan.
2. The same suite rejects hardcoded catalog document ids outside the
   seeded data generator, unseeded randomness or wall clock reads in the
   service module, and orphan modules unreachable from the entrypoints.
3. Determinism is asserted behaviorally: repeated searches return
   identical results and searching does not mutate engine state.
4. Container isolation is structural. The Dockerfile copies only
   `requirements.lock`, `app/`, `db/init/`, `fixtures/`, and
   `instruction.md`. The solve service mounts only the `app/` workspace.
   `.dockerignore` excludes `tests/`, `solution/`, `checkpoints/`,
   `milestones/`, `qa_artifacts/`, `audit/`, and `verification/`.
5. Negative controls prove the suite rejects catalog order output, raw
   keyword counting, and hardcoded answers. See
   `qa_artifacts/negative_rejects.log`.
6. Mutation testing proves the suite detects single point semantic
   changes to ranking weights, filters, decay, tombstones, metrics, and
   bucketing. See `qa_artifacts/mutation_report.json`.
7. The compliance scan in `qa_artifacts/compliance_scan.py` checks source
   size, duplicate files and lines, pinned drivers, compose boundaries,
   checkpoint script hygiene, patch similarity, and banned punctuation.
   Runtime call coverage in `qa_artifacts/runtime_coverage.py` proves
   every application module executes under a representative workload.
8. No fabricated model trial artifacts ship in the repository. Any blind
   trial evidence is produced by the host with a real external model and
   written back with real token counts.

## Findings

No forbidden path references, disallowed imports, hardcoded answers, or
unseeded randomness were found in the workspace. No real personal data,
credentials, or third party content is present; the catalog is synthetic
and seeded, and dependencies are permissively licensed.

## Residual risks

A solver with host access outside the container could read grading
material, which is why grading runs in the verify service and the solve
service never mounts it. Behavior tests cannot detect a solver that
memorizes public instruction examples, so the suite uses many constructed
documents that never appear in the catalog or instruction text, plus live
documents written through the HTTP API during the integration run.
