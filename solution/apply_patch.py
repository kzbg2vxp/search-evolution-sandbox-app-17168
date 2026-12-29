#!/usr/bin/env python3
"""Apply a unified diff using only the Python standard library.

This replaces any dependency on external version control or patch tools,
so verification runs inside a bare python:3.12-slim container with no
network and no extra packages. Usage:

    python3 solution/apply_patch.py <patch-file> [target-root]

Supports the subset of unified diff this repository ships: one or more
files, hunks with context, additions, removals, new files created from
/dev/null, deleted files, and the no-newline marker. Context and removed
lines must match the target file exactly at the hunk position; a small
search window tolerates line drift. Any mismatch exits non zero and
leaves every target file untouched (all files are staged in memory and
written only after the whole patch validates).
"""

import os
import re
import sys

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def strip_prefix(path):
    path = path.strip().split("\t")[0]
    if path == "/dev/null":
        return None
    if path.startswith(("a/", "b/")):
        path = path[2:]
    return path


def parse_patch(text):
    """Return a list of (old_path, new_path, hunks) file patches."""
    files = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if not lines[i].startswith("--- "):
            i += 1
            continue
        old_path = strip_prefix(lines[i][4:])
        if i + 1 >= len(lines) or not lines[i + 1].startswith("+++ "):
            raise ValueError("malformed file header at line %d" % (i + 1))
        new_path = strip_prefix(lines[i + 1][4:])
        i += 2
        hunks = []
        while i < len(lines) and lines[i].startswith("@@ "):
            match = HUNK_RE.match(lines[i])
            if not match:
                raise ValueError("malformed hunk header: %r" % lines[i])
            old_start = int(match.group(1))
            old_count = int(match.group(2)) if match.group(2) else 1
            new_count = int(match.group(4)) if match.group(4) else 1
            i += 1
            body = []
            seen_old = seen_new = 0
            while i < len(lines) and (seen_old < old_count or seen_new < new_count):
                line = lines[i]
                if line.startswith("\\"):
                    body.append(line)
                    i += 1
                    continue
                if line == "":
                    line = " "
                tag = line[0]
                if tag not in " +-":
                    raise ValueError("malformed hunk line: %r" % line)
                body.append(line)
                if tag in " -":
                    seen_old += 1
                if tag in " +":
                    seen_new += 1
                i += 1
            if i < len(lines) and lines[i].startswith("\\"):
                body.append(lines[i])
                i += 1
            hunks.append((old_start, body))
        if not hunks:
            raise ValueError("file patch without hunks: %s" % (new_path or old_path))
        files.append((old_path, new_path, hunks))
    if not files:
        raise ValueError("no file patches found")
    return files


def apply_hunks(original_lines, hunks, label):
    """Apply hunks to a list of lines (without trailing newlines)."""
    result = list(original_lines)
    offset = 0
    for old_start, body in hunks:
        old_block = [ln[1:] for ln in body if ln[0] in " -"]
        new_block = [ln[1:] for ln in body if ln[0] in " +"]
        expected = max(old_start - 1, 0) + offset
        position = None
        for candidate in _search_order(expected, len(result), len(old_block)):
            if result[candidate:candidate + len(old_block)] == old_block:
                position = candidate
                break
        if position is None:
            raise ValueError(
                "context mismatch in %s near line %d" % (label, old_start))
        result[position:position + len(old_block)] = new_block
        offset += len(new_block) - len(old_block)
    return result


def _search_order(expected, total, block_len):
    limit = max(total - block_len, 0)
    expected = min(max(expected, 0), limit)
    yield expected
    for distance in range(1, 51):
        if expected - distance >= 0:
            yield expected - distance
        if expected + distance <= limit:
            yield expected + distance


def apply_patch(patch_path, root):
    with open(patch_path, encoding="utf-8") as handle:
        file_patches = parse_patch(handle.read())
    staged = {}
    deletions = []
    for old_path, new_path, hunks in file_patches:
        label = new_path or old_path
        if old_path is None:
            original = []
        else:
            source = os.path.join(root, old_path)
            with open(source, encoding="utf-8") as handle:
                original = handle.read().splitlines()
        updated = apply_hunks(original, hunks, label)
        if new_path is None:
            deletions.append(os.path.join(root, old_path))
        else:
            staged[os.path.join(root, new_path)] = "\n".join(updated) + "\n"
    for path, content in staged.items():
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
    for path in deletions:
        if os.path.exists(path):
            os.remove(path)
    return [new or old for old, new, _ in file_patches]


def main(argv):
    if len(argv) < 2 or len(argv) > 3:
        print("usage: apply_patch.py <patch-file> [target-root]",
              file=sys.stderr)
        return 2
    root = argv[2] if len(argv) == 3 else os.getcwd()
    try:
        changed = apply_patch(argv[1], root)
    except (OSError, ValueError) as exc:
        print("APPLY_PATCH_FAIL %s" % exc, file=sys.stderr)
        return 1
    print("applied %s to %s" % (os.path.basename(argv[1]), ", ".join(changed)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
