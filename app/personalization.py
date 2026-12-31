"""Decayed affinity from a user history of document clicks.

Each history event contributes weight that halves every half life of
days relative to the current day. Category affinity and tag affinity
are tracked separately so ranking can weight a shared category and a
shared tag differently. Unknown document ids in the history are
ignored rather than treated as errors, since histories outlive catalog
entries in production.
"""

from app.config import HISTORY_HALF_LIFE_DAYS
from app.textnorm import normalize_tags


def decay_weight(age_days, half_life_days=HISTORY_HALF_LIFE_DAYS):
    age = max(0.0, float(age_days))
    if half_life_days <= 0:
        return 0.0
    return 0.5 ** (age / float(half_life_days))


def seen_document_ids(user_history):
    seen = set()
    for event in user_history or []:
        if isinstance(event, dict) and event.get("doc_id") is not None:
            seen.add(event["doc_id"])
    return seen


def affinity_maps(user_history, documents_by_id, now_day=0,
                  half_life_days=HISTORY_HALF_LIFE_DAYS):
    """Return (category_affinity, tag_affinity) dicts for a history."""
    category_affinity = {}
    tag_affinity = {}
    for event in user_history or []:
        if not isinstance(event, dict):
            continue
        doc = documents_by_id.get(event.get("doc_id"))
        if doc is None:
            continue
        age = float(now_day) - float(event.get("day", now_day))
        weight = decay_weight(age, half_life_days)
        category = doc.get("category")
        category_affinity[category] = category_affinity.get(category, 0.0) + weight
        for tag in normalize_tags(doc.get("tags", [])):
            tag_affinity[tag] = tag_affinity.get(tag, 0.0) + weight
    return category_affinity, tag_affinity


def affinity_for(doc, category_affinity, tag_affinity,
                 category_weight=1.0, tag_weight=0.6):
    total = category_weight * category_affinity.get(doc.get("category"), 0.0)
    for tag in normalize_tags(doc.get("tags", [])):
        total += tag_weight * tag_affinity.get(tag, 0.0)
    return total


def history_summary(user_history, documents_by_id, now_day=0):
    category_affinity, tag_affinity = affinity_maps(
        user_history, documents_by_id, now_day)
    top_categories = sorted(category_affinity.items(),
                            key=lambda item: (-item[1], item[0]))[:5]
    top_tags = sorted(tag_affinity.items(),
                      key=lambda item: (-item[1], item[0]))[:5]
    return {
        "events": len(user_history or []),
        "known_events": sum(
            1 for event in user_history or []
            if isinstance(event, dict)
            and event.get("doc_id") in documents_by_id),
        "top_categories": top_categories,
        "top_tags": top_tags,
    }
