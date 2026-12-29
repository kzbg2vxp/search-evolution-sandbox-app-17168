"""Behavior only grading suite for the search evolution task.

Tests import the public API from app.searchsvc and assert observable
behavior from instruction.md. They never inspect implementation internals,
so both the reference and the alternative implementation must pass.
"""

import json
import math
import os
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.searchsvc import SearchEngine, ab_variant, mrr, ndcg, recall_at_k, tokenize


def doc(doc_id, title, body="", category="audio", tags=None, price=1000,
        popularity=10, updated=50):
    return {"id": doc_id, "title": title, "body": body, "category": category,
            "tags": list(tags or []), "price_cents": price,
            "popularity": popularity, "updated_day": updated}


def ids(results):
    return [row["id"] for row in results]


class TestM1CoreRanking(unittest.TestCase):
    def test_tokenize_lowercase_punctuation_stopwords_short(self):
        self.assertEqual(tokenize("The Quick, brown-fox!"), ["quick", "brown", "fox"])
        self.assertEqual(tokenize("a I an of to"), [])
        self.assertEqual(tokenize("WiFi 6E router"), ["wifi", "6e", "router"])

    def test_title_match_outweighs_body_match(self):
        engine = SearchEngine([
            doc("a-body", "river guide", "kayak notes"),
            doc("z-title", "kayak guide", "river notes"),
        ])
        self.assertEqual(ids(engine.search("kayak"))[0], "z-title")

    def test_tag_match_outweighs_body_match(self):
        engine = SearchEngine([
            doc("b-body", "river guide", "kayak notes"),
            doc("a-tag", "river guide", "stone notes", tags=["kayak"]),
        ])
        self.assertEqual(ids(engine.search("kayak"))[0], "a-tag")

    def test_rare_term_outweighs_common_term(self):
        docs = [doc("z-rare", "zephyr lantern", "soft glow"),
                doc("a-common", "harbor lantern", "soft glow")]
        for i in range(8):
            docs.append(doc("filler-%d" % i, "harbor notes %d" % i, "harbor water"))
        engine = SearchEngine(docs)
        result = ids(engine.search("zephyr harbor"))
        self.assertLess(result.index("z-rare"), result.index("a-common"))

    def test_short_document_not_penalized(self):
        filler = " ".join("filler%d" % i for i in range(40))
        engine = SearchEngine([
            doc("a-long", "kayak", filler),
            doc("z-short", "kayak", "river"),
        ])
        self.assertEqual(ids(engine.search("kayak"))[0], "z-short")

    def test_term_frequency_saturates(self):
        filler = " ".join("word%d" % i for i in range(19))
        engine = SearchEngine([
            doc("many", "gear", "kayak " * 20),
            doc("once", "gear", "kayak " + filler),
        ])
        scores = {r["id"]: r["score"] for r in engine.search("kayak")}
        self.assertGreater(scores["many"], scores["once"])
        self.assertLess(scores["many"] / scores["once"], 6.0)

    def test_matching_more_query_terms_ranks_higher(self):
        engine = SearchEngine([
            doc("one", "wireless speaker", "room sound"),
            doc("both", "wireless headphones", "room sound"),
        ])
        self.assertEqual(ids(engine.search("wireless headphones"))[0], "both")

    def test_non_matching_documents_excluded(self):
        engine = SearchEngine([doc("a", "kayak guide"), doc("b", "tent guide")])
        self.assertEqual(ids(engine.search("kayak")), ["a"])

    def test_tie_break_popularity_then_id(self):
        engine = SearchEngine([
            doc("b-same", "kayak guide", "river", popularity=10),
            doc("a-same", "kayak guide", "river", popularity=10),
            doc("c-pop", "kayak guide", "river", popularity=900),
        ])
        self.assertEqual(ids(engine.search("kayak")),
                         ["c-pop", "a-same", "b-same"])

    def test_empty_and_stopword_query_popularity_order(self):
        engine = SearchEngine([
            doc("low", "alpha", popularity=5),
            doc("high", "beta", popularity=500),
            doc("mid", "gamma", popularity=50),
        ])
        self.assertEqual(ids(engine.search("")), ["high", "mid", "low"])
        self.assertEqual(ids(engine.search("the and of")), ["high", "mid", "low"])

    def test_limit_bounds_and_non_positive(self):
        engine = SearchEngine([doc("d%d" % i, "kayak %d" % i) for i in range(6)])
        self.assertEqual(len(engine.search("kayak", limit=2)), 2)
        self.assertEqual(engine.search("kayak", limit=0), [])
        self.assertEqual(engine.search("kayak", limit=-3), [])

    def test_result_shape_and_positive_scores(self):
        engine = SearchEngine([doc("a", "kayak guide")])
        row = engine.search("kayak")[0]
        self.assertEqual(set(row), {"id", "score", "category"})
        self.assertGreater(row["score"], 0)


class TestM2FiltersAndMatching(unittest.TestCase):
    def setUp(self):
        self.engine = SearchEngine([
            doc("cheap-audio", "wireless headphones", category="audio",
                tags=["bluetooth"], price=5000, popularity=100),
            doc("pricey-audio", "wireless headphones pro", category="audio",
                tags=["bluetooth", "studio"], price=20000, popularity=200),
            doc("shoes", "wireless trail shoes", category="outdoors",
                tags=["grip"], price=8000, popularity=300),
        ])

    def test_category_filter(self):
        result = ids(self.engine.search("wireless", category="outdoors"))
        self.assertEqual(result, ["shoes"])

    def test_max_price_inclusive_boundary(self):
        result = ids(self.engine.search("wireless", max_price_cents=5000))
        self.assertEqual(result, ["cheap-audio"])
        result = ids(self.engine.search("wireless", max_price_cents=4999))
        self.assertEqual(result, [])

    def test_tags_any_filter(self):
        result = ids(self.engine.search("wireless", tags_any=["grip", "studio"]))
        self.assertEqual(set(result), {"shoes", "pricey-audio"})

    def test_filters_combine_with_and(self):
        result = ids(self.engine.search(
            "wireless", category="audio", max_price_cents=10000,
            tags_any=["bluetooth"]))
        self.assertEqual(result, ["cheap-audio"])

    def test_empty_query_still_filtered(self):
        result = ids(self.engine.search("", category="audio"))
        self.assertEqual(result, ["pricey-audio", "cheap-audio"])

    def test_prefix_matching_finds_longer_term(self):
        engine = SearchEngine([doc("a", "headphones case"), doc("b", "tent pegs")])
        self.assertEqual(ids(engine.search("head")), ["a"])

    def test_exact_match_outranks_prefix_match(self):
        engine = SearchEngine([
            doc("a-prefix", "headphones case", "soft shell"),
            doc("z-exact", "head lamp", "soft shell"),
        ])
        self.assertEqual(ids(engine.search("head"))[0], "z-exact")

    def test_short_token_does_not_prefix_match(self):
        engine = SearchEngine([doc("a", "headphones case")])
        self.assertEqual(engine.search("he"), [])

    def test_typo_one_edit_finds_document(self):
        engine = SearchEngine([doc("a", "wireless headphones"),
                               doc("b", "camping tent")])
        self.assertEqual(ids(engine.search("headphons")), ["a"])
        self.assertEqual(ids(engine.search("wireles")), ["a"])

    def test_exact_outranks_typo_variant_document(self):
        engine = SearchEngine([
            doc("a-typo-doc", "headphons case", "soft shell"),
            doc("z-exact-doc", "headphones case", "soft shell"),
        ])
        self.assertEqual(ids(engine.search("headphones"))[0], "z-exact-doc")

    def test_short_token_does_not_typo_match(self):
        engine = SearchEngine([doc("a", "trail shoe")])
        self.assertEqual(engine.search("shos"), [])

    def test_case_and_punctuation_insensitive_search(self):
        engine = SearchEngine([doc("a", "Wireless Headphones!")])
        self.assertEqual(ids(engine.search("WIRELESS, headphones?")), ["a"])


class TestM3PersonalizationDiversityExperiments(unittest.TestCase):
    def test_recent_category_history_flips_order(self):
        engine = SearchEngine([
            doc("a-audio", "trail gear", "stone path", category="audio"),
            doc("z-outdoors", "trail gear", "stone path", category="outdoors"),
            doc("clicked", "tent", "canvas", category="outdoors"),
        ])
        plain = ids(engine.search("trail", now_day=100))
        self.assertEqual(plain[0], "a-audio")
        history = [{"doc_id": "clicked", "day": 100}] * 3
        boosted = ids(engine.search("trail", user_history=history, now_day=100))
        self.assertEqual(boosted[0], "z-outdoors")

    def test_ancient_history_barely_moves_results(self):
        engine = SearchEngine([
            doc("a-audio", "trail gear", "stone path", category="audio",
                popularity=200),
            doc("z-outdoors", "trail gear", "stone path", category="outdoors",
                popularity=10),
            doc("clicked", "tent", "canvas", category="outdoors"),
        ])
        history = [{"doc_id": "clicked", "day": 0}] * 3
        result = ids(engine.search("trail", user_history=history, now_day=200))
        self.assertEqual(result[0], "a-audio")

    def test_tag_affinity_boosts_shared_tag(self):
        engine = SearchEngine([
            doc("a-plain", "trail gear", "stone path", tags=["cotton"]),
            doc("z-tagged", "trail gear", "stone path", tags=["waterproof"]),
            doc("clicked", "rain shell", "canvas", category="outdoors",
                tags=["waterproof"]),
        ])
        history = [{"doc_id": "clicked", "day": 100}] * 4
        result = ids(engine.search("trail", user_history=history, now_day=100))
        self.assertEqual(result[0], "z-tagged")

    def test_diversity_cap_is_strict(self):
        docs = [doc("audio-%d" % i, "wireless item %d" % i, category="audio",
                    popularity=100 - i) for i in range(5)]
        docs.append(doc("out-1", "wireless shoes", category="outdoors",
                        popularity=1))
        engine = SearchEngine(docs)
        result = engine.search("wireless", limit=4, diversity_cap=2)
        categories = [row["category"] for row in result]
        self.assertLessEqual(categories.count("audio"), 2)
        self.assertIn("out-1", ids(result))
        self.assertEqual(len(result), 3)

    def test_freshness_breaks_otherwise_identical(self):
        engine = SearchEngine([
            doc("a-old", "kayak guide", "river", updated=0),
            doc("z-new", "kayak guide", "river", updated=100),
        ])
        self.assertEqual(ids(engine.search("kayak", now_day=100))[0], "z-new")

    def test_ab_variant_deterministic_and_balanced(self):
        first = [ab_variant("user-%d" % i, "ranking-v2") for i in range(400)]
        second = [ab_variant("user-%d" % i, "ranking-v2") for i in range(400)]
        self.assertEqual(first, second)
        self.assertTrue(set(first) <= {"treatment", "control"})
        self.assertGreater(first.count("treatment"), 120)
        self.assertLess(first.count("treatment"), 280)

    def test_ab_variant_depends_on_experiment(self):
        differs = any(ab_variant("user-%d" % i, "exp-one")
                      != ab_variant("user-%d" % i, "exp-two")
                      for i in range(200))
        self.assertTrue(differs)

    def test_unknown_history_document_ignored(self):
        engine = SearchEngine([doc("a", "kayak guide")])
        history = [{"doc_id": "missing", "day": 10}]
        self.assertEqual(ids(engine.search("kayak", user_history=history,
                                           now_day=10)), ["a"])


class TestM4IncrementalSnapshotMetrics(unittest.TestCase):
    def test_add_document_immediately_searchable(self):
        engine = SearchEngine([doc("a", "kayak guide")])
        engine.add_document(doc("b", "canoe guide"))
        self.assertEqual(ids(engine.search("canoe")), ["b"])

    def test_remove_document_tombstone_and_readd(self):
        engine = SearchEngine([doc("a", "kayak guide"), doc("b", "kayak pro")])
        engine.remove_document("a")
        self.assertEqual(ids(engine.search("kayak")), ["b"])
        self.assertEqual(ids(engine.search("")), ["b"])
        engine.add_document(doc("a", "kayak guide"))
        self.assertIn("a", ids(engine.search("kayak")))

    def test_update_document_replaces_text_and_price(self):
        engine = SearchEngine([doc("a", "kayak guide", price=9000)])
        engine.update_document(doc("a", "canoe guide", price=3000))
        self.assertEqual(engine.search("kayak"), [])
        self.assertEqual(ids(engine.search("canoe", max_price_cents=5000)), ["a"])

    def test_snapshot_restore_roundtrip_json(self):
        engine = SearchEngine([
            doc("a", "wireless headphones", tags=["bluetooth"], popularity=50),
            doc("b", "trail shoes", category="outdoors", popularity=80),
            doc("c", "wireless speaker", popularity=20),
        ])
        engine.remove_document("c")
        state = json.loads(json.dumps(engine.snapshot()))
        restored = SearchEngine.restore(state)
        self.assertEqual(ids(restored.search("wireless")),
                         ids(engine.search("wireless")))
        self.assertEqual(ids(restored.recommend(limit=2)),
                         ids(engine.recommend(limit=2)))
        self.assertNotIn("c", ids(restored.search("")))

    def test_recommend_cold_start_popularity_order(self):
        engine = SearchEngine([
            doc("low", "alpha", popularity=5),
            doc("high", "beta", popularity=500),
            doc("mid", "gamma", popularity=50),
        ])
        self.assertEqual(ids(engine.recommend(limit=3)), ["high", "mid", "low"])
        self.assertEqual(engine.recommend(limit=0), [])

    def test_recommend_affinity_and_excludes_history(self):
        engine = SearchEngine([
            doc("clicked", "tent", category="outdoors", popularity=10),
            doc("same-cat", "backpack", category="outdoors", popularity=5),
            doc("popular-audio", "headphones", category="audio", popularity=900),
        ])
        history = [{"doc_id": "clicked", "day": 100}] * 3
        result = ids(engine.recommend(user_history=history, limit=2, now_day=100))
        self.assertEqual(result[0], "same-cat")
        self.assertNotIn("clicked", result)

    def test_ndcg_perfect_and_discounted(self):
        gains = {"a": 3.0, "b": 2.0, "c": 1.0}
        self.assertAlmostEqual(ndcg(["a", "b", "c"], gains, 3), 1.0)
        expected = ((2.0 + 3.0 / math.log2(3) + 1.0 / math.log2(4))
                    / (3.0 + 2.0 / math.log2(3) + 1.0 / math.log2(4)))
        self.assertAlmostEqual(ndcg(["b", "a", "c"], gains, 3), expected)
        self.assertAlmostEqual(ndcg(["b", "a", "c"], gains, 1), 2.0 / 3.0)
        self.assertEqual(ndcg(["a"], {}, 3), 0.0)
        self.assertEqual(ndcg(["a"], gains, 0), 0.0)

    def test_mrr_positions(self):
        self.assertEqual(mrr(["a", "b"], {"a"}), 1.0)
        self.assertAlmostEqual(mrr(["x", "y", "a"], {"a"}), 1.0 / 3.0)
        self.assertEqual(mrr(["x", "y"], {"a"}), 0.0)
        self.assertEqual(mrr(["x"], set()), 0.0)

    def test_recall_at_k(self):
        self.assertAlmostEqual(recall_at_k(["a", "x", "b"], {"a", "b", "c"}, 3),
                               2.0 / 3.0)
        self.assertAlmostEqual(recall_at_k(["a", "x", "b"], {"a", "b", "c"}, 1),
                               1.0 / 3.0)
        self.assertEqual(recall_at_k(["a"], set(), 5), 0.0)

    def test_snapshot_persists_through_disk_json(self):
        engine = SearchEngine([
            doc("a", "wireless headphones", popularity=50),
            doc("b", "wireless speaker", popularity=20),
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "snapshot.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(engine.snapshot(), handle)
            with open(path, encoding="utf-8") as handle:
                restored = SearchEngine.restore(json.load(handle))
        self.assertEqual(ids(restored.search("wireless")),
                         ids(engine.search("wireless")))

    def test_many_incremental_updates_stay_consistent(self):
        engine = SearchEngine()
        for i in range(200):
            engine.add_document(doc("bulk-%03d" % i, "wireless item %d" % i,
                                    popularity=i))
        for i in range(0, 200, 2):
            engine.remove_document("bulk-%03d" % i)
        remaining = ids(engine.search("", limit=500))
        self.assertEqual(len(remaining), 100)
        self.assertTrue(all(int(doc_id.split("-")[1]) % 2 == 1
                            for doc_id in remaining))

    def test_large_catalog_search_fast_and_relevant(self):
        from app.data_gen import generate_catalog
        engine = SearchEngine(generate_catalog(3000)["documents"])
        start = time.time()
        result = engine.search("wireless headphones", limit=10, now_day=120)
        elapsed = time.time() - start
        self.assertTrue(result)
        self.assertEqual(result[0]["category"], "audio")
        self.assertLess(elapsed, 5.0)

    def test_deterministic_repeated_search(self):
        engine = SearchEngine([doc("d%d" % i, "wireless item %d" % i,
                                   popularity=i) for i in range(10)])
        self.assertEqual(engine.search("wireless"), engine.search("wireless"))


class TestCatalogAndCli(unittest.TestCase):
    def test_seeded_catalog_is_deterministic_and_synthetic(self):
        from app.data_gen import generate_catalog
        first, second = generate_catalog(), generate_catalog()
        self.assertEqual(first, second)
        documents = first["documents"]
        self.assertEqual(len(documents), 60)
        self.assertEqual(len({d["id"] for d in documents}), 60)
        for entry in documents:
            self.assertEqual(set(entry), {"id", "title", "body", "category",
                                          "tags", "price_cents", "popularity",
                                          "updated_day"})

    def test_catalog_search_returns_relevant_audio(self):
        from app.data_gen import generate_catalog
        engine = SearchEngine(generate_catalog()["documents"])
        result = engine.search("wireless headphones", limit=5)
        self.assertTrue(result)
        self.assertEqual(result[0]["category"], "audio")

    def test_cli_prints_json_results(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        proc = subprocess.run([sys.executable, "-m", "app.cli", "trail shoes"],
                              cwd=root, capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["query"], "trail shoes")
        self.assertTrue(payload["results"])


if __name__ == "__main__":
    unittest.main()
