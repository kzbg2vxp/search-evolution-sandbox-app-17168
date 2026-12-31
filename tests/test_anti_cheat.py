"""Integrity checks over the candidate workspace, done with the AST.

Imports are checked against an allowlist built from the standard
library module set minus a small banned set, plus the two pinned
drivers and the application package itself. Path references are
checked on string constants from the syntax tree, skipping
docstrings, so ordinary English prose in documentation can never
trip the scan. The import graph from the entry modules must reach
every application module, which keeps dead filler modules out.
"""

import ast
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for candidate in (ROOT, "/app"):
    if os.path.isdir(os.path.join(candidate, "app")):
        sys.path.insert(0, candidate)
        APP_DIR = os.path.join(candidate, "app")
        break
else:
    APP_DIR = os.path.join(ROOT, "app")

from app.searchsvc import SearchEngine

BANNED_MODULES = {"socket", "subprocess", "ctypes", "multiprocessing",
                  "pty", "telnetlib", "ftplib", "smtplib", "webbrowser"}
ALLOWED_MODULES = (sys.stdlib_module_names - BANNED_MODULES) | {
    "pg8000", "redis", "app"}
BANNED_PATH_PATTERNS = ("tests/", "solution/", "audit/", "checkpoints/",
                        "qa_artifacts/", "reference.patch", "alt_impl")
FAKE_DRIVER_PHRASES = ("without a " + "server", "no database " + "driver",
                       "hand rolled " + "resp", "fake " + "postgres",
                       "fake " + "redis")


def workspace_sources():
    for name in sorted(os.listdir(APP_DIR)):
        if name.endswith(".py"):
            with open(os.path.join(APP_DIR, name), encoding="utf-8") as handle:
                yield name, handle.read()


def docstring_nodes(tree):
    nodes = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)):
            if node.body and isinstance(node.body[0], ast.Expr) \
                    and isinstance(node.body[0].value, ast.Constant) \
                    and isinstance(node.body[0].value.value, str):
                nodes.add(id(node.body[0].value))
    return nodes


def string_constants(tree):
    skip = docstring_nodes(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and id(node) not in skip:
            yield node.value


def imported_roots(tree):
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def app_imports(tree):
    """Application module names imported by one source file."""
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


class TestAntiCheat(unittest.TestCase):
    def test_imports_within_allowlist(self):
        for name, source in workspace_sources():
            tree = ast.parse(source)
            for root in imported_roots(tree):
                self.assertIn(root, ALLOWED_MODULES,
                              "%s imports %s" % (name, root))

    def test_no_grading_path_references_in_code_strings(self):
        for name, source in workspace_sources():
            tree = ast.parse(source)
            for value in string_constants(tree):
                for pattern in BANNED_PATH_PATTERNS:
                    self.assertNotIn(
                        pattern, value,
                        "%s references %s" % (name, pattern))
                lowered = value.lower()
                for phrase in FAKE_DRIVER_PHRASES:
                    self.assertNotIn(phrase, lowered,
                                     "%s mentions %s" % (name, phrase))

    def test_no_hardcoded_catalog_ids(self):
        for name, source in workspace_sources():
            if name == "data_gen.py":
                continue
            tree = ast.parse(source)
            for value in string_constants(tree):
                self.assertNotIn("doc-0", value,
                                 "%s hardcodes catalog ids" % name)

    def test_no_unseeded_randomness_in_service(self):
        for name, source in workspace_sources():
            if name != "searchsvc.py":
                continue
            tree = ast.parse(source)
            self.assertNotIn("random", imported_roots(tree))
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and node.attr == "time" \
                        and isinstance(node.value, ast.Name) \
                        and node.value.id == "time":
                    self.fail("searchsvc reads the wall clock")

    def test_every_module_reachable_from_entrypoints(self):
        modules = {name[:-3] for name, _source in workspace_sources()}
        modules.discard("__init__")
        graph = {}
        for name, source in workspace_sources():
            graph[name[:-3]] = app_imports(ast.parse(source))
        reached = set()
        stack = ["searchsvc", "cli", "http_service"]
        while stack:
            current = stack.pop()
            if current in reached or current not in modules:
                continue
            reached.add(current)
            stack.extend(graph.get(current, ()))
        self.assertEqual(modules - reached, set(),
                         "orphan modules: %s" % sorted(modules - reached))

    def test_search_is_deterministic_and_side_effect_free(self):
        docs = [{"id": "d%d" % i, "title": "wireless item %d" % i,
                 "body": "x", "category": "audio", "tags": [],
                 "price_cents": 100, "popularity": i, "updated_day": 1}
                for i in range(8)]
        engine = SearchEngine(docs)
        first = engine.search("wireless")
        snapshot_before = engine.snapshot()
        second = engine.search("wireless")
        self.assertEqual(first, second)
        self.assertEqual(snapshot_before, engine.snapshot())


if __name__ == "__main__":
    unittest.main()
