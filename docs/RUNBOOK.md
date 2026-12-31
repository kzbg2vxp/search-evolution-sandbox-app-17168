# Operations Runbook

## Build and run

```bash
docker compose build --no-cache && docker compose run --rm verify
```

The build uses the pinned python:3.12.7-slim-bookworm base image, installs
pg8000 1.31.2 and redis 5.2.1 from requirements.lock, and copies only the
app workspace, the database init script, the fixtures, and the task
instruction. The compose stack runs PostgreSQL 16.4, Redis 7.2.4, the HTTP
api with read only source bind mount, a solve service mounting only the
app workspace, and a verify service running the test suite directly, all
on one internal bridge network.

## Teardown

```bash
docker compose down --volumes --remove-orphans
```

This removes the containers and the network. The database data directory
is tmpfs, so every fresh stack initializes from db/init and reseeds from
the fixture catalog. The image can be removed with
`docker image rm search-evolution-sandbox-app:3.0.0` when a fully clean
host is required.

## Verify a checkout

```bash
bash qa_artifacts/verify_all.sh
python3 qa_artifacts/verify_checksums.py
docker compose run --rm verify
```

Local verification runs in temporary copies and never mutates the tracked
tree. It covers the failing baseline, both passing implementations,
negative controls, mutation testing, milestone checkpoints, the
compliance and SPDX scan, and checksums. The compose verify run adds the
live PostgreSQL, Redis, and HTTP integration suite against healthy
services.

## Grade a candidate

Apply the candidate change to the app workspace, then run
`docker compose run --rm verify`. The suite is behavior based and covers
ranking, filters, matching, personalization, diversity, snapshots,
metrics, integrity checks, and live persistence, caching, and HTTP
roundtrips.

## Troubleshooting

1. Import errors inside a container usually mean the app mount is missing.
   Confirm the compose volume maps the local app directory to /app/app.
2. A stale api response after editing source usually means the stack was
   started before the edit and the engine module reload has not seen a new
   modification time. Restart the api service to force a clean load.
3. Checksum failures mean a tracked file changed after the manifest was
   generated. Regenerate qa_artifacts/checksums.sha256 from the repository
   root over every file except the manifest itself and the git directory.
4. A mutation survivor means the suite no longer detects a semantic
   change. Strengthen the behavior test for that behavior before
   regenerating the mutation report.
5. Database connection failures during startup are retried with bounded
   backoff in the store and cache layers. Persistent failures point at
   the db or cache healthcheck; inspect them with `docker compose ps`.

## Rollback

The baseline workspace is the committed app directory. Restoring it is a
plain checkout of that path, and the reference and alternative patches
apply cleanly on top of it with solution/solve.sh, using ALT=1 for the
alternative. Snapshots produced by the service are plain JSON and can be
restored by either implementation.
