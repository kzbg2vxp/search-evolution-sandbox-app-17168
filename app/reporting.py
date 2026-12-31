"""Human and machine readable summaries over service state.

Health checks, CLI output, and offline evaluation all render through
these helpers so numbers are computed one way everywhere. Reports are
plain dicts ready for JSON encoding, with a small text renderer for
terminal use.
"""

from app.catalog import catalog_stats
from app.diversity import category_tally, diversity_ratio
from app.filters import facet_counts
from app.metrics import latency_summary, summarize_scores


def health_report(settings, store_health, cache_health, document_count):
    ok = bool(store_health.get("ok")) and bool(cache_health.get("ok"))
    return {
        "status": "ok" if ok else "degraded",
        "documents": document_count,
        "database": store_health,
        "cache": cache_health,
        "settings": settings.public_summary(),
    }


def search_report(query, rows, filters_description="none"):
    return {
        "query": query,
        "filters": filters_description,
        "results": rows,
        "result_count": len(rows),
        "categories": category_tally(rows),
        "diversity_ratio": diversity_ratio(rows),
        "scores": summarize_scores([row["score"] for row in rows]),
    }


def catalog_report(documents):
    report = catalog_stats(documents)
    report["facets"] = facet_counts(documents)
    return report


def evaluation_report(per_query):
    """Aggregate metric dicts keyed by query into one summary."""
    keys = ("ndcg", "mrr", "recall")
    summary = {"queries": len(per_query)}
    for key in keys:
        values = [entry.get(key, 0.0) for entry in per_query.values()]
        summary[key] = summarize_scores(values)
    return summary


def benchmark_report(samples_ms, documents, queries):
    return {
        "documents": documents,
        "queries": queries,
        "latency": latency_summary(samples_ms),
    }


def render_rows(rows):
    lines = []
    for row in rows:
        lines.append("%s score=%.4f category=%s" % (
            row["id"], row["score"], row.get("category")))
    return "\n".join(lines)
