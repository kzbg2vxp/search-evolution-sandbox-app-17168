"""Faceted filter predicates applied before ranking.

Filters combine with AND and run before any scoring so a filtered out
document can never occupy a result slot. The predicates are pure
functions over normalized documents, which makes them reusable from the
library search path, the HTTP layer, and offline evaluation tooling.
"""

from app.textnorm import normalize_tags


def passes_category(doc, category):
    return category is None or doc.get("category") == category


def passes_price(doc, max_price_cents):
    if max_price_cents is None:
        return True
    return doc.get("price_cents", 0) <= max_price_cents


def passes_tags(doc, tags_any):
    if not tags_any:
        return True
    wanted = set(normalize_tags(tags_any))
    if not wanted:
        return True
    return bool(set(normalize_tags(doc.get("tags", []))) & wanted)


def passes_filters(doc, category=None, max_price_cents=None, tags_any=None):
    return (passes_category(doc, category)
            and passes_price(doc, max_price_cents)
            and passes_tags(doc, tags_any))


def filter_documents(documents, category=None, max_price_cents=None,
                     tags_any=None):
    return [doc for doc in documents
            if passes_filters(doc, category, max_price_cents, tags_any)]


def describe_filters(category=None, max_price_cents=None, tags_any=None):
    parts = []
    if category is not None:
        parts.append("category=%s" % category)
    if max_price_cents is not None:
        parts.append("max_price_cents=%d" % max_price_cents)
    if tags_any:
        parts.append("tags_any=%s" % ",".join(normalize_tags(tags_any)))
    return ";".join(parts) if parts else "none"


def price_bucket(price_cents):
    if price_cents < 2500:
        return "budget"
    if price_cents < 10000:
        return "mid"
    if price_cents < 25000:
        return "premium"
    return "flagship"


def facet_counts(documents):
    categories = {}
    buckets = {}
    tags = {}
    for doc in documents:
        categories[doc.get("category")] = categories.get(
            doc.get("category"), 0) + 1
        bucket = price_bucket(doc.get("price_cents", 0))
        buckets[bucket] = buckets.get(bucket, 0) + 1
        for tag in normalize_tags(doc.get("tags", [])):
            tags[tag] = tags.get(tag, 0) + 1
    return {
        "categories": dict(sorted(categories.items())),
        "price_buckets": dict(sorted(buckets.items())),
        "tags": dict(sorted(tags.items())),
    }
