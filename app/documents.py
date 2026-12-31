"""Document shape validation and field extraction.

Every document that enters the catalog, whether from the seeded fixture,
an HTTP write, or a direct library call, passes through normalize_document
so the index, the store, and the cache all see the same eight fields with
the same types. Extra caller keys are dropped rather than carried along,
which keeps snapshots and database rows stable.
"""

from app.errors import ValidationError, require_int, require_list, require_text
from app.textnorm import normalize_tags, split_terms, tag_terms

DOCUMENT_FIELDS = (
    "id", "title", "body", "category", "tags", "price_cents",
    "popularity", "updated_day",
)


def normalize_document(doc):
    if not isinstance(doc, dict):
        raise ValidationError("document must be an object")
    missing = [field for field in ("id", "title") if field not in doc]
    if missing:
        raise ValidationError("document missing fields: %s" % ", ".join(missing))
    tags = require_list(doc.get("tags", []), "tags")
    return {
        "id": require_text(doc["id"], "id"),
        "title": require_text(doc["title"], "title", allow_empty=True),
        "body": str(doc.get("body", "")),
        "category": require_text(doc.get("category", "general"), "category"),
        "tags": normalize_tags(tags),
        "price_cents": require_int(doc.get("price_cents", 0), "price_cents",
                                   minimum=0),
        "popularity": require_int(doc.get("popularity", 0), "popularity",
                                  minimum=0),
        "updated_day": require_int(doc.get("updated_day", 0), "updated_day"),
    }


def normalize_documents(documents):
    normalized = []
    seen = set()
    for doc in documents or []:
        entry = normalize_document(doc)
        if entry["id"] in seen:
            continue
        seen.add(entry["id"])
        normalized.append(entry)
    return normalized


def field_texts(doc):
    return {
        "title": doc.get("title", ""),
        "tags": " ".join(doc.get("tags", [])),
        "body": doc.get("body", ""),
    }


def field_terms(doc):
    """Tokenized title, tag, and body fields for one document."""
    return {
        "title": split_terms(doc.get("title", "")),
        "tags": tag_terms(doc.get("tags", [])),
        "body": split_terms(doc.get("body", "")),
    }


def document_length(doc):
    terms = field_terms(doc)
    return sum(len(values) for values in terms.values())


def public_row(doc, score):
    return {"id": doc["id"], "score": float(score),
            "category": doc.get("category")}


def sort_key_popularity(doc):
    return (-doc.get("popularity", 0), doc["id"])


def sort_key_freshness(doc):
    return (-doc.get("updated_day", 0), -doc.get("popularity", 0), doc["id"])


def category_counts(documents):
    counts = {}
    for doc in documents:
        category = doc.get("category", "general")
        counts[category] = counts.get(category, 0) + 1
    return dict(sorted(counts.items()))


def price_summary(documents):
    prices = sorted(doc.get("price_cents", 0) for doc in documents)
    if not prices:
        return {"count": 0, "min_cents": 0, "max_cents": 0, "median_cents": 0}
    middle = prices[len(prices) // 2]
    return {"count": len(prices), "min_cents": prices[0],
            "max_cents": prices[-1], "median_cents": middle}


def documents_by_id(documents):
    return {doc["id"]: doc for doc in documents}


def clone_document(doc):
    entry = dict(doc)
    entry["tags"] = list(doc.get("tags", []))
    return entry
