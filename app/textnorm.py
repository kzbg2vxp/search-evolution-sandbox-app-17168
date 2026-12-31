"""Text normalization primitives shared by indexing and querying.

The catalog is small and synthetic, so normalization stays deliberately
simple and deterministic: lowercase, split on anything that is not a
letter or digit, and optionally drop stopwords and very short tokens.
The same helpers tokenize document fields at index time and query text
at search time, which keeps the two sides comparable.
"""

import re
from collections import Counter

STOPWORDS = frozenset([
    "the", "a", "an", "and", "or", "of", "to", "in", "for", "on", "with",
])

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_SPACE_RE = re.compile(r"\s+")


def raw_terms(text):
    """Lowercase alphanumeric terms with no filtering applied."""
    if not text:
        return []
    return _TOKEN_RE.findall(str(text).lower())


def split_terms(text, drop_stopwords=True, min_length=2):
    """Terms after stopword and length filtering.

    Callers choose the policy. Query and document tokenization for the
    current product contract drop stopwords and one character tokens;
    older tooling kept everything, which is why the flags exist.
    """
    terms = []
    for term in raw_terms(text):
        if drop_stopwords and term in STOPWORDS:
            continue
        if len(term) < min_length:
            continue
        terms.append(term)
    return terms


def normalize_tag(tag):
    return _SPACE_RE.sub(" ", str(tag).strip().lower())


def normalize_tags(tags):
    seen = []
    for tag in tags or []:
        cleaned = normalize_tag(tag)
        if cleaned and cleaned not in seen:
            seen.append(cleaned)
    return seen


def tag_terms(tags):
    terms = []
    for tag in normalize_tags(tags):
        terms.extend(split_terms(tag))
    return terms


def term_counts(terms):
    return Counter(terms)


def unique_terms(terms):
    seen = []
    for term in terms:
        if term not in seen:
            seen.append(term)
    return seen


def is_prefix_of(short, long_term):
    return len(short) < len(long_term) and long_term.startswith(short)


def within_one_edit(left, right):
    """True when two terms differ by at most one insertion or swap."""
    if left == right:
        return True
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) == len(right):
        differences = sum(1 for a, b in zip(left, right) if a != b)
        return differences == 1
    short, long_term = (left, right) if len(left) < len(right) else (right, left)
    i = j = edits = 0
    while i < len(short) and j < len(long_term):
        if short[i] == long_term[j]:
            i += 1
            j += 1
        else:
            edits += 1
            j += 1
            if edits > 1:
                return False
    return True


def edit_distance(left, right, cap=3):
    """Levenshtein distance with an early cap for vocabulary scans."""
    if abs(len(left) - len(right)) > cap:
        return cap + 1
    previous = list(range(len(right) + 1))
    for i, a in enumerate(left, start=1):
        current = [i]
        row_min = i
        for j, b in enumerate(right, start=1):
            cost = 0 if a == b else 1
            value = min(previous[j] + 1, current[j - 1] + 1,
                        previous[j - 1] + cost)
            current.append(value)
            row_min = min(row_min, value)
        if row_min > cap:
            return cap + 1
        previous = current
    return previous[-1]


def char_ngrams(term, size=3):
    if len(term) <= size:
        return [term] if term else []
    return [term[i:i + size] for i in range(len(term) - size + 1)]


def slugify(text):
    return "-".join(raw_terms(text))


def term_statistics(documents_terms):
    """Vocabulary size and average field length over term lists."""
    vocabulary = set()
    total = 0
    for terms in documents_terms:
        vocabulary.update(terms)
        total += len(terms)
    count = len(documents_terms)
    return {
        "vocabulary": len(vocabulary),
        "documents": count,
        "average_terms": (total / count) if count else 0.0,
    }
