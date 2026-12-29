# Operations Runbook

## Build and run

```bash
docker compose build --no-cache && docker compose run --rm solve
```

The build pulls only the pinned python:3.12.7-slim-bookworm base image, copies
the app workspace plus task files, and runs an import smoke check. No package
installation happens, so a warm base image cache makes the build fully
offline. The solve service runs with networking disabled, a read only root
filesystem, all capabilities dropped, and only the app directory mounted
read write.

## Teardown

```bash
docker compose down --volumes --remove-orphans
```

This removes the container, its anonymous volumes, and any orphaned services.
The image can be removed with `docker image rm
search-evolution-sandbox-app:1.0.0` when a fully clean host is required.

## Verify a checkout

```bash
bash qa_artifacts/verify_all.sh
python3 qa_artifacts/verify_checksums.py
```

Verification runs in temporary copies and never mutates the tracked tree. It
covers the failing baseline, both passing implementations, negative
controls, mutation testing, milestone replay, the isolated trial, the SPDX
scan, checksums, the scale benchmark, the relevance evaluation, and the
container build when Docker is present. When Docker is absent the script
says so plainly and still validates every local artifact. Patch
application (solution/apply_patch.py) and checksum verification
(qa_artifacts/verify_checksums.py) are pure standard library Python, so
verification runs in a bare python:3.12-slim container with no version
control tool, no patch tool, and no network.

## Grade a candidate

Apply the candidate change to the app workspace outside the solve container,
then run `python3 -m unittest discover -s tests`. The suite is behavior only
and needs no network or third party packages. A passing candidate must also
keep the integrity checks green, meaning no grading path references, no
network imports, no hardcoded catalog ids, and deterministic output.

## Troubleshooting

1. Import errors inside the container usually mean the app mount is missing.
   Confirm the compose volume maps the local app directory to /app/app.
2. Checksum failures mean a tracked file changed after the manifest was
   generated. Regenerate qa_artifacts/checksums.sha256 from the repository
   root over every file except the manifest itself and the git directory.
3. A mutation survivor means the suite no longer detects a semantic change.
   Strengthen the behavior test for that behavior before regenerating the
   mutation report.
4. Slow queries on a larger catalog point at vocabulary growth, since prefix
   and typo expansion scan indexed terms. The measured reference point is in
   qa_artifacts/benchmark_report.json: 5000 documents, sub 3 millisecond p95
   query latency on the authoring host.

## Rollback

The baseline workspace is the committed app directory. Restoring it is a
plain checkout of that path, and the reference and alternative patches apply
cleanly on top of it with
python3 solution/apply_patch.py. Snapshots produced by the service are
plain JSON and can be restored by either implementation.
