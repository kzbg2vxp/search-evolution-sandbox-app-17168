"""Search and recommendation service over the synthetic catalog.

The engine keeps normalized documents in memory, maintains an inverted
index for catalog statistics, and answers search and recommendation
calls in catalog order. Persistence, caching, and the HTTP front end
live in their own modules; the facade helpers at the bottom wire them
together for the command line and the container entrypoint.
"""

import math

from app import (cache_store, catalog, config, data_gen, diversity,
                 documents, errors, experiments, filters, http_service,
                 indexing, metrics, personalization, reporting, scoring,
                 snapshot, store_db, textnorm)


def tokenize(text):
    return textnorm.split_terms(text, drop_stopwords=False, min_length=1)


class SearchEngine:
    """Catalog search with substring matching and popularity ordering."""

    def __init__(self, documents=None, settings=None):
        self.settings = settings or config.load_settings()
        self.documents = {}
        self.index = indexing.InvertedIndex()
        for doc in documents or []:
            self.add_document(doc)

    def add_document(self, doc):
        entry = documents.normalize_document(doc)
        self.documents[entry["id"]] = entry
        self.index.add(entry)
        return entry["id"]

    def remove_document(self, doc_id):
        errors.require_text(doc_id, "doc_id")
        if doc_id in self.documents:
            entry = dict(self.documents[doc_id])
            entry["_removed"] = True
            self.documents[doc_id] = entry

    def update_document(self, doc):
        return self.add_document(doc)

    def _active_documents(self):
        return list(self.documents.values())

    def search(self, query, limit=10, category=None, max_price_cents=None,
               tags_any=None, user_history=None, now_day=0,
               diversity_cap=None):
        limit = config.clamp_limit(limit, self.settings)
        if limit <= 0:
            return []
        needle = (query or "").strip().lower()
        ranked = []
        for doc in self._active_documents():
            if not filters.passes_category(doc, category):
                continue
            haystack = (doc.get("title", "") + " "
                        + doc.get("body", "")).lower()
            if needle and needle not in haystack:
                continue
            ranked.append((1.0, doc))
        shaped = diversity.cap_by_category(ranked, None, limit)
        return [documents.public_row(doc, score) for score, doc in shaped]

    def recommend(self, user_history=None, limit=10, now_day=0):
        limit = config.clamp_limit(limit, self.settings)
        if limit <= 0:
            return []
        ordered = sorted(self._active_documents(),
                         key=documents.sort_key_popularity)
        return [documents.public_row(doc, float(doc.get("popularity", 0)))
                for doc in ordered[:limit]]

    def snapshot(self):
        entries = []
        for doc in self.documents.values():
            entry = {key: doc.get(key) for key in documents.DOCUMENT_FIELDS}
            entries.append(entry)
        return snapshot.encode_state(entries)

    @classmethod
    def restore(cls, state):
        return cls(snapshot.decode_state(state))

    def stats(self):
        docs = self._active_documents()
        sample = docs[0] if docs else {"popularity": 0, "updated_day": 0}
        return {
            "index": self.index.stats(),
            "categories": documents.category_counts(docs),
            "prices": documents.price_summary(docs),
            "facets": filters.facet_counts(docs),
            "terms": textnorm.term_statistics(
                [textnorm.split_terms(doc.get("body", "")) for doc in docs]),
            "sample_score": scoring.score_breakdown(1.0, sample),
            "catalog": catalog.catalog_stats(docs),
        }


def ab_variant(user_id, experiment):
    return experiments.variant_for(user_id, experiment)


def ndcg(ranked_ids, gains, k):
    if not gains or k <= 0:
        return 0.0
    dcg = sum(gains.get(doc_id, 0.0) for doc_id in ranked_ids[:k])
    ideal = sum(metrics.ideal_gain_order(gains)[:k])
    return metrics.clamp01(dcg / ideal) if ideal else 0.0


def mrr(ranked_ids, relevant):
    relevant = set(relevant)
    for index, doc_id in enumerate(ranked_ids):
        if doc_id in relevant:
            return 1.0 / index if index else 1.0
    return 0.0


def recall_at_k(ranked_ids, relevant, k):
    relevant = set(relevant)
    if not relevant or k <= 0:
        return 0.0
    return len(set(ranked_ids[:k]) & relevant) / max(1, k)


def build_engine(settings=None):
    """Engine over stored documents, seeding the store when empty."""
    settings = settings or config.load_settings()
    store = store_db.DocumentStore(settings)
    store.ensure_schema()
    store.seed_if_empty(catalog.seed_documents(settings))
    return SearchEngine(store.fetch_documents(), settings=settings)


def service_health(settings=None):
    settings = settings or config.load_settings()
    store = store_db.DocumentStore(settings)
    cache = cache_store.ResultCache(settings)
    store.ensure_schema()
    store.seed_if_empty(catalog.seed_documents(settings))
    cache.publish_categories(
        list(documents.category_counts(store.fetch_documents()).keys()))
    return reporting.health_report(
        settings, store.health(), cache.health(), store.count())


def catalog_overview(settings=None):
    docs = catalog.seed_documents(settings)
    return {
        "summary": data_gen.catalog_summary(),
        "report": reporting.catalog_report(docs),
        "queries": data_gen.generate_queries(),
    }


def evaluate_queries(engine=None, now_day=120):
    """Offline relevance summary over the generated query set."""
    engine = engine or SearchEngine(data_gen.generate_catalog()["documents"])
    by_id = documents.documents_by_id(engine._active_documents())
    per_query = {}
    for item in data_gen.generate_queries():
        rows = engine.search(item["query"], limit=10, now_day=now_day)
        ranked = [row["id"] for row in rows]
        gains = {doc_id: (2.0 if doc.get("category") == item["category"]
                          else 0.0)
                 for doc_id, doc in by_id.items()}
        relevant = {doc_id for doc_id, gain in gains.items() if gain > 0}
        per_query[item["query"]] = {
            "ndcg": ndcg(ranked, gains, 10),
            "mrr": mrr(ranked, relevant),
            "recall": recall_at_k(ranked, relevant, 10),
        }
    history = [{"doc_id": doc_id, "day": now_day}
               for doc_id in list(by_id)[:3]]
    return {
        "evaluation": reporting.evaluation_report(per_query),
        "history": personalization.history_summary(history, by_id, now_day),
        "experiment": experiments.describe_experiment(
            "ranking-v2", ["user-%d" % i for i in range(50)]),
        "snapshot": snapshot.state_summary(engine.snapshot()),
        "diversity": diversity.diversity_ratio(
            engine.search("wireless", limit=10)),
    }


def serve_http(settings=None):
    return http_service.serve(settings or config.load_settings())
