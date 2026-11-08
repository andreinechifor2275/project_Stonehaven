-- One row per HTML file, plus what it cost to process it
CREATE TABLE IF NOT EXISTS articles (
    id              SERIAL PRIMARY KEY,
    filename        TEXT NOT NULL UNIQUE,
    title           TEXT,
    source          TEXT,                       -- site name, e.g. "VetMarket News"
    published_date  DATE,
    body_text       TEXT,                       -- cleaned text sent to the LLM
    content_hash    TEXT,                       -- sha256 of body_text, lets us skip unchanged files
    status          TEXT NOT NULL DEFAULT 'ok'
                    CHECK (status IN ('ok', 'empty', 'failed')),
    error           TEXT,
    input_tokens    INTEGER,
    output_tokens   INTEGER,
    cost_usd        NUMERIC(10, 6),
    processed_at    TIMESTAMPTZ DEFAULT now()
);

-- One row per market event extracted from an article
CREATE TABLE IF NOT EXISTS events (
    id               SERIAL PRIMARY KEY,
    article_id       INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    event_type       TEXT NOT NULL,             -- acquisition, licensing, approval, launch, recall, ...
    status           TEXT,                      -- rumoured, announced, completed, terminated, ...
    company          TEXT,                      -- main actor (acquirer, licensor, approved company)
    counterparty     TEXT,                      -- other side (target, licensee), if any
    product          TEXT,
    amount_millions  NUMERIC(14, 3),            -- NULL = not disclosed (never 0)
    currency         TEXT,                      -- ISO code: USD, EUR, RON, ...
    event_date       DATE,
    relevance        TEXT,                      -- how relevant to Animal Health
    is_background    BOOLEAN NOT NULL DEFAULT false,  -- historical/passing mention, not the article's news
    is_correction    BOOLEAN NOT NULL DEFAULT false,
    summary          TEXT,
    evidence         TEXT,                      -- short quote from the article supporting the event
    evidence_found   BOOLEAN,                   -- did the quote really appear in body_text?
    needs_review     BOOLEAN NOT NULL DEFAULT false,
    review_reason    TEXT,
    group_key        TEXT                       -- same key = same real-world event across articles
);

-- Added for dedupe (step 6); ALTER ... IF NOT EXISTS also upgrades an existing database
ALTER TABLE events ADD COLUMN IF NOT EXISTS is_primary BOOLEAN NOT NULL DEFAULT false;  -- one row per group shown to the analyst
ALTER TABLE events ADD COLUMN IF NOT EXISTS source_count INTEGER;                       -- how many articles report this event

CREATE INDEX IF NOT EXISTS events_article_id_idx ON events (article_id);
CREATE INDEX IF NOT EXISTS events_group_key_idx ON events (group_key);
