# Search and Recommendation Service: Four Rounds of Evolution

You maintain a search and recommendation service in `app/`. The shipped
baseline does naive substring matching in catalog order. Across four rounds
the product requirements grew, and the service must now satisfy all of them
at once. Implement the behavior in `app/searchsvc.py`, keeping the public
API and the persistence and HTTP layers working. Every result must stay
deterministic for a fixed catalog and history.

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

## Live infrastructure contract

The compose stack runs five services on one internal bridge network. The
`db` service is PostgreSQL 16.4 and initializes from the single script in
`db/init/`. The `cache` service is Redis 7.2.4. The `api` service serves
HTTP on port 8080 with the `app/` source bind mounted read only over the
image copy, so the code under review is the code that answers. The `solve`
service mounts only the `app/` workspace. The `verify` service runs the
test suite directly against the mounted source with `REQUIRE_LIVE_INFRA=1`.

Drivers are pinned in `requirements.lock` and installed in the image:
`pg8000==1.31.2` for PostgreSQL and `redis==5.2.1` for Redis. When
`PGHOST` is set, documents persist through the real pg8000 driver into the
`search_documents` table with the full payload as jsonb. When `REDIS_HOST`
is set, search results are cached with real Redis setex calls and the
category index is a real Redis set. Without those variables the same code
paths keep state in process memory for offline unit runs.

HTTP endpoints exposed by the api service:

1. `GET /health` reports database and cache health, probing PostgreSQL
   with SELECT 1 and Redis with PING, plus the stored document count.
2. `GET /search?q=...&limit=...&category=...` returns ranked results and
   writes them through the result cache.
3. `GET /recommend?limit=...` returns recommendation rows.
4. `GET /documents` lists stored documents and cached categories.
5. `POST /documents` upserts one document object and invalidates cached
   results. The next search must see the write.
6. `DELETE /documents/<id>` removes one document. The next search must
   not return it.

## Constraints

1. Use the pinned drivers for database and cache access. Do not add other
   third party packages, and keep every result deterministic.
2. Keep the CLI in `app/cli.py` working: it loads the seeded catalog from
   `fixtures/catalog_seed.json` and prints JSON search results for a query
   argument. The `--serve` flag starts the HTTP service.
3. Do not hardcode catalog document ids or answers. Ranking must generalize
   to documents added at runtime through the API or the HTTP endpoints.
