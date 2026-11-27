"""The message: the day it leads with first (today in the morning, tomorrow in the evening), then the
rest of KPLC's published schedule for your areas."""

from __future__ import annotations

import html
from dataclasses import dataclass, field
from datetime import date, timedelta

from .areas import Area, found
from .kplc import Notice
from .notice import Interruption

LIMIT = 4000  # Telegram allows 4,096 characters a message


@dataclass
class Hit:
    """An interruption naming one or more of your areas, on one day (None when its date is unreadable)."""

    day: date | None
    block: Interruption
    names: list[str]
    notice: Notice


@dataclass
class Reading:
    """What the run read: the notices, their blocks, their PDFs, and what could not be read."""

    notices: list[tuple[Notice, list[Interruption]]] = field(default_factory=list)
    failed: list[tuple[Notice, str]] = field(default_factory=list)
    listing_error: str = ""
    pdfs: dict[str, bytes] = field(default_factory=dict)

    @property
    def last_day(self) -> date | None:
        days = [d for _, blocks in self.notices for b in blocks for d in b.days]
        return max(days) if days else None


def hits(reading: Reading, areas: list[Area], start: date) -> list[Hit]:
    """Every block naming any of `areas` on `start` or later (or with no readable date), by day."""
    out: dict[tuple[str, str, date | None], Hit] = {}
    for notice, blocks in reading.notices:
        for block in blocks:
            names = [
                area.name
                for area in areas
                if area.allows(block.region, block.county) and found(area, block.text)
            ]
            if not names:
                continue
            days: list[date | None] = [d for d in block.days if d >= start] if block.days else [None]
            for day in days:
                key = (block.area, block.places, day)
                if key not in out:
                    out[key] = Hit(day, block, names, notice)
    return sorted(out.values(), key=lambda h: (h.day or date.max, h.block.area))


def _day(d: date) -> str:
    return f"{d:%a} {d.day} {d:%b}"


def _line(hit: Hit, places: bool) -> str:
    when = html.escape(hit.block.time or "time not given")
    text = f"• <b>{html.escape(hit.block.area)}</b>, {when} (names {html.escape(', '.join(hit.names))})"
    if places and hit.block.places:
        text += f"\n  <i>{html.escape(hit.block.places)}</i>"
    return text


def _link(notice: Notice) -> str:
    return f'<a href="{html.escape(notice.url, quote=True)}">{html.escape(notice.title)}</a>'


def _when(lead: date, today: date) -> str:
    """How the message names the day it leads with: "today", "tomorrow" or "on Sat 28 Nov"."""
    if lead == today:
        return "today"
    if lead == today + timedelta(days=1):
        return "tomorrow"
    return f"on {_day(lead)}"


def compose(reading: Reading, areas: list[Area], today: date, lead: date | None = None) -> str:
    """The message sent on `today` (Nairobi), leading with `lead` (default tomorrow): that day, later
    days, then what was read."""
    lead = lead or today + timedelta(days=1)
    when = _when(lead, today)
    names = ", ".join(a.name for a in areas)
    head = f"⚡ <b>KPLC planned outages</b> · {_day(today)}"
    if reading.listing_error:
        moment = "this morning" if lead <= today else "tonight"
        return (
            f"{head}\n\n⚠️ Couldn't read KPLC's notices {moment} ({html.escape(reading.listing_error)}), "
            'so no all-clear. Check <a href="https://www.kplc.co.ke/customer-support#powerschedule">'
            "KPLC's schedule</a>; I'll try again at the next report."
        )
    found_hits = hits(reading, areas, lead)
    soon = [h for h in found_hits if h.day == lead]
    later = [h for h in found_hits if h.day is not None and h.day > lead]
    undated = [h for h in found_hits if h.day is None]
    last = reading.last_day
    covered = last is not None and last >= lead
    parts = [head, ""]
    if soon:
        label = f"{when.capitalize()}, {_day(lead)}" if not when.startswith("on ") else _day(lead)
        parts.append(f"⚠️ <b>{label}</b>")
        parts += [_line(h, places=True) for h in soon]
    elif covered and not reading.failed:
        parts.append(f"✅ <b>No planned outage {when}</b> ({_day(lead)}) for {html.escape(names)}.")
    elif covered:
        parts.append(f"✅ No planned outage {when} ({_day(lead)}) in the notices I could read.")
    else:
        ends = f"ends {_day(last)}" if last else "has no dates I could read"
        parts.append(
            f"ℹ️ KPLC's published schedule {ends}, so {when} ({_day(lead)}) isn't covered yet: no all-clear."
        )
    if later:
        parts += ["", "<b>Later in the published schedule</b>"]
        for hit in later:
            parts.append(f"{_day(hit.day)}: " + _line(hit, places=False)[2:])
    elif covered and last is not None and last > lead:
        parts += ["", f"Nothing else listed for your areas through {_day(last)}."]
    if undated:
        parts += ["", "<b>Named, but the date didn't read; check the notice</b>"]
        parts += [_line(h, places=False) + f" ({_link(h.notice)})" for h in undated]
    for notice, reason in reading.failed:
        parts += ["", f"⚠️ Couldn't read {_link(notice)} ({html.escape(reason)})."]
    read = [_link(n) for n, _ in reading.notices]
    parts += ["", "Read: " + (", ".join(read) if read else "no notice in the last three weeks")]
    message = "\n".join(parts)
    if len(message) > LIMIT:
        message = message[: LIMIT - 40].rsplit("\n", 1)[0] + "\n… (cut; see the notices)"
    return message


def pictures(
    reading: Reading, areas: list[Area], today: date, limit: int = 10, lead: date | None = None
) -> list[tuple[Hit, list[date]]]:
    """The blocks to picture: each block named from `lead` (default tomorrow) on once, with its days,
    by day."""
    lead = lead or today + timedelta(days=1)
    grouped: dict[tuple[str, str, str], tuple[Hit, list[date]]] = {}
    for hit in hits(reading, areas, lead):
        key = (hit.notice.url, hit.block.area, hit.block.places)
        if key not in grouped:
            grouped[key] = (hit, [])
        if hit.day is not None:
            grouped[key][1].append(hit.day)
    return list(grouped.values())[:limit]


def caption(hit: Hit, days: list[date], page: int, variants: bool) -> str:
    """A picture's caption: when, the area, the time, which notice and page, and the colours."""
    when = ", ".join(_day(d) for d in days) if days else "date unreadable"
    text = (
        f"<b>{html.escape(when)}</b> · {html.escape(hit.block.area)} · "
        f"{html.escape(hit.block.time or 'time not given')}\n"
        f"{_link(hit.notice)}, page {page}\n"
        "🟨 as you spelt it"
    )
    if variants:
        text += " · 🟧 KPLC's variant"
    return text
