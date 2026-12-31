CREATE TABLE IF NOT EXISTS search_documents (
    id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    popularity INTEGER NOT NULL,
    updated_day INTEGER NOT NULL,
    payload JSONB NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS search_events (
    id BIGSERIAL PRIMARY KEY,
    event_kind TEXT NOT NULL,
    document_id TEXT,
    detail JSONB NOT NULL DEFAULT '{}'::jsonb,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS catalog_meta (
    key TEXT PRIMARY KEY,
    value JSONB NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_search_documents_category
    ON search_documents (category);
CREATE INDEX IF NOT EXISTS idx_search_events_kind
    ON search_events (event_kind);
INSERT INTO catalog_meta (key, value)
VALUES ('schema_version', '{"version": 3}'::jsonb)
ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value;
