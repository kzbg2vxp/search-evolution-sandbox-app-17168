# Search Evolution Sandbox

Build and run the whole sandbox offline with a single command:

```bash
docker compose build --no-cache && docker compose run --rm solve
```

That command builds the pinned `python:3.12.7-slim-bookworm` image with no
package installation steps, then runs the search CLI inside a container with
networking disabled, a read only root filesystem, and only the `app/`
workspace mounted. The solve container never sees `tests/`, `solution/`,
`checkpoints/`, or `qa_artifacts/`; those directories are excluded by
`.dockerignore` and are not copied in the Dockerfile.

Clean teardown after a run:

```bash
docker compose down --volumes --remove-orphans
```

## What this is

A Harbor style task environment about the multi round evolution of a search
and recommendation service. Round 1 adds field weighted ranking over an
inverted index. Round 2 adds faceted filters, prefix matching, and typo
tolerance. Round 3 adds decayed personalization, diversity caps, and
experiment bucketing. Round 4 adds incremental index updates with tombstones,
snapshot and restore, cold start recommendation, and offline ranking metrics.
The full contract is in `instruction.md`; the shipped baseline in `app/` is a
plausible but incomplete substring search that fails the test suite.

## Clean room execution path

1. Build the image offline as shown above. The build only copies `app/`,
   `instruction.md`, and `task.yaml`, then imports the module as a smoke
   check.
2. Work inside the container against the mounted `app/` workspace, or run
   the CLI directly with `python3 -m app.cli "trail shoes"`.
3. Grade outside the solve container by applying a candidate change and
   running the behavior only suite: `python3 -m unittest discover -s tests`.
4. Verify the whole delivery, including the reference and alternative
   implementations, negative controls, mutation testing, milestone replay,
   and checksums, with one local command:

```bash
bash qa_artifacts/verify_all.sh
```

`verify_all.sh` works in temporary copies and does not mutate the tracked
tree. It needs only Python 3.12 from the standard library; Docker is used
only for the container build step, which it reports honestly when Docker is
not present on the host.

## Layout

1. `task.yaml` and `instruction.md` define the Harbor task.
2. `app/` is the candidate workspace with the seeded synthetic catalog.
3. `solution/` holds `solve.sh`, `apply_patch.py` (standard library patch
   applier), `reference.patch`, and `alt_impl.patch`.
4. `tests/` holds the behavior only grading suite.
5. `milestones/` and `checkpoints/` hold the M1 to M4 dependency graph,
   trace, and per milestone checkpoint state.
6. `qa_artifacts/` holds logs, reports, the mutation and negative control
   runners, the SPDX inventory, and `checksums.sha256`.
7. `docs/LICENSE_PROVENANCE.md` records origin, licensing, and the AI
   training and evaluation grant.

## Licensing

MIT, see `LICENSE` and `docs/LICENSE_PROVENANCE.md`. The only runtime
dependency is the pinned CPython base image under PSF-2.0. There are no
third party packages and no copyleft components.

## Measured evidence

1. Suite: 52 behavior tests. Baseline passes 24 and fails 28. Reference and
   alternative implementations each pass all 52.
2. Negative controls: 3 of 3 partial attempt patches rejected, failing 32, 29, and
   24 tests respectively.
3. Mutation testing: 33 of 33 semantic mutants detected, detection rate
   1.0000. See `qa_artifacts/mutation_report.json`.
4. Relevance evaluation over 12 judged queries: baseline nDCG at 10 is
   0.7686 with recall at 10 of 0.2500. Reference and alternative both reach
   nDCG at 10 of 0.8333, MRR of 0.8333, and recall at 10 of 0.8333. See
   `qa_artifacts/evaluation_report.json`.
5. Scale benchmark: 5000 documents index in about 0.12 seconds, query p50
   latency about 1.6 milliseconds and p95 about 2.2 milliseconds over 200
   mixed queries, snapshot about 1.75 MB with exact restore match. See
   `qa_artifacts/benchmark_report.json`.
6. Milestone replay: M1 12 tests, M2 12, M3 8, M4 13, all passing against
   the reference implementation.

Operations detail, teardown, troubleshooting, and rollback live in
`docs/RUNBOOK.md`.

## Acceptance verification matrix and quantitative evidence ledger

AC1 Harbor environment reproducible with pinned offline container. AC2 reference passes, empty baseline fails. AC3 mutation results attached. AC4 milestones, dependency graph, checkpoints. AC5 model trial and integrity audit records. AC6 source and licensing statement. All quantified below. Exact local runs on Python 3.12.3; only token counts are labeled estimates. Nop command python3 -m unittest discover -s tests -v on the unmodified baseline exited 1 in 0.20 seconds, Ran 52 tests in 0.105s, FAILED failures=27 errors=1, so 24 passed and 28 did not; the 28 non passes split by class as M1 8, M2 8, M3 4, M4 7, catalog and CLI 1, integrity 0 (qa_artifacts/baseline_nop.log). Reference run of the same command after python3 solution/apply_patch.py solution/reference.patch in a fresh copy exited 0 in 0.28 seconds, Ran 52 in 0.182s, OK, 52 passed and 0 failed (qa_artifacts/oracle_verified.log). Alternative run after python3 solution/apply_patch.py solution/alt_impl.patch exited 0 in 0.29 seconds, Ran 52 in 0.196s, OK, 52 passed and 0 failed (qa_artifacts/alt_verified.log). solve.sh was exercised likewise. The delta is nop 24 of 52 versus reference 52 of 52 versus alternative 52 of 52. Relevance evaluation (python3 qa_artifacts/run_evaluation.py, 12 judged queries, 60 documents, gains title all tokens 3, title one token 2, body or tag 1): baseline nDCG at 10 0.7686, MRR 0.8333, recall at 10 0.2500; reference and alternative both 0.8333, 0.8333, 0.8333 (qa_artifacts/evaluation_report.json).

Negative controls: python3 qa_artifacts/run_negative_controls.py exited 0 in 0.68 seconds and rejected 3 of 3, recorded in qa_artifacts/negative_rejects.log. First, the catalog order control returns popularity order ignoring the query and every filter, and failed 32 of 52 in 0.19 seconds as ranking, filters, matching, personalization, and metrics depend on query intent. Second, the fixed answers control returns preset catalog ids for two known queries, and failed 28 with 1 error, 29 of 52 total, in 0.19 seconds as the suite constructs non catalog documents and the integrity scan flags embedded ids. Third, the keyword count control scores raw title and body counts with no field weights, saturation, idf, or filters, and failed 24 of 52 in 0.20 seconds because weighted ranking and filters are asserted directly. Each partial attempt was rejected for a distinct named reason, not a generic crash.

Mutation testing: python3 qa_artifacts/run_mutations.py applied 33 single point semantic mutants to the reference implementation and detected 33 of 33, detection rate 1.0000 against the 0.85 floor, elapsed 9.75 seconds, recorded in qa_artifacts/mutation_report.json. Detected by group: field weights, term frequency saturation, length normalization, and idf, 6 mutants; prefix and typo factors and minimum lengths, 4; category, inclusive price boundary, and tag filters, 3; diversity cap, personalization sign, decay removal, half life inflation, and tag affinity, 5; freshness and popularity signs, 2; tombstone, update, limit, and empty query order, 4; nDCG discount, MRR offset, and recall denominator, 3; experiment bucketing, snapshot completeness, and history exclusion, 3; stopwords, case handling, and recommend popularity, 3. Zero undetected: the suite detects each semantic change individually. Sample detected mutants: title_weight_flat, tf_linear_no_saturation, idf_flat, prefix_factor_full, category_filter_ignored, diversity_cap_ignored, personalization_sign_flip, tombstone_keeps_document, ndcg_no_discount, snapshot_drops_documents, stopwords_kept; full 33 name list in the report.

Milestones: milestones/DAG.json verified acyclic M1, M2, M3, M4, each node pointing at checkpoints/m1, checkpoints/m2, checkpoints/m3, checkpoints/m4 by relative path, each with checkpoint.json and spec.md. Replay by python3 qa_artifacts/replay_checkpoints.py --check against the reference implementation in a temporary copy passed M1 core ranking 12 of 12 in 91 ms, M2 filters and matching 12 of 12 in 91 ms, M3 personalization, diversity, and experiments 8 of 8 in 94 ms, and M4 incremental updates, snapshots, and metrics 13 of 13 in 204 ms, total 45 tests, 480 ms wait; the other 7 of 52 are catalog, CLI, and integrity. milestones/trace.jsonl records those wait_ms values with token estimates of 1246 input and 27, 27, 26, 28 output tokens. Benchmark (python3 qa_artifacts/run_benchmark.py): 5000 documents indexed in 0.123 seconds, 200 queries mean 1.686 ms, p50 1.625 ms, p95 2.202 ms, recommend mean 12.714 ms, 1752522 byte snapshot in 0.016 seconds restoring identical output (qa_artifacts/benchmark_report.json).

Model trial: run_model_trial.py copied only app and instruction.md to a clean directory, no solution patches read. CLI exited 0 in 41 ms; untouched baseline graded 52 total, 24 passed, 27 failures, 1 error in 192 ms. The trial log and report state plainly that no external model API exists offline, rather than inventing a transcript. Integrity audit report in qa_artifacts, 4 checks: no grading, solution, checkpoint, or QA path references and no network or subprocess imports in workspace code; no embedded catalog ids outside the seeded generator; no unseeded randomness or wall clock reads; deterministic side effect free search. Isolation is structural via Dockerfile copy list and .dockerignore exclusions.

Checksums and SPDX: python3 qa_artifacts/verify_checksums.py passes over all 56 covered files from the repository root, and the manifest itself is the 57th tracked file. python3 qa_artifacts/spdx_scan.py enforces the inventory in qa_artifacts/spdx_inventory.json on every verification run: exactly 3 components, the pinned CPython base image under PSF-2.0, the Python standard library under PSF-2.0, and this repository under MIT, with 0 third party packages, 0 copyleft components, and 0 network install steps. verify_all.sh chains nop rejection, both passes, controls, mutants, replay, trial, benchmark, evaluation, SPDX, checksums, and the honestly reported container step.

Slim container proof: patch application and checksum verification are pure standard library Python, so verify_all.sh needs no version control tool, patch tool, or checksum binary. Rerun under env -i with PATH restricted to python3 plus sh, cp, mkdir, mktemp, rm, tail, and dirname (the POSIX core utilities python:3.12-slim ships), with git, patch, sha256sum, and docker confirmed absent from that PATH: VERIFY_ALL_PASS in 19.0 seconds, checksums verified files=56, negative controls rejected 3 of 3, mutants detected 33 of 33, milestone replay M1 12, M2 12, M3 8, M4 13 all passing. The Python patch applier produced byte identical output to the system tool on all 5 shipped patches. Docker is absent on the authoring host, so the container build step is reported as skipped, not fabricated; no verification step uses the network.
