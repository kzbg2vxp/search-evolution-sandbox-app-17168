"""Milestone and checkpoint replay verification.

Validates that milestones/DAG.json is acyclic, that every milestone
node uses an id and points at an existing checkpoint directory with a
verify script, and that each milestone test class passes against the
reference implementation in a temporary copy. With no arguments it
refreshes qa_artifacts/milestones_report.json from the measured run;
--check leaves the tracked tree untouched.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def topological_order(dag):
    deps = {node["id"]: set() for node in dag["nodes"]}
    for edge in dag["edges"]:
        deps[edge["to"]].add(edge["from"])
    order = []
    ready = sorted(mid for mid, need in deps.items() if not need)
    while ready:
        current = ready.pop(0)
        order.append(current)
        for mid, need in deps.items():
            if current in need:
                need.discard(current)
                if not need and mid not in order and mid not in ready:
                    ready.append(mid)
        ready.sort()
    if len(order) != len(deps):
        raise SystemExit("DAG_CYCLE detected in milestones/DAG.json")
    return order


def main(argv):
    check_only = "--check" in argv
    dag = load_json(os.path.join(ROOT, "milestones", "DAG.json"))
    order = topological_order(dag)
    nodes = {node["id"]: node for node in dag["nodes"]}
    report_rows = []
    with tempfile.TemporaryDirectory(prefix="replay-") as tmp:
        for name in ("app", "tests", "fixtures"):
            shutil.copytree(os.path.join(ROOT, name), os.path.join(tmp, name))
        applied = subprocess.run(
            [sys.executable, os.path.join(ROOT, "solution", "apply_patch.py"),
             os.path.join(ROOT, "solution", "reference.patch")],
            cwd=tmp, capture_output=True, text=True)
        if applied.returncode != 0:
            print("REPLAY_FAIL reference patch: " + applied.stderr.strip())
            return 1
        for milestone_id in order:
            node = nodes[milestone_id]
            checkpoint_dir = os.path.join(ROOT, node["checkpoint"])
            state = load_json(os.path.join(checkpoint_dir, "checkpoint.json"))
            assert state["id"] == milestone_id
            assert os.path.exists(os.path.join(checkpoint_dir, "spec.md"))
            assert os.access(os.path.join(checkpoint_dir, "verify.sh"),
                             os.X_OK)
            start = time.time()
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
            proc = subprocess.run(
                [sys.executable, "-B", "-m", "unittest", node["test_class"]],
                cwd=tmp, capture_output=True, text=True, timeout=120, env=env)
            wait_ms = int(round((time.time() - start) * 1000))
            ran = re.search(r"Ran (\d+) tests", proc.stderr or "")
            passed = proc.returncode == 0
            print("%s %s tests=%s wait_ms=%d" % (
                "PASS" if passed else "FAIL", milestone_id,
                ran.group(1) if ran else "?", wait_ms))
            if not passed:
                print(proc.stderr[-2000:])
                return 1
            report_rows.append({
                "id": milestone_id,
                "title": node["title"],
                "checkpoint": node["checkpoint"],
                "test_class": node["test_class"],
                "tests_run": int(ran.group(1)) if ran else 0,
                "status": "pass",
                "wait_ms": wait_ms,
            })
    report = {"dag_order": order, "acyclic": True, "milestones": report_rows,
              "all_pass": True}
    if not check_only:
        with open(os.path.join(ROOT, "qa_artifacts",
                               "milestones_report.json"), "w",
                  encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, sort_keys=True)
            handle.write("\n")
    print("MILESTONES_PASS order=%s" % ",".join(order))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
