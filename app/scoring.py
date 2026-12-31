"""Scoring primitives: inverse document frequency and saturation.

These are the arithmetic building blocks ranking combines. Rare terms
carry more weight than common ones, repeated occurrences saturate
instead of scaling linearly, and popularity plus freshness enter as
small multiplicative terms so relevance stays the dominant signal.
"""

import math


def idf_value(total_docs, document_frequency):
    if total_docs <= 0:
        return 0.0
    df = max(0, min(document_frequency, total_docs))
    return math.log(1.0 + (total_docs - df + 0.5) / (df + 0.5))


def saturated_tf(term_frequency, doc_length, average_length,
                 k1=1.2, b=0.55):
    """BM25 style term frequency with length normalization."""
    if term_frequency <= 0:
        return 0.0
    if average_length <= 0:
        average_length = max(1.0, float(doc_length))
    length_ratio = doc_length / average_length if average_length else 1.0
    denominator = term_frequency + k1 * (1.0 - b + b * length_ratio)
    return term_frequency * (k1 + 1.0) / denominator


def field_score(counts, field_weights, doc_length, average_length):
    total = 0.0
    for field, weight in field_weights.items():
        total += weight * saturated_tf(
            counts.get(field, 0), doc_length, average_length)
    return total


def popularity_term(popularity):
    return 1.0 + 0.02 * math.log1p(max(0, popularity))


def freshness_term(updated_day, now_day):
    age = max(0.0, float(now_day) - float(updated_day))
    return 1.0 + 0.08 * math.exp(-age / 45.0)


def combine(relevance, doc, now_day=0, affinity=0.0):
    score = relevance
    score *= popularity_term(doc.get("popularity", 0))
    score *= freshness_term(doc.get("updated_day", 0), now_day)
    if affinity:
        score *= 1.0 + 0.30 * min(affinity, 4.0)
    return score


def score_breakdown(relevance, doc, now_day=0, affinity=0.0):
    return {
        "relevance": relevance,
        "popularity_term": popularity_term(doc.get("popularity", 0)),
        "freshness_term": freshness_term(doc.get("updated_day", 0), now_day),
        "affinity": affinity,
        "final": combine(relevance, doc, now_day, affinity),
    }
