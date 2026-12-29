"""Milestone and checkpoint replay verification.

Validates that milestones/DAG.json is acyclic, that every milestone has a
checkpoint directory with state and spec files, and that each milestone test
class passes against the reference implementation in a temporary copy. With
no arguments it also refreshes milestones/trace.jsonl and
qa_artifacts/milestones_report.json from the measured run; token counts in
the trace are labeled estimates derived from character counts, while
wait_ms values are measured wall clock durations.
"""

import datetime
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
    instruction_chars = os.path.getsize(os.path.join(ROOT, "instruction.md"))
    trace_rows = []
    report_rows = []
    with tempfile.TemporaryDirectory(prefix="replay-") as tmp:
        shutil.copytree(os.path.join(ROOT, "app"), os.path.join(tmp, "app"))
        shutil.copytree(os.path.join(ROOT, "tests"), os.path.join(tmp, "tests"))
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
            assert state["milestone_id"] == milestone_id
            assert os.path.exists(os.path.join(checkpoint_dir, "spec.md"))
            start = time.time()
            proc = subprocess.run(
                [sys.executable, "-m", "unittest", node["test_class"]],
                cwd=tmp, capture_output=True, text=True, timeout=120)
            wait_ms = int(round((time.time() - start) * 1000))
            ran = re.search(r"Ran (\d+) tests", proc.stderr or "")
            passed = proc.returncode == 0
            print("%s %s tests=%s wait_ms=%d" % (
                "PASS" if passed else "FAIL", milestone_id,
                ran.group(1) if ran else "?", wait_ms))
            if not passed:
                print(proc.stderr[-2000:])
                return 1
            output_chars = len(proc.stdout) + len(proc.stderr)
            trace_rows.append({
                "timestamp": datetime.datetime.now(datetime.timezone.utc)
                .strftime("%Y-%m-%dT%H:%M:%SZ"),
                "milestone_id": milestone_id,
                "wait_ms": wait_ms,
                "input_tokens": instruction_chars // 4,
                "output_tokens": max(1, output_chars // 4),
                "token_source": "estimate_chars_div_4",
            })
            report_rows.append({
                "milestone_id": milestone_id,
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
        with open(os.path.join(ROOT, "milestones", "trace.jsonl"), "w",
                  encoding="utf-8") as handle:
            for row in trace_rows:
                handle.write(json.dumps(row, sort_keys=True) + "\n")
        with open(os.path.join(ROOT, "qa_artifacts", "milestones_report.json"),
                  "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, sort_keys=True)
            handle.write("\n")
    print("MILESTONES_PASS order=%s" % ",".join(order))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
