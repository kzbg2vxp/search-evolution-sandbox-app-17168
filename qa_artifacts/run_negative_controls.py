"""Negative control runner.

Applies each partial or shortcut patch in qa_artifacts/negative_controls to a
fresh copy of the baseline workspace and runs the full grading suite. Every
control must be rejected, meaning the suite must fail. Exits non zero if any
control slips through.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_control(patch_path):
    name = os.path.basename(patch_path)
    with tempfile.TemporaryDirectory(prefix="negctl-") as tmp:
        shutil.copytree(os.path.join(ROOT, "app"), os.path.join(tmp, "app"))
        shutil.copytree(os.path.join(ROOT, "tests"), os.path.join(tmp, "tests"))
        shutil.copytree(os.path.join(ROOT, "fixtures"), os.path.join(tmp, "fixtures"))
        applied = subprocess.run(
            [sys.executable,
             os.path.join(ROOT, "solution", "apply_patch.py"), patch_path],
            cwd=tmp,
                                 capture_output=True, text=True)
        if applied.returncode != 0:
            return name, False, "patch did not apply: " + applied.stderr.strip()
        start = time.time()
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
            cwd=tmp, capture_output=True, text=True, timeout=120)
        elapsed = time.time() - start
        tail = (proc.stderr or proc.stdout).strip().splitlines()
        summary = tail[-1] if tail else "no output"
        ran = re.search(r"Ran (\d+) tests", proc.stderr or "")
        rejected = proc.returncode != 0
        detail = "tests=%s result=%s elapsed_sec=%.2f" % (
            ran.group(1) if ran else "?", summary, elapsed)
        return name, rejected, detail


def main():
    controls_dir = os.path.join(ROOT, "qa_artifacts", "negative_controls")
    patches = sorted(os.path.join(controls_dir, name)
                     for name in os.listdir(controls_dir)
                     if name.endswith(".patch"))
    print("negative controls: %d patches" % len(patches))
    failures = 0
    for patch_path in patches:
        name, rejected, detail = run_control(patch_path)
        print("%s %s %s" % ("REJECTED" if rejected else "ACCEPTED", name, detail))
        if not rejected:
            failures += 1
    if failures or len(patches) < 3:
        print("NEGATIVE_CONTROLS_FAIL failures=%d" % failures)
        return 1
    print("NEGATIVE_CONTROLS_PASS rejected=%d/%d" % (len(patches), len(patches)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
