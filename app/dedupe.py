import html
import re
import unicodedata
from collections import defaultdict
from datetime import date

from app.db import connect

LEGAL_SUFFIXES = {"inc", "ltd", "llc", "as", "nv", "kk", "gmbh", "sa"}
AMOUNT_TOLERANCE = 0.05            # amounts within 5% count as the same
CONFLICT_PREFIX = "amounts differ in group"  # lets a re-run replace its own old reason
# Only these events are about one product; for deals the product is optional detail
PRODUCT_EVENT_TYPES = {"regulatory", "product_launch", "recall", "licensing"}

SELECT_EVENTS = """
SELECT e.id, e.article_id, e.event_type, e.company, e.counterparty, e.product,
       e.amount_millions, e.currency, e.is_background, e.is_correction, e.review_reason,
       a.published_date
FROM events e JOIN articles a ON a.id = e.article_id
"""

UPDATE_EVENT = """
UPDATE events SET group_key = %(group_key)s, is_primary = %(is_primary)s,
                  source_count = %(source_count)s, needs_review = %(needs_review)s,
                  review_reason = %(review_reason)s
WHERE id = %(id)s
"""


def normalize_company(name: str | None, known: set[str] = frozenset()) -> str:
    if not name:
        return ""
    # Strip accents: "Société Vétérinaire" -> "Societe Veterinaire"
    text = unicodedata.normalize("NFKD", html.unescape(name))  # "&amp;" -> "&"
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    text = re.sub(r"\(.*?\)", " ", text)       # "(SVL)"
    text = re.sub(r"['’]s\b", "", text)    # "Calloway's" -> "Calloway"
    text = re.sub(r"[.'’/]", "", text)     # "N.V." -> "nv", "A/S" -> "as" (no space inserted)
    text = re.sub(r"[^a-z0-9]+", " ", text)     # any other punctuation -> space

    words = text.split()
    while words and words[-1] in LEGAL_SUFFIXES:  # only at the end: "AS" inside a name stays
        words.pop()
    text = " ".join("animal health" if w == "ah" else w for w in words)

    # "veridian" -> "veridian animal health", but only if exactly one longer name matches
    longer = [k for k in known if k.startswith(text + " ")]
    return longer[0] if len(longer) == 1 else text


def choose_primary(members: list[dict]) -> dict:
    # Correction first; otherwise the newest article that reports the event as news
    corrections = [m for m in members if m["is_correction"]]
    candidates = corrections or [m for m in members if not m["is_background"]] or members
    return max(candidates, key=lambda m: (m["published_date"] or date.min, m["id"]))


def amount_conflict(members: list[dict]) -> str | None:
    if any(m["is_correction"] for m in members):
        return None  # the correction already tells us which value is right
    values = sorted(
        {(float(m["amount_millions"]), m["currency"] or "?") for m in members if m["amount_millions"] is not None}
    )
    if len(values) < 2:
        return None
    amounts = [amount for amount, _ in values]
    currencies = {currency for _, currency in values}
    if len(currencies) == 1 and max(amounts) - min(amounts) <= AMOUNT_TOLERANCE * max(amounts):
        return None
    return f"{CONFLICT_PREFIX}: " + " vs ".join(f"{a:g}M {c}" for a, c in values)


def dedupe() -> dict:
    with connect() as conn:
        rows = conn.execute(SELECT_EVENTS).fetchall()

        # Known names = every normalized name seen, used for the short -> long rule
        known_companies = {normalize_company(n) for r in rows for n in (r["company"], r["counterparty"])} - {""}
        known_products = {normalize_company(r["product"]) for r in rows} - {""}  # same rules work for products

        groups = defaultdict(list)
        for r in rows:
            product = r["product"] if r["event_type"] in PRODUCT_EVENT_TYPES else None
            key = "|".join([
                r["event_type"],
                normalize_company(r["company"], known_companies),
                normalize_company(r["counterparty"], known_companies),
                normalize_company(product, known_products),
            ])
            groups[key].append(r)

        updates = []
        for key, members in groups.items():
            primary = choose_primary(members)
            conflict = amount_conflict(members)
            source_count = len({m["article_id"] for m in members})
            for m in members:
                # Keep reasons set by process.py, drop our own reason from a previous run
                reasons = [x for x in (m["review_reason"] or "").split("; ")
                           if x and not x.startswith(CONFLICT_PREFIX)]
                if m is primary and conflict:
                    reasons.append(conflict)
                updates.append({
                    "id": m["id"], "group_key": key, "is_primary": m is primary,
                    "source_count": source_count, "needs_review": bool(reasons),
                    "review_reason": "; ".join(reasons) or None,
                })

        if updates:
            with conn.cursor() as cur:
                cur.executemany(UPDATE_EVENT, updates)

    return {"events": len(rows), "groups": len(groups),
            "multi_source": sum(1 for m in groups.values() if len({x["article_id"] for x in m}) > 1)}


if __name__ == "__main__":
    stats = dedupe()
    print(f"{stats['events']} events -> {stats['groups']} groups ({stats['multi_source']} with several sources)")
    with connect() as conn:
        for row in conn.execute(
            "SELECT group_key, source_count, review_reason FROM events "
            "WHERE is_primary AND source_count > 1 ORDER BY group_key"
        ):
            print(f"  [{row['source_count']}] {row['group_key']}  {row['review_reason'] or ''}")
