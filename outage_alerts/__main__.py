"""Read KPLC's recent notices and send the report: today first in the morning, tomorrow first at night.

    python -m outage_alerts               # send (needs TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, OUTAGE_AREAS)
    python -m outage_alerts --lead 2026-11-28   # lead with that day (default: tomorrow)
    python -m outage_alerts --dry-run     # print the message instead
    python -m outage_alerts --dry-run --today 2026-11-25 --areas "Kahawa West; Spring Valley|Springvalley"
    python -m outage_alerts --dry-run --pictures out/   # also write the notice pictures there

The log says only how much was read, never the areas or what matched: the repository is public.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from . import kplc
from .areas import Area, parse_areas
from .notice import parse
from .report import Reading, caption, compose, pictures
from .snip import snip
from .telegram import send, send_photos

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
            data = kplc.fetch(notice.url, session)
            blocks = parse(kplc.pdf_text(data), notice.published)
        except Exception as error:  # noqa: BLE001 (a broken PDF must not cost the whole report)
            reading.failed.append((notice, type(error).__name__))
            continue
        if not blocks:
            reading.failed.append((notice, "no areas found in it"))
            continue
        reading.notices.append((notice, blocks))
        reading.pdfs[notice.url] = data
    return reading


def photos(
    reading: Reading, areas: list[Area], today: date, lead: date | None = None
) -> tuple[list[tuple[bytes, str]], int]:
    """The report's pictures (PNG, caption) and how many blocks could not be pictured."""
    out, missed = [], 0
    for hit, days in pictures(reading, areas, today, lead=lead):
        try:
            picture = snip(reading.pdfs[hit.notice.url], hit.block, areas)
        except Exception:  # noqa: BLE001 (a picture that fails must not cost the report)
            picture = None
        if picture is None:
            missed += 1
            continue
        variants = any(not exact for _, exact in picture.marked)
        out.append((picture.png, caption(hit, days, picture.page, variants)))
    return out, missed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--dry-run", action="store_true", help="print the message, send nothing")
    parser.add_argument("--today", type=date.fromisoformat, help="pretend it is this day (Nairobi)")
    parser.add_argument("--lead", type=date.fromisoformat, help="the day to lead with (default: tomorrow)")
    parser.add_argument("--areas", help="areas to look for (default: $OUTAGE_AREAS)")
    parser.add_argument("--pictures", type=Path, help="with --dry-run, write the notice pictures here")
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
    message = compose(reading, areas, today, lead=args.lead)
    shots, missed = photos(reading, areas, today, lead=args.lead)
    print(f"{len(shots)} picture(s) of the notices; {missed} block(s) not found in their PDF")
    if args.dry_run:
        print(message)
        if args.pictures:
            args.pictures.mkdir(parents=True, exist_ok=True)
            for k, (png, text) in enumerate(shots):
                (args.pictures / f"notice{k}.png").write_bytes(png)
                print(f"--- notice{k}.png\n{text}")
        return 0
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN", ""), os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat:
        print("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID (repository secrets).", file=sys.stderr)
        return 2
    send(token, chat, message)
    print("sent")
    if shots:
        try:
            send_photos(token, chat, shots)
            print("pictures sent")
        except RuntimeError as error:
            print(f"pictures not sent: {error}", file=sys.stderr)
            send(token, chat, "⚠️ The notice pictures didn't go through this time; the list above stands.")
    return 1 if reading.listing_error else 0


if __name__ == "__main__":
    sys.exit(main())
