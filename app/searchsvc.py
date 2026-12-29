"""Baseline search service.

This is the shipped starting point: naive substring matching over titles and
bodies in catalog order. It predates the four requirement rounds described in
instruction.md and is expected to fail the grading suite.
"""

import hashlib
import math
import re

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text):
    return _TOKEN_RE.findall((text or "").lower())


class SearchEngine:
    def __init__(self, documents=None):
        self.documents = {}
        for doc in documents or []:
            self.add_document(doc)

    def add_document(self, doc):
        self.documents[doc["id"]] = dict(doc)

    def remove_document(self, doc_id):
        # Tombstone bookkeeping only; search does not consult it yet.
        if doc_id in self.documents:
            self.documents[doc_id] = dict(self.documents[doc_id], _removed=True)

    def update_document(self, doc):
        self.documents[doc["id"]] = dict(doc)

    def _passes(self, doc, category, max_price_cents, tags_any):
        if category is not None and doc.get("category") != category:
            return False
        return True

    def search(self, query, limit=10, category=None, max_price_cents=None,
               tags_any=None, user_history=None, now_day=0, diversity_cap=None):
        if limit is None or limit <= 0:
            return []
        needle = (query or "").strip().lower()
        results = []
        for doc in self.documents.values():
            if not self._passes(doc, category, max_price_cents, tags_any):
                continue
            haystack = (doc.get("title", "") + " " + doc.get("body", "")).lower()
            if needle and needle not in haystack:
                continue
            results.append({"id": doc["id"], "score": 1.0,
                            "category": doc.get("category")})
        return results[:limit]

    def recommend(self, user_history=None, limit=10, now_day=0):
        if limit is None or limit <= 0:
            return []
        ordered = sorted(self.documents.values(),
                         key=lambda d: (-d.get("popularity", 0), d["id"]))
        return [{"id": d["id"], "score": float(d.get("popularity", 0)),
                 "category": d.get("category")} for d in ordered[:limit]]

    def snapshot(self):
        return {"version": 1,
                "documents": [dict(d) for d in self.documents.values()]}

    @classmethod
    def restore(cls, state):
        return cls(state.get("documents", []))


def ab_variant(user_id, experiment):
    digest = hashlib.sha256(("%s:%s" % (experiment, user_id)).encode()).hexdigest()
    return "treatment" if int(digest[:8], 16) % 2 == 0 else "control"


def ndcg(ranked_ids, gains, k):
    if not gains or k <= 0:
        return 0.0
    dcg = sum(gains.get(doc_id, 0.0) for doc_id in ranked_ids[:k])
    ideal = sum(sorted(gains.values(), reverse=True)[:k])
    return dcg / ideal if ideal else 0.0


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
