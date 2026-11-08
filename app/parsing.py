import hashlib
import json
import re
from datetime import date, datetime
from pathlib import Path

from bs4 import BeautifulSoup

MIN_TEXT_CHARS = 40

# Main article container on each site we know; first match wins
CONTENT_SELECTORS = [
    "article .body",      # AnimalHealthWire
    ".entry-content",     # VetMarket News
    ".article-body",      # The Livestock Ledger
    ".continut",          # AgroInfo Zilnic
]

# Page parts that are not the article
NOISE_SELECTORS = [
    "script", "style", "noscript", "nav", "header", "footer", "aside",
    ".sidebar", ".cookie-banner", ".newsletter", ".abonare", ".ad",
    ".boilerplate",       # "About <company>" paragraph
    ".fls", ".contact", ".tags", "#top-bar", ".meniu",
]

# (regex that finds the date, strptime format for it)
DATE_PATTERNS = [
    (r"\d{4}-\d{2}-\d{2}", "%Y-%m-%d"),                # 2026-09-22 (ISO)
    (r"\d{1,2}\.\d{1,2}\.\d{4}", "%d.%m.%Y"),          # 14.10.2026 (Romanian: day.month)
    (r"\d{1,2}/\d{1,2}/\d{4}", "%m/%d/%Y"),            # 10/05/2026 (US: month/day)
    (r"[A-Z][a-z]+ \d{1,2}, \d{4}", "%B %d, %Y"),      # September 22, 2026
    (r"\d{1,2} [A-Z][a-z]+ \d{4}", "%d %B %Y"),        # 29 September 2026
]

# Elements that usually hold the publication date
DATE_SELECTORS = "time, .meta, .byline, .dateline, .data"


def fix_mojibake(text: str) -> str:
    # UTF-8 bytes wrongly decoded as cp1252 show up as "Ã©" or "â‚¬"; reverse it
    if "Ã" not in text and "â€" not in text and "â‚" not in text:
        return text
    try:
        return text.encode("cp1252").decode("utf-8")
    except UnicodeError:
        return text  # mixed or unknown encoding: leave as is


def parse_date(text: str) -> date | None:
    for pattern, fmt in DATE_PATTERNS:
        match = re.search(pattern, text)
        if match:
            try:
                return datetime.strptime(match.group(), fmt).date()
            except ValueError:
                continue  # e.g. 13/25/2026 is not a valid US date
    return None


def clean_text(text: str) -> str:
    # Collapse spaces inside each line and drop empty lines
    lines = (" ".join(line.split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def remove_hidden(soup: BeautifulSoup) -> None:
    # Content a human reader never sees (also a classic prompt-injection hiding spot)
    for tag in soup.find_all(style=re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)):
        tag.decompose()
    for tag in soup.find_all(attrs={"hidden": True}):
        tag.decompose()


def remove_read_more(soup: BeautifulSoup) -> None:
    # Drop only the "Read more: <link>" promo, not its parent: in broken HTML
    # the parent <p> can also contain a real paragraph (article_30)
    for text_node in soup.find_all(string=re.compile(r"^\s*Read more:")):
        link = text_node.find_next_sibling("a")
        if link:
            link.decompose()
        text_node.extract()


def parse_next_data(script) -> tuple[str, date | None, str]:
    # Next.js pages ship the article as JSON; its "body" is itself an HTML string
    article = json.loads(script.string)["props"]["pageProps"]["article"]
    body_soup = BeautifulSoup(article.get("body", ""), "html.parser")
    published = parse_date(article.get("publishedAt", ""))
    return article.get("title", ""), published, body_soup.get_text("\n")


def parse_regular(soup: BeautifulSoup) -> tuple[str, date | None, str]:
    # Read title and date before removing <header>, which may contain them
    heading = soup.find(["h1", "h2"])
    title = heading.get_text(" ", strip=True) if heading else ""

    published = None
    for tag in soup.select(DATE_SELECTORS):
        published = parse_date(tag.get("datetime", "") or tag.get_text(" "))
        if published:
            break

    for tag in soup.select(", ".join(NOISE_SELECTORS)):
        tag.decompose()
    remove_read_more(soup)

    container = next((c for sel in CONTENT_SELECTORS if (c := soup.select_one(sel))), None)
    if container is None:
        container = soup.body or soup  # unknown layout: whatever is left after cleanup
    return title, published, container.get_text("\n")


def parse_article(filename: str, raw_bytes: bytes) -> dict:
    html = fix_mojibake(raw_bytes.decode("utf-8", errors="replace"))
    soup = BeautifulSoup(html, "html.parser")
    remove_hidden(soup)

    # Site name = last part of <title>, e.g. "... | AnimalHealthWire"
    page_title = soup.title.get_text(strip=True) if soup.title else ""
    source = re.split(r" \| | - ", page_title)[-1].strip() or None

    script = soup.find("script", id="__NEXT_DATA__")
    if script and script.string:
        title, published, text = parse_next_data(script)
    else:
        title, published, text = parse_regular(soup)

    body_text = clean_text(text)
    return {
        "filename": filename,
        "title": title or page_title,
        "source": source,
        "published_date": published,
        "body_text": body_text,
        "content_hash": hashlib.sha256(body_text.encode("utf-8")).hexdigest(),
        "status": "ok" if len(body_text) >= MIN_TEXT_CHARS else "empty",
    }


if __name__ == "__main__":
    folder = Path(__file__).resolve().parent.parent / "data" / "articles"
    for path in sorted(folder.glob("*.html")):
        try:
            a = parse_article(path.name, path.read_bytes())
        except Exception as exc:  # one bad file must not stop the loop
            print(f"{path.name} | FAILED: {exc}\n")
            continue
        preview = a["body_text"][:150].replace("\n", " ")
        print(f"{a['filename']} | {a['published_date']} | {a['status']} | {a['source']}")
        print(f"  {a['title']}")
        print(f"  {preview}\n")
