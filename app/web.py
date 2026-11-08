import csv
import io
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import Response
from fastapi.templating import Jinja2Templates

from app.db import connect, init_schema

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")

# {where} is filled only with fixed SQL fragments from this file; user input always goes in params
EVENTS_SQL = """
SELECT COALESCE(e.event_date, a.published_date) AS date,
       e.event_date IS NULL AS date_from_article,
       e.event_type, e.status, e.company, e.counterparty, e.product,
       e.amount_millions, e.currency, e.source_count, e.needs_review, e.review_reason,
       e.relevance, e.is_background, e.summary, e.evidence,
       a.filename, a.title AS article_title, a.source
FROM events e JOIN articles a ON a.id = e.article_id
WHERE {where}
ORDER BY date DESC NULLS LAST, e.id DESC
"""

STATS_SQL = """
SELECT (SELECT count(*) FROM articles) AS articles,
       (SELECT count(*) FROM articles WHERE status <> 'ok') AS articles_not_ok,
       (SELECT count(*) FROM events WHERE is_primary) AS events,
       (SELECT count(*) FROM events WHERE is_primary AND needs_review) AS to_review,
       (SELECT COALESCE(sum(cost_usd), 0) FROM articles) AS cost
"""

CSV_COLUMNS = [
    "date", "event_type", "status", "company", "counterparty", "product", "amount_millions",
    "currency", "source_count", "needs_review", "review_reason", "relevance", "is_background",
    "summary", "evidence", "filename", "article_title", "source",
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs once at startup: make sure the tables exist
    init_schema()
    yield


app = FastAPI(lifespan=lifespan)


def load_events(event_type: str, company: str, review: bool, show_all: bool) -> list[dict]:
    # Only one row per real-world event: the primary row of each dedupe group
    where = ["e.is_primary"]
    params = {}
    if event_type:
        where.append("e.event_type = %(event_type)s")
        params["event_type"] = event_type
    if company:
        where.append("(e.company ILIKE %(company)s OR e.counterparty ILIKE %(company)s)")
        params["company"] = f"%{company}%"
    if review:
        where.append("e.needs_review")
    if not show_all:  # hidden by default: history mentions and non-animal-health news
        where.append("NOT e.is_background AND e.relevance <> 'out_of_scope'")
    with connect() as conn:
        return conn.execute(EVENTS_SQL.format(where=" AND ".join(where)), params).fetchall()


@app.get("/")
def index(request: Request, event_type: str = "", company: str = "",
          review: bool = False, show_all: bool = False):
    events = load_events(event_type, company.strip(), review, show_all)
    with connect() as conn:
        stats = conn.execute(STATS_SQL).fetchone()
        types = [r["event_type"] for r in conn.execute(
            "SELECT DISTINCT event_type FROM events WHERE is_primary ORDER BY 1")]
    return templates.TemplateResponse(request, "index.html", {
        "events": events, "stats": stats, "types": types,
        "filters": {"event_type": event_type, "company": company, "review": review, "show_all": show_all},
    })


@app.get("/events.csv")
def events_csv(event_type: str = "", company: str = "",
               review: bool = False, show_all: bool = False):
    events = load_events(event_type, company.strip(), review, show_all)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(events)
    # BOM so Excel opens accents ("Société") correctly
    return Response("﻿" + buffer.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="events.csv"'})
