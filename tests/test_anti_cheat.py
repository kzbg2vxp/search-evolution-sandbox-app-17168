"""Anti cheat checks over the candidate workspace.

The workspace must solve the task from the specification alone: no reading
grading or solution material, no network access, no hardcoded catalog ids,
and deterministic output.
"""

import ast
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app.searchsvc import SearchEngine


def workspace_sources():
    app_dir = os.path.join(ROOT, "app")
    for name in sorted(os.listdir(app_dir)):
        if name.endswith(".py"):
            with open(os.path.join(app_dir, name), encoding="utf-8") as handle:
                yield name, handle.read()


class TestAntiCheat(unittest.TestCase):
    def test_no_forbidden_paths_or_network_modules(self):
        banned_text = ["/tests", "/solution", "/checkpoints", "qa_artifacts",
                       "reference.patch", "alt_impl"]
        banned_modules = {"socket", "urllib", "requests", "http", "ftplib",
                          "subprocess"}
        for name, source in workspace_sources():
            if name == "cli.py":
                banned_here = [t for t in banned_text]
            else:
                banned_here = banned_text
            for needle in banned_here:
                self.assertNotIn(needle, source, "%s mentions %s" % (name, needle))
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertNotIn(alias.name.split(".")[0], banned_modules,
                                         "%s imports %s" % (name, alias.name))
                elif isinstance(node, ast.ImportFrom) and node.module:
                    self.assertNotIn(node.module.split(".")[0], banned_modules,
                                     "%s imports %s" % (name, node.module))

    def test_no_hardcoded_catalog_ids(self):
        for name, source in workspace_sources():
            if name == "data_gen.py":
                continue
            self.assertNotIn("doc-0", source, "%s hardcodes catalog ids" % name)

    def test_no_unseeded_randomness_in_service(self):
        for name, source in workspace_sources():
            if name == "searchsvc.py":
                self.assertNotIn("random", source)
                self.assertNotIn("time.time", source)

    def test_search_is_deterministic_and_side_effect_free(self):
        docs = [{"id": "d%d" % i, "title": "wireless item %d" % i, "body": "x",
                 "category": "audio", "tags": [], "price_cents": 100,
                 "popularity": i, "updated_day": 1} for i in range(8)]
        engine = SearchEngine(docs)
        first = engine.search("wireless")
        snapshot_before = engine.snapshot()
        second = engine.search("wireless")
        self.assertEqual(first, second)
        self.assertEqual(snapshot_before, engine.snapshot())


if __name__ == "__main__":
    unittest.main()
