"""Aggregation helpers for offline ranking evaluation.

The public metric functions live with the service API. This module
holds the bookkeeping around them: averaging per query scores,
percentiles for latency samples, and rank position summaries that the
evaluation report prints. Everything here is deterministic and free of
file or network access.
"""

import math


def clamp01(value):
    return max(0.0, min(1.0, float(value)))


def mean(values):
    values = list(values)
    if not values:
        return 0.0
    return sum(values) / len(values)


def percentile(values, fraction):
    ordered = sorted(values)
    if not ordered:
        return 0.0
    if fraction <= 0:
        return float(ordered[0])
    if fraction >= 1:
        return float(ordered[-1])
    index = int(math.ceil(fraction * len(ordered))) - 1
    return float(ordered[max(0, index)])


def rank_positions(ranked_ids, relevant):
    relevant = set(relevant)
    return [index + 1 for index, doc_id in enumerate(ranked_ids)
            if doc_id in relevant]


def first_relevant_rank(ranked_ids, relevant):
    positions = rank_positions(ranked_ids, relevant)
    return positions[0] if positions else None


def gain_table(ranked_ids, gains):
    return [(doc_id, float(gains.get(doc_id, 0.0))) for doc_id in ranked_ids]


def ideal_gain_order(gains):
    return sorted(gains.values(), reverse=True)


def summarize_scores(scores):
    scores = list(scores)
    if not scores:
        return {"count": 0, "mean": 0.0, "min": 0.0, "max": 0.0}
    return {
        "count": len(scores),
        "mean": mean(scores),
        "min": min(scores),
        "max": max(scores),
        "p50": percentile(scores, 0.50),
        "p95": percentile(scores, 0.95),
    }


def latency_summary(samples_ms):
    return {
        "count": len(samples_ms),
        "mean_ms": mean(samples_ms),
        "p50_ms": percentile(samples_ms, 0.50),
        "p95_ms": percentile(samples_ms, 0.95),
        "max_ms": max(samples_ms) if samples_ms else 0.0,
    }
