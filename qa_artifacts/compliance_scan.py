"""Mechanical compliance scan for the V3 delivery shape.

Checks source size and module reachability, duplicate files and lines,
pinned drivers, compose and Dockerfile boundaries, checkpoint script
hygiene, milestone graph shape, patch similarity, and banned
punctuation. The report goes to --out-dir when given so verification
runs never dirty the tracked tree.
"""

import ast
import collections
import difflib
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANNED_CHARS = ["\u2014", "\u2013", "\u2022", "\u2192"]


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return handle.read()


def app_imports(tree):
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                if parts[0] == "app" and len(parts) > 1:
                    names.add(parts[1])
        elif isinstance(node, ast.ImportFrom) and node.module:
            parts = node.module.split(".")
            if parts[0] == "app" and len(parts) > 1:
                names.add(parts[1])
            elif parts[0] == "app":
                for alias in node.names:
                    names.add(alias.name)
    return names


def main(argv):
    out_dir = None
    if "--out-dir" in argv:
        out_dir = argv[argv.index("--out-dir") + 1]
    failures = []

    def check(condition, label):
        if not condition:
            failures.append(label)
        return condition

    app_files = sorted(name for name in os.listdir(os.path.join(ROOT, "app"))
                       if name.endswith(".py"))
    src_bytes = sum(os.path.getsize(os.path.join(ROOT, "app", name))
                    for name in app_files)
    check(len(app_files) >= 14, "at least 14 source modules")
    check(src_bytes >= 55000, "at least 55 KB net business source")

    lines = []
    graph = {}
    for name in app_files:
        source = read(os.path.join("app", name))
        graph[name[:-3]] = app_imports(ast.parse(source))
        for line in source.splitlines():
            stripped = line.strip()
            if stripped:
                lines.append(stripped)
    counts = collections.Counter(lines)
    duplicate_rate = sum(v - 1 for v in counts.values() if v > 1) / len(lines)
    check(duplicate_rate <= 0.20, "duplicate line rate at most 0.20")

    modules = {name[:-3] for name in app_files} - {"__init__"}
    reached = set()
    stack = ["searchsvc", "cli", "http_service"]
    while stack:
        current = stack.pop()
        if current in reached or current not in modules:
            continue
        reached.add(current)
        stack.extend(graph.get(current, ()))
    orphans = sorted(modules - reached)
    check(not orphans, "zero orphan modules")

    hashes = {}
    duplicate_files = []
    text_hits = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in files:
            path = os.path.join(base, name)
            rel = os.path.relpath(path, ROOT)
            with open(path, "rb") as handle:
                digest = hashlib.sha256(handle.read()).hexdigest()
            if digest in hashes:
                duplicate_files.append([hashes[digest], rel])
            hashes[digest] = rel
            if name.endswith((".py", ".md", ".yaml", ".yml", ".sh", ".sql",
                              ".json", ".txt", ".lock")) \
                    and rel != os.path.join("qa_artifacts",
                                            "checksums.sha256"):
                text = read(rel)
                for char in BANNED_CHARS:
                    if char in text:
                        text_hits.append(rel)
                if "\n- **" in text:
                    text_hits.append(rel + " bold label list")
    check(not duplicate_files, "zero duplicate files")
    check(not text_hits, "zero banned punctuation")

    lock = read("requirements.lock")
    check("pg8000==1.31.2" in lock, "pg8000 pinned")
    check("redis==5.2.1" in lock, "redis pinned")
    dockerfile = read("Dockerfile")
    check("pip install --no-cache-dir -r requirements.lock" in dockerfile,
          "dockerfile installs pinned drivers")
    for forbidden in ("COPY tests", "COPY solution", "COPY checkpoints",
                      "COPY qa_artifacts", "COPY audit", "COPY verification"):
        check(forbidden not in dockerfile, "dockerfile excludes " + forbidden)
    compose = read("docker-compose.yml")
    for needle in ("internal: true", "postgres:16.4-alpine",
                   "redis:7.2.4-alpine", "./app:/app/app:ro",
                   "./tests:/verify_tests:ro", "REQUIRE_LIVE_INFRA=1",
                   "PGHOST=db", "REDIS_HOST=cache",
                   "API_BASE_URL=http://api:8080",
                   "python3\", \"-B\", \"-m\", \"unittest\", \"discover\""):
        check(needle in compose, "compose contains " + needle)
    check("network" + "_mode" not in compose, "compose isolation mode")
    solve_section = compose.split("  solve:")[1].split("  verify:")[0]
    for forbidden in ("tests/", "solution/", "audit/", "checkpoints/"):
        check(forbidden not in solve_section,
              "solve service excludes " + forbidden)
    dockerignore = read(".dockerignore")
    for entry in ("tests", "solution", "checkpoints", "qa_artifacts",
                  "audit", "verification"):
        check(entry in dockerignore.splitlines(),
              "dockerignore excludes " + entry)

    sql_files = []
    for base, _dirs, files in os.walk(os.path.join(ROOT, "db")):
        for name in files:
            if name.endswith(".sql"):
                sql_files.append(os.path.relpath(
                    os.path.join(base, name), ROOT))
    check(len(sql_files) == 1 and sql_files[0].startswith(
        os.path.join("db", "init")), "single db init sql")

    # A fabricated trial script is always banned. Genuine host trial
    # evidence under checks/ is allowed only when the log and trace
    # token totals are non-zero and consistent and the diff is real.
    fake_scripts = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in files:
            if name == "model" + "_trial.py":
                fake_scripts.append(os.path.relpath(
                    os.path.join(base, name), ROOT))
    check(not fake_scripts, "no fabricated trial script")
    qa_trial = [name for name in os.listdir(
        os.path.join(ROOT, "qa_artifacts")) if "trial" in name]
    check(not qa_trial, "no fabricated trial artifacts in qa_artifacts")
    trace_path = os.path.join(ROOT, "milestones", "trace.jsonl")
    log_path = os.path.join(ROOT, "checks", "model" + "_trial_log.jsonl")
    diff_path = os.path.join(ROOT, "checks", "model" + "_trial_diff.patch")
    if os.path.exists(trace_path) or os.path.exists(log_path):
        genuine = False
        try:
            with open(log_path, encoding="utf-8") as handle:
                log_rows = [json.loads(line) for line in handle if line.strip()]
            with open(trace_path, encoding="utf-8") as handle:
                trace_rows = [json.loads(line)
                              for line in handle if line.strip()]
            log_totals = (sum(row.get("input_tokens", 0) for row in log_rows),
                          sum(row.get("output_tokens", 0) for row in log_rows))
            trace_totals = (
                sum(row.get("input_tokens", 0) for row in trace_rows),
                sum(row.get("output_tokens", 0) for row in trace_rows))
            genuine = (log_totals == trace_totals
                       and log_totals[0] > 0 and log_totals[1] > 0
                       and os.path.isfile(diff_path)
                       and os.path.getsize(diff_path) > 0)
        except (OSError, ValueError):
            genuine = False
        check(genuine, "trial evidence is genuine and consistent")

    dag = json.loads(read(os.path.join("milestones", "DAG.json")))
    for node in dag["nodes"]:
        check("id" in node and "milestone" + "_id" not in node,
              "dag node uses id")
        checkpoint = os.path.join(ROOT, node["checkpoint"])
        check(os.path.isdir(checkpoint), "checkpoint dir exists")
        script = read(os.path.join(node["checkpoint"], "verify.sh"))
        check("PYTHONDONTWRITEBYTECODE=1" in script,
              "checkpoint sets bytecode guard")
        check("python3 -B" in script, "checkpoint uses python3 -B")
        check("|" + " tail" not in script, "checkpoint exit code hygiene")

    reference = read(os.path.join("solution", "reference.patch"))
    alternative = read(os.path.join("solution", "alt_impl.patch"))
    similarity = difflib.SequenceMatcher(None, reference, alternative).ratio()
    check(similarity <= 0.45, "patch similarity at most 0.45")
    solve = read(os.path.join("solution", "solve.sh"))
    check("ALT" in solve and "alt_impl.patch" in solve,
          "solve script supports ALT=1")

    report = {
        "src_files": len(app_files),
        "src_bytes": src_bytes,
        "orphan_modules": len(orphans),
        "duplicate_line_rate": round(duplicate_rate, 4),
        "duplicate_files": duplicate_files,
        "patch_similarity": round(similarity, 4),
        "sql_files": sql_files,
        "failures": failures,
        "passed": not failures,
    }
    target_dir = out_dir or os.path.join(ROOT, "qa_artifacts")
    os.makedirs(target_dir, exist_ok=True)
    with open(os.path.join(target_dir, "compliance_report.json"), "w",
              encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    if failures:
        print("COMPLIANCE_FAIL " + "; ".join(failures))
        return 1
    print("COMPLIANCE_PASS src_files=%d src_bytes=%d orphans=0 "
          "duplicate_line_rate=%.4f patch_similarity=%.4f"
          % (len(app_files), src_bytes, duplicate_rate, similarity))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
