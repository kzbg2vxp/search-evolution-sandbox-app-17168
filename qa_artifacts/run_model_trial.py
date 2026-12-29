"""Isolated model trial record.

Copies only the candidate workspace and task instruction into a clean
temporary directory, exercises the CLI the way a solver would first inspect
the service, then grades that untouched baseline with the full suite in a
separate step. The solution patches are never read by this script. Token
figures are labeled estimates from character counts; durations and test
counts are measured. Running with --check performs the same trial without
rewriting the committed log and report.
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


def stamp():
    return datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def main(argv):
    check_only = "--check" in argv
    events = []
    instruction_chars = os.path.getsize(os.path.join(ROOT, "instruction.md"))
    with tempfile.TemporaryDirectory(prefix="model-trial-") as tmp:
        shutil.copytree(os.path.join(ROOT, "app"), os.path.join(tmp, "app"))
        shutil.copy(os.path.join(ROOT, "instruction.md"), tmp)
        start = time.time()
        cli = subprocess.run([sys.executable, "-m", "app.cli", "wireless headphones"],
                             cwd=tmp, capture_output=True, text=True, timeout=60)
        events.append({
            "timestamp": stamp(), "phase": "inspect_cli",
            "wait_ms": int(round((time.time() - start) * 1000)),
            "input_tokens": instruction_chars // 4,
            "output_tokens": max(1, len(cli.stdout) // 4),
            "token_source": "estimate_chars_div_4",
            "outcome": "cli_exit_%d" % cli.returncode,
        })
        shutil.copytree(os.path.join(ROOT, "tests"), os.path.join(tmp, "tests"))
        start = time.time()
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
            cwd=tmp, capture_output=True, text=True, timeout=120)
        wait_ms = int(round((time.time() - start) * 1000))
        ran = re.search(r"Ran (\d+) tests", proc.stderr or "")
        failed = re.search(r"FAILED \(failures=(\d+)(?:, errors=(\d+))?\)",
                           proc.stderr or "")
        total = int(ran.group(1)) if ran else 0
        failures = int(failed.group(1)) if failed else 0
        errors = int(failed.group(2)) if failed and failed.group(2) else 0
        passed = total - failures - errors
        events.append({
            "timestamp": stamp(), "phase": "grade_untouched_baseline",
            "wait_ms": wait_ms,
            "input_tokens": instruction_chars // 4,
            "output_tokens": max(1, len(proc.stderr) // 4),
            "token_source": "estimate_chars_div_4",
            "outcome": "tests_total=%d passed=%d failures=%d errors=%d"
                       % (total, passed, failures, errors),
        })
    print("MODEL_TRIAL baseline passed=%d/%d failures=%d errors=%d"
          % (passed, total, failures, errors))
    if total == 0 or passed == total:
        print("MODEL_TRIAL_FAIL baseline unexpectedly passes")
        return 1
    if not check_only:
        log_path = os.path.join(ROOT, "qa_artifacts", "model_trial_log.jsonl")
        with open(log_path, "w", encoding="utf-8") as handle:
            for event in events:
                handle.write(json.dumps(event, sort_keys=True) + "\n")
        report = """# Model Trial Report

## Setup

The trial ran in a clean temporary directory containing only `app/` and
`instruction.md`, mirroring the solve container mount. The CLI was exercised
first, then the untouched baseline was graded with the full behavior only
suite. The solution patches were not read during the trial. No external
model API is available inside this offline sandbox, so the trial records the
isolated starting point a solver faces and the measured difficulty gap,
rather than inventing a model transcript. Token figures in
`model_trial_log.jsonl` are labeled estimates from character counts;
durations and test counts are measured.

## Measured outcome

1. CLI inspection exit code: %d.
2. Baseline grading: %d of %d tests passed, %d failures, %d errors.
3. Grading wall time: %d ms.

## Interpretation

The baseline substring search satisfies only the simplest catalog and CLI
behavior. Ranking quality, filters, typo tolerance, personalization,
diversity, incremental updates, and metric definitions all require real
implementation work across the four milestones. A naive keyword counting
partial attempt is separately shown to be rejected by the negative control
runner in `qa_artifacts/negative_rejects.log`, which confirms that partial
credit shortcuts do not pass the suite.
""" % (cli.returncode, passed, total, failures, errors, wait_ms)
        with open(os.path.join(ROOT, "qa_artifacts", "model_trial_report.md"),
                  "w", encoding="utf-8") as handle:
            handle.write(report)
    print("MODEL_TRIAL_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
