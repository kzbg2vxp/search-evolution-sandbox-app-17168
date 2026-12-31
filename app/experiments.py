"""Deterministic experiment bucketing.

Assignment hashes the experiment name together with the user id, so a
user keeps the same variant across calls and processes, traffic splits
roughly in half, and two experiments do not assign the same users to
treatment in lockstep. No randomness is involved at runtime.
"""

import hashlib


def bucket_fraction(user_id, experiment):
    digest = hashlib.sha256(
        ("%s:%s" % (experiment, user_id)).encode("utf-8")).hexdigest()
    return int(digest[:8], 16) / float(0xFFFFFFFF)


def variant_for(user_id, experiment, treatment_share=0.5):
    if bucket_fraction(user_id, experiment) < treatment_share:
        return "treatment"
    return "control"


def assignment_counts(user_ids, experiment):
    counts = {"treatment": 0, "control": 0}
    for user_id in user_ids:
        counts[variant_for(user_id, experiment)] += 1
    return counts


def overlap_rate(user_ids, first_experiment, second_experiment):
    if not user_ids:
        return 0.0
    same = sum(
        1 for user_id in user_ids
        if variant_for(user_id, first_experiment)
        == variant_for(user_id, second_experiment))
    return same / len(user_ids)


def describe_experiment(experiment, user_ids):
    counts = assignment_counts(user_ids, experiment)
    total = max(1, len(user_ids))
    return {
        "experiment": experiment,
        "users": len(user_ids),
        "treatment": counts["treatment"],
        "control": counts["control"],
        "treatment_share": counts["treatment"] / total,
    }
