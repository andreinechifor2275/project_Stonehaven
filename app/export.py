import csv
import json
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from app.db import connect
from app.extract import MODEL

RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"

# Only primary rows: one row per real-world event after dedupe
EVENTS_SQL = """
SELECT COALESCE(e.event_date, a.published_date) AS date, e.event_date IS NULL AS date_from_article,
       e.event_type, e.status, e.company, e.counterparty, e.product,
       e.amount_millions, e.currency, e.source_count, e.relevance, e.is_background,
       e.is_correction, e.needs_review, e.review_reason, e.summary, e.evidence, e.evidence_found,
       e.group_key, a.filename, a.title AS article_title, a.source
FROM events e JOIN articles a ON a.id = e.article_id
WHERE e.is_primary
ORDER BY date DESC NULLS LAST, e.id DESC
"""

ARTICLES_SQL = """
SELECT a.filename, a.title, a.source, a.published_date, a.status, a.error,
       a.input_tokens, a.output_tokens, a.cost_usd, a.processed_at,
       count(e.id) AS events_extracted
FROM articles a LEFT JOIN events e ON e.article_id = a.id
GROUP BY a.id
ORDER BY a.filename
"""

SUMMARY_SQL = """
SELECT (SELECT count(*) FROM articles) AS articles,
       (SELECT count(*) FROM articles WHERE status = 'ok') AS articles_ok,
       (SELECT count(*) FROM articles WHERE status = 'empty') AS articles_empty,
       (SELECT count(*) FROM articles WHERE status = 'failed') AS articles_failed,
       (SELECT count(*) FROM events) AS events_extracted,
       (SELECT count(*) FROM events WHERE is_primary) AS events_unique,
       (SELECT count(*) FROM events WHERE is_primary AND source_count > 1) AS events_multi_source,
       (SELECT count(*) FROM events WHERE is_primary AND needs_review) AS events_to_review,
       (SELECT COALESCE(sum(input_tokens), 0) FROM articles) AS input_tokens,
       (SELECT COALESCE(sum(output_tokens), 0) FROM articles) AS output_tokens,
       (SELECT COALESCE(sum(cost_usd), 0) FROM articles) AS cost_usd
"""


def to_json_value(value):
    # json can't serialize Decimal/date by itself
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(f"not JSON serializable: {type(value)}")


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    # utf-8-sig adds a BOM so Excel shows accents correctly
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=to_json_value), encoding="utf-8")


def export(results_dir: Path = RESULTS_DIR) -> dict:
    results_dir.mkdir(exist_ok=True)
    with connect() as conn:
        events = conn.execute(EVENTS_SQL).fetchall()
        articles = conn.execute(ARTICLES_SQL).fetchall()
        summary = conn.execute(SUMMARY_SQL).fetchone()
        by_type = conn.execute(
            "SELECT event_type, count(*) AS n FROM events WHERE is_primary GROUP BY 1 ORDER BY 2 DESC"
        ).fetchall()

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": MODEL,
        **summary,
        "events_by_type": {r["event_type"]: r["n"] for r in by_type},
        "note": "cost_usd = sum of the last processing of each article (one full run)",
    }

    write_csv(results_dir / "events.csv", events)
    write_json(results_dir / "events.json", events)
    write_csv(results_dir / "articles.csv", articles)
    write_json(results_dir / "summary.json", summary)
    return summary


if __name__ == "__main__":
    s = export()
    print(f"Exported {s['events_unique']} events, {s['articles']} articles to {RESULTS_DIR}/ "
          f"(cost ${float(s['cost_usd']):.6f})")
