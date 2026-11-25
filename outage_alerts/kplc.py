"""Kenya Power's published planned-interruption notices: the listing page and its PDFs.

KPLC posts a weekly "Power Maintenance Notice - dd.mm.yyyy" and the odd "Special Power Supply
Interruption Notice" on its customer-support page, each a text PDF (exported from Word), so the
text is read directly: no browser, no login, no OCR.
"""

from __future__ import annotations

import html
import io
import re
import time
from dataclasses import dataclass
from datetime import date

import requests
from pdfminer.high_level import extract_text

LISTING = "https://www.kplc.co.ke/customer-support"
USER_AGENT = (
    "Mozilla/5.0 (compatible; Power_Outage_Alerts/2.0; +https://github.com/Moses-Muchiri/Power_Outage_Alerts)"
)
_LINK = re.compile(
    r'<a\s+href="(?P<url>https?://(?:www\.)?kplc\.co\.ke/storage/[A-Za-z0-9_-]+\.pdf)"[^>]*>'
    r"(?P<title>[^<]*)",
    re.S,
)
_TITLE_DATE = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b")


@dataclass(frozen=True)
class Notice:
    """One notice as the listing names it."""

    title: str
    url: str
    published: date | None


def list_notices(page: str) -> list[Notice]:
    """The interruption notices linked from the listing page, newest first."""
    found: dict[str, Notice] = {}
    for match in _LINK.finditer(page):
        title = " ".join(html.unescape(match["title"]).split())
        low = title.lower()
        if "notice" not in low or not ("interruption" in low or "maintenance" in low):
            continue
        url = match["url"]
        if url in found:
            continue
        published = None
        stamp = _TITLE_DATE.search(title)
        if stamp:
            try:
                published = date(int(stamp[3]), int(stamp[2]), int(stamp[1]))
            except ValueError:
                published = None
        found[url] = Notice(title, url, published)
    return sorted(found.values(), key=lambda n: n.published or date.min, reverse=True)


def recent(notices: list[Notice], today: date, days: int = 21) -> list[Notice]:
    """Notices published in the last `days` days (an undated notice is kept: better read than missed)."""
    return [n for n in notices if n.published is None or 0 <= (today - n.published).days <= days]


def fetch(url: str, session: requests.Session, tries: int = 3, timeout: float = 60) -> bytes:
    """The body at `url`, retried with a pause; raises the last error."""
    last: Exception | None = None
    for attempt in range(tries):
        try:
            response = session.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()
            return response.content
        except requests.RequestException as error:
            last = error
            if attempt + 1 < tries:
                time.sleep(5 * (attempt + 1))
    assert last is not None
    raise last


def pdf_text(data: bytes) -> str:
    """The PDF's text in reading order (pdfminer keeps KPLC's two columns apart)."""
    return extract_text(io.BytesIO(data))
