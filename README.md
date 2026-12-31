# Search Evolution Sandbox

Build the pinned image and run the full live verification stack with a
single command:

```bash
docker compose build --no-cache && docker compose run --rm verify
```

That command builds the `python:3.12.7-slim-bookworm` image, installs the
pinned drivers from `requirements.lock` (pg8000 1.31.2 and redis 5.2.1),
starts PostgreSQL 16.4 and Redis 7.2.4 on an internal bridge network,
serves the HTTP api with the `app/` source bind mounted read only, and
runs the whole test suite, including live database, cache, and HTTP
checks, in the verify service.

Clean teardown after a run:

```bash
docker compose down --volumes --remove-orphans
```

## What this is

A Harbor style task environment about the multi round evolution of a search
and recommendation service. Round 1 adds field weighted ranking over an
inverted index. Round 2 adds faceted filters, prefix matching, and typo
tolerance. Round 3 adds decayed personalization, diversity caps, and
experiment bucketing. Round 4 adds incremental index updates, snapshots,
cold start recommendation, and offline ranking metrics. The service also
persists documents in PostgreSQL through pg8000, caches results in Redis,
and serves health, search, recommendation, and document endpoints over
HTTP. The full contract is in `instruction.md`; the shipped baseline in
`app/` is a plausible but incomplete substring search that fails the
grading suite.

## Clean room execution path

1. Build the image as shown above. The Dockerfile copies only
   `requirements.lock`, `app/`, `db/init/`, `fixtures/`, and
   `instruction.md`. Test, solution, checkpoint, milestone, and audit
   material is excluded by `.dockerignore` and never enters the image.
2. Work inside the solve service against the mounted `app/` workspace, or
   run the CLI directly with `python3 -m app.cli "trail shoes"`.
3. Grade by running `docker compose run --rm verify`, which executes the
   test suite directly against the mounted source with live database,
   cache, and api services healthy.
4. Verify the whole delivery locally, including the reference and
   alternative implementations, negative controls, mutation testing,
   milestone checkpoints, compliance scan, and checksums, with one
   command:

```bash
bash qa_artifacts/verify_all.sh
```

`verify_all.sh` works in temporary copies and does not mutate the tracked
tree. The live compose run remains the authority for database, cache, and
HTTP behavior.

## Layout

1. `task.yaml` and `instruction.md` define the Harbor task.
2. `app/` is the candidate workspace: ranking, indexing, persistence,
   caching, HTTP, and CLI modules.
3. `db/init/` holds the single PostgreSQL schema script and `fixtures/`
   holds the seeded synthetic catalog.
4. `solution/` holds `solve.sh`, `apply_patch.py` (standard library patch
   applier), `reference.patch`, and `alt_impl.patch`. Set `ALT=1` to apply
   the alternative implementation.
5. `tests/` holds the behavior suite, the AST integrity checks, and the
   live integration suite. `qa_artifacts/` holds verification runners,
   reports, the SPDX inventory, and `checksums.sha256`.
6. `milestones/` and `checkpoints/` hold the milestone graph and the per
   milestone replay checks.

## Operations

The runbook in `docs/RUNBOOK.md` covers build, teardown, grading, and
troubleshooting. License and provenance detail is in
`LICENSE_AND_PROVENANCE.md`, with the machine readable inventory in
`qa_artifacts/spdx_inventory.json`.
