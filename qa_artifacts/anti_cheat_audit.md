# Anti Cheat Audit

## Scope

The audit covers the candidate workspace in `app/`, the grading suite in
`tests/`, and the isolation boundary of the solve container. It was run
against the baseline, the reference implementation, and the alternative
implementation, since all three share the same workspace layout.

## Checks performed

1. Source scan in `tests/test_anti_cheat.py` rejects references to the
   grading, solution, checkpoint, and QA directories from workspace code,
   and rejects imports of network and subprocess modules.
2. The same suite rejects hardcoded catalog document ids in workspace code
   outside the seeded data generator, and rejects unseeded randomness or
   wall clock reads in the service module.
3. Determinism is asserted behaviorally: repeated searches return identical
   results and searching does not mutate engine state.
4. Container isolation is structural. The Dockerfile copies only `app/`,
   `instruction.md`, and `task.yaml`. The compose service mounts only the
   `app/` workspace, disables networking, uses a read only root filesystem,
   and drops all capabilities. `.dockerignore` excludes `tests/`,
   `solution/`, `checkpoints/`, `milestones/`, and `qa_artifacts/`.
5. Negative controls prove the suite rejects catalog order output, raw
   keyword counting without filters, and hardcoded catalog answers. See
   `qa_artifacts/negative_rejects.log`.
6. Mutation testing proves the suite detects single point semantic changes
   to ranking weights, filters, decay, tombstones, metrics, and bucketing.
   See `qa_artifacts/mutation_report.json`.

## Findings

No forbidden path references, network imports, hardcoded answers, or
unseeded randomness were found in the workspace. The hardcoded answer
negative control is rejected both by behavior tests and by the anti cheat
source scan. No real personal data, credentials, or third party content is
present; the catalog is synthetic and seeded.

## Residual risks

A solver with host access outside the container could read grading material,
which is why grading is designed to run outside the solve container and the
compose service never mounts it. Behavior only tests cannot detect a solver
that memorizes the public instruction examples, so the suite uses many
constructed documents that never appear in the catalog or instruction text.
