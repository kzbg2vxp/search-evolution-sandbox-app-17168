"""Result list shaping helpers for category diversity.

The diversity cap is strict: when the cap binds, returning fewer rows
than the requested limit is correct. These helpers operate on already
ranked rows paired with their documents so the ranking code stays free
of presentation concerns.
"""


def category_tally(rows):
    tally = {}
    for row in rows:
        category = row.get("category")
        tally[category] = tally.get(category, 0) + 1
    return tally


def cap_by_category(ranked, cap, limit):
    """Keep at most cap rows per category, preserving ranked order.

    ranked is a list of (score, document) pairs already sorted best
    first. A cap of None disables shaping. A cap below one yields no
    rows, matching the strict reading of the contract.
    """
    if limit <= 0:
        return []
    if cap is None:
        return list(ranked[:limit])
    if cap <= 0:
        return []
    kept = []
    tally = {}
    for score, doc in ranked:
        category = doc.get("category")
        if tally.get(category, 0) >= cap:
            continue
        tally[category] = tally.get(category, 0) + 1
        kept.append((score, doc))
        if len(kept) >= limit:
            break
    return kept


def diversity_ratio(rows):
    if not rows:
        return 0.0
    return len(category_tally(rows)) / len(rows)


def round_robin_categories(ranked, limit):
    """Interleave categories for browse surfaces that want variety."""
    buckets = {}
    order = []
    for pair in ranked:
        category = pair[1].get("category")
        if category not in buckets:
            buckets[category] = []
            order.append(category)
        buckets[category].append(pair)
    result = []
    while len(result) < limit:
        progressed = False
        for category in order:
            if buckets[category] and len(result) < limit:
                result.append(buckets[category].pop(0))
                progressed = True
        if not progressed:
            break
    return result
