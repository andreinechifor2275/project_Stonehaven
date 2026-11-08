import argparse
from pathlib import Path

import anthropic

from app.db import connect, init_schema
from app.dedupe import dedupe
from app.export import RESULTS_DIR, export
from app.extract import extract
from app.parsing import parse_article

ARTICLES_DIR = Path(__file__).resolve().parent.parent / "data" / "articles"

UPSERT_ARTICLE = """
INSERT INTO articles (filename, title, source, published_date, body_text, content_hash,
                      status, error, input_tokens, output_tokens, cost_usd, processed_at)
VALUES (%(filename)s, %(title)s, %(source)s, %(published_date)s, %(body_text)s, %(content_hash)s,
        %(status)s, %(error)s, %(input_tokens)s, %(output_tokens)s, %(cost_usd)s, now())
ON CONFLICT (filename) DO UPDATE SET
    title = EXCLUDED.title, source = EXCLUDED.source, published_date = EXCLUDED.published_date,
    body_text = EXCLUDED.body_text, content_hash = EXCLUDED.content_hash,
    status = EXCLUDED.status, error = EXCLUDED.error,
    input_tokens = EXCLUDED.input_tokens, output_tokens = EXCLUDED.output_tokens,
    cost_usd = EXCLUDED.cost_usd, processed_at = now()
RETURNING id
"""

INSERT_EVENT = """
INSERT INTO events (article_id, event_type, status, company, counterparty, product,
                    amount_millions, currency, event_date, relevance, is_background,
                    is_correction, summary, evidence, evidence_found, needs_review, review_reason)
VALUES (%(article_id)s, %(event_type)s, %(status)s, %(company)s, %(counterparty)s, %(product)s,
        %(amount_millions)s, %(currency)s, %(event_date)s, %(relevance)s, %(is_background)s,
        %(is_correction)s, %(summary)s, %(evidence)s, %(evidence_found)s, %(needs_review)s,
        %(review_reason)s)
"""


def review_reason(event: dict) -> str | None:
    # Reasons for the analyst to double-check an event; None = looks fine
    reasons = []
    if not event["evidence_found"]:
        reasons.append("evidence quote not found in article")
    if event["status"] == "rumored":
        reasons.append("rumor, not confirmed")
    if event["amount_millions"] is not None and event["currency"] is None:
        reasons.append("amount without currency")
    return "; ".join(reasons) or None


def save_article(conn, record: dict) -> int:
    return conn.execute(UPSERT_ARTICLE, record).fetchone()["id"]


def replace_events(conn, article_id: int, events: list[dict]) -> None:
    # Old events of this article are replaced, never mixed with new ones
    conn.execute("DELETE FROM events WHERE article_id = %s", (article_id,))
    rows = []
    for event in events:
        reason = review_reason(event)
        rows.append({**event, "article_id": article_id,
                     "needs_review": reason is not None, "review_reason": reason})
    if rows:
        with conn.cursor() as cur:
            cur.executemany(INSERT_EVENT, rows)


def is_cached(conn, parsed: dict) -> bool:
    # Skip only articles that already succeeded with exactly the same text
    row = conn.execute(
        "SELECT status, content_hash FROM articles WHERE filename = %s", (parsed["filename"],)
    ).fetchone()
    return row is not None and row["status"] == "ok" and row["content_hash"] == parsed["content_hash"]


def process_file(path: Path, client, force: bool, stats: dict) -> None:
    usage = {"error": None, "input_tokens": None, "output_tokens": None, "cost_usd": None}

    try:
        parsed = parse_article(path.name, path.read_bytes())
    except Exception as exc:
        record = {"filename": path.name, "title": None, "source": None, "published_date": None,
                  "body_text": None, "content_hash": None, **usage,
                  "status": "failed", "error": f"parse error: {exc}"}
        with connect() as conn:
            save_article(conn, record)
        stats["failed"] += 1
        print(f"{path.name}: FAILED to parse ({exc})")
        return

    # One transaction per article: a failure here does not undo the other articles
    with connect() as conn:
        if not force and is_cached(conn, parsed):
            stats["cached"] += 1
            print(f"{path.name}: cached, skipped")
            return

        if parsed["status"] == "empty":
            article_id = save_article(conn, {**parsed, **usage})
            replace_events(conn, article_id, [])
            stats["empty"] += 1
            print(f"{path.name}: empty, no API call")
            return

        try:
            result = extract(parsed["body_text"], parsed["title"], parsed["published_date"], client=client)
        except Exception as exc:
            # Keep the previous events; status 'failed' makes the next run retry this file
            save_article(conn, {**parsed, **usage, "status": "failed", "error": str(exc)[:1000]})
            stats["failed"] += 1
            print(f"{path.name}: FAILED extraction ({exc})")
            return

        article_id = save_article(conn, {
            **parsed,
            "error": None,
            "input_tokens": result["input_tokens"],
            "output_tokens": result["output_tokens"],
            "cost_usd": result["cost_usd"],
        })
        replace_events(conn, article_id, result["events"])

    stats["processed"] += 1
    stats["events"] += len(result["events"])
    stats["cost"] += result["cost_usd"]
    print(f"{path.name}: {len(result['events'])} events, ${result['cost_usd']:.6f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse articles and extract events into PostgreSQL.")
    parser.add_argument("--force", action="store_true", help="ignore the cache and call the API again")
    args = parser.parse_args()

    init_schema()
    client = anthropic.Anthropic()  # one client for the whole run; key from ANTHROPIC_API_KEY
    stats = {"processed": 0, "cached": 0, "empty": 0, "failed": 0, "events": 0, "cost": 0.0}

    files = sorted(ARTICLES_DIR.glob("*.html"))
    for path in files:  # sequential on purpose: simple, and 30 short articles are fast enough
        process_file(path, client, args.force, stats)

    print(
        f"\nFiles: {len(files)} | processed: {stats['processed']} | cached: {stats['cached']} | "
        f"empty: {stats['empty']} | failed: {stats['failed']}\n"
        f"Events extracted this run: {stats['events']} | cost this run: ${stats['cost']:.6f}"
    )

    # Group duplicates across all articles (also cached ones); pure SQL + Python, no API cost
    groups = dedupe()
    print(f"Dedupe: {groups['events']} events -> {groups['groups']} groups "
          f"({groups['multi_source']} reported by several articles)")

    # Snapshot of the results as files, readable without running the app
    summary = export()
    print(f"Exported {summary['events_unique']} events to {RESULTS_DIR}/")


if __name__ == "__main__":
    main()
