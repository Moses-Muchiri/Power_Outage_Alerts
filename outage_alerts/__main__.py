"""Read KPLC's recent notices and send tonight's report.

    python -m outage_alerts               # send (needs TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, OUTAGE_AREAS)
    python -m outage_alerts --dry-run     # print the message instead
    python -m outage_alerts --dry-run --today 2026-11-25 --areas "Kahawa West; Spring Valley|Springvalley"

The log says only how much was read, never the areas or what matched: the repository is public.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo

import requests

from . import kplc
from .areas import parse_areas
from .notice import parse
from .report import Reading, compose
from .telegram import send

NAIROBI = ZoneInfo("Africa/Nairobi")


def read(today: date, session: requests.Session) -> Reading:
    """The listing, then every notice from the last three weeks; failures are kept, not raised."""
    reading = Reading()
    try:
        page = kplc.fetch(kplc.LISTING, session).decode("utf-8", "replace")
    except requests.RequestException as error:
        reading.listing_error = type(error).__name__
        return reading
    listed = kplc.list_notices(page)
    if not listed:
        reading.listing_error = "the page lists no notices; its layout may have changed"
        return reading
    for notice in kplc.recent(listed, today):
        try:
            blocks = parse(kplc.pdf_text(kplc.fetch(notice.url, session)), notice.published)
        except Exception as error:  # noqa: BLE001 (a broken PDF must not cost the whole report)
            reading.failed.append((notice, type(error).__name__))
            continue
        if not blocks:
            reading.failed.append((notice, "no areas found in it"))
            continue
        reading.notices.append((notice, blocks))
    return reading


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--dry-run", action="store_true", help="print the message, send nothing")
    parser.add_argument("--today", type=date.fromisoformat, help="pretend it is this day (Nairobi)")
    parser.add_argument("--areas", help="areas to look for (default: $OUTAGE_AREAS)")
    args = parser.parse_args(argv)
    areas = parse_areas(args.areas if args.areas is not None else os.environ.get("OUTAGE_AREAS", ""))
    if not areas:
        print("No areas: set OUTAGE_AREAS (e.g. 'Kahawa West; Spring Valley|Springvalley').", file=sys.stderr)
        return 2
    today = args.today or datetime.now(NAIROBI).date()
    with requests.Session() as session:
        reading = read(today, session)
    blocks = sum(len(b) for _, b in reading.notices)
    print(f"read {len(reading.notices)} notice(s), {blocks} area blocks; {len(reading.failed)} unreadable")
    message = compose(reading, areas, today)
    if args.dry_run:
        print(message)
        return 0
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN", ""), os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat:
        print("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID (repository secrets).", file=sys.stderr)
        return 2
    send(token, chat, message)
    print("sent")
    return 1 if reading.listing_error else 0


if __name__ == "__main__":
    sys.exit(main())
