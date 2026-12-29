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
3. `solution/` holds `solve.sh`, `reference.patch`, and `alt_impl.patch`.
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
