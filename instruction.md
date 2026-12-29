# Search and Recommendation Service: Four Rounds of Evolution

You maintain a small search and recommendation service in `app/`. The shipped
baseline only does naive title substring matching. Across four rounds the
product requirements grew, and the service must now satisfy all of them at
once. Implement the behavior in `app/searchsvc.py` using only the Python
standard library. Do not read anything outside `app/` at runtime, do not use
the network, and keep every result deterministic.

## Public API

Module `app.searchsvc` must expose:

1. `tokenize(text)` returning a list of tokens.
2. `SearchEngine(documents=None)` with methods `add_document(doc)`,
   `remove_document(doc_id)`, `update_document(doc)`,
   `search(query, limit=10, category=None, max_price_cents=None,
   tags_any=None, user_history=None, now_day=0, diversity_cap=None)`,
   `recommend(user_history=None, limit=10, now_day=0)`,
   `snapshot()` and the classmethod `restore(state)`.
3. `ab_variant(user_id, experiment)` returning `"treatment"` or `"control"`.
4. Metric helpers `ndcg(ranked_ids, gains, k)`, `mrr(ranked_ids, relevant)`
   and `recall_at_k(ranked_ids, relevant, k)`.

A document is a dict with keys `id`, `title`, `body`, `category`, `tags`
(list of strings), `price_cents` (int), `popularity` (int) and
`updated_day` (int). Search returns a list of dicts with keys `id`, `score`
(float) and `category`. Recommend returns the same shape.

## Round 1: core ranking

1. Tokenization lowercases, splits on non alphanumeric characters, drops the
   stopwords the, a, an, and, or, of, to, in, for, on, with, and drops tokens
   shorter than two characters.
2. Ranking is field weighted: a title match outweighs a tag match, which
   outweighs a body match. Rare terms outweigh common terms. Shorter
   documents are not penalized for being short; repeated occurrences of a
   term saturate instead of scaling linearly.
3. Ties break by higher popularity first, then by ascending document id.
4. An empty or stopword only query returns filtered documents ordered by
   popularity descending, then id ascending.
5. `limit` bounds the result count. A non positive limit returns an empty
   list.

## Round 2: filters and forgiving matching

1. `category` keeps only that category. `max_price_cents` keeps documents
   priced at or below the bound. `tags_any` keeps documents sharing at least
   one listed tag. Filters combine with AND and apply before ranking.
2. A query token of length at least three also matches indexed terms it is a
   prefix of, at reduced weight, so an exact match still outranks a prefix
   match in an otherwise identical document.
3. A query token of length at least five also matches indexed terms within
   edit distance one, at further reduced weight, so a one typo query still
   finds the intended document.
4. Documents matching no query token are excluded from non empty queries.

## Round 3: personalization, diversity, experiments

1. `user_history` is a list of events with keys `doc_id` and `day`. Clicks on
   documents of a category or tag raise matching results. Influence decays
   with a half life of fourteen days relative to `now_day`, so recent clicks
   move results and clicks from many half lives ago barely do.
2. `diversity_cap` limits how many results may share one category. The cap is
   strict: returning fewer than `limit` results is correct when the cap binds.
3. `ab_variant` is deterministic per user and experiment, splits traffic
   roughly in half, and differs across experiments for at least some users.
4. Freshness matters: between otherwise identical documents the more recently
   updated one ranks first. Popularity is a mild boost and the first tie
   breaker.

## Round 4: incremental index, snapshots, metrics

1. `add_document`, `update_document` and `remove_document` take effect
   immediately. Removed documents never appear again unless re-added.
   Updating a document replaces its indexed text and metadata.
2. `snapshot()` returns a JSON serializable dict. `SearchEngine.restore`
   rebuilds an engine whose search and recommend output matches the original.
3. `recommend` excludes documents already in the history, ranks by decayed
   category and tag affinity plus a mild popularity term, and falls back to
   popularity order for a cold start user with no history.
4. Metrics use standard definitions: nDCG with log2 rank discount and ideal
   ordering normalization, reciprocal rank of the first relevant document,
   and recall of the relevant set within the top k. Empty relevance yields
   0.0 for every metric.

## Constraints

1. Standard library only. No network, no file reads outside the workspace, no
   randomness without a fixed seed, no hardcoded document ids or answers.
2. The container build must work offline from the pinned base image. Do not
   add package installation steps.
3. Keep the CLI in `app/cli.py` working: it loads `app/catalog.json` and
   prints JSON search results for a query argument.
