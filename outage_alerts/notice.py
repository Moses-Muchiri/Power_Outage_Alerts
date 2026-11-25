"""A notice's text cut into its interruptions: area, day(s), time, the places named."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

# Upper case only: a place list can wrap onto a line starting "Area, ..." ("Kasambiji Area, Mere").
_AREA = re.compile(r"^\s*AREA\s*[:;,.]?\s*(?P<rest>.*)$")
_DATE = re.compile(r"\bDATE\s*[:;.]?\s*", re.I)
_TIME = re.compile(r"\bTIME\s*[:;.]?\s*(?P<rest>.*)$", re.I)
_DAY = re.compile(r"\b(\d{1,2})\s*[./]\s*(\d{1,2})\s*[./]\s*(\d{4})\b")
_WEEKDAY = re.compile(r"(mon|tues|wednes|thurs|fri|satur|sun)day\W*$", re.I)
_WEEKDAYS = ("mon", "tues", "wednes", "thurs", "fri", "satur", "sun")
_RANGE = re.compile(r"\bto\b|\s[-–—]\s|\buntil\b", re.I)
_END = re.compile(r"(?:&|\band\b)\s*adjacent\s+customers", re.I)
_HEADER = re.compile(r"^[A-Z][A-Z .,&'’/()-]*\b(?:REGION|COUNTY|COUNTIES)\b[A-Z .,&'’/()-]*$")


@dataclass
class Interruption:
    """One block of a notice: AREA, DATE, TIME and the places it lists."""

    area: str
    days: list[date] = field(default_factory=list)
    time: str = ""
    places: str = ""
    region: str = ""
    county: str = ""
    closed: bool = False

    @property
    def text(self) -> str:
        """Everything a place name could appear in: the area line and the places."""
        return f"{self.area}\n{self.places}"


def _days(text: str, near: date | None = None) -> list[date]:
    """The dates written in `text`; two joined by "to" or a dash are taken as a run of days.

    A date KPLC mistyped is checked against the weekday written before it and the notice's own
    date (`near`): an impossible date ("Saturday 14.14.2026"), one whose weekday disagrees
    ("Thursday 26.07.2026" in a November notice) or one far from the notice is replaced by the
    single day in the three weeks after the notice with that day number and weekday. When no
    single day fits, the date is dropped, so the block is reported as undated, never as past.
    """
    found: list[tuple[date, int, int]] = []
    for match in _DAY.finditer(text):
        weekday = _WEEKDAY.search(text[: match.start()])
        want = _WEEKDAYS.index(weekday[1].lower()) if weekday else None
        try:
            written: date | None = date(int(match[3]), int(match[2]), int(match[1]))
        except ValueError:
            written = None
        plausible = written is not None and (
            near is None
            or ((want is None or written.weekday() == want) and -7 <= (written - near).days <= 28)
        )
        if plausible and written is not None:
            found.append((written, match.start(), match.end()))
            continue
        if near is None or want is None:
            continue
        window = [near + timedelta(days=k) for k in range(22)]
        fits = [d for d in window if d.day == int(match[1]) and d.weekday() == want]
        if len(fits) == 1:
            found.append((fits[0], match.start(), match.end()))
    days = [d for d, _, _ in found]
    if len(found) == 2:
        (first, _, first_end), (last, last_start, _) = found
        if first < last and (last - first).days <= 14 and _RANGE.search(text[first_end:last_start]):
            days = [first + timedelta(days=d) for d in range((last - first).days + 1)]
    return sorted(set(days))


def _clean(text: str) -> str:
    return " ".join(text.replace("–", "–").replace("—", "–").split())


def parse(text: str, published: date | None = None) -> list[Interruption]:
    """Every AREA block in a notice's text, in order, with the region and county above it.

    `published` (the notice's own date) lets a mistyped date be recovered from its weekday.
    """
    blocks: list[Interruption] = []
    region = county = ""
    current: Interruption | None = None
    for raw in text.splitlines():
        line = _clean(raw)
        if not line:
            continue
        area = _AREA.match(line)
        if area:
            current = Interruption(area=_clean(area["rest"]).rstrip(" ,;:"), region=region, county=county)
            blocks.append(current)
            line = ""
        elif _HEADER.match(line) and len(line) <= 60:
            if "COUNT" in line:
                county = line
            else:
                region, county = line, ""
            current = None
            continue
        if current is None or not line:
            continue
        date_at = _DATE.search(line)
        time_at = _TIME.search(line)
        if date_at:
            stop = time_at.start() if time_at and time_at.start() > date_at.start() else len(line)
            current.days = sorted(set(current.days) | set(_days(line[date_at.end() : stop], published)))
        if time_at:
            current.time = _clean(time_at["rest"])
        if date_at or time_at:
            continue
        if current.closed:
            continue
        current.places = _clean(f"{current.places} {line}")
        if _END.search(line):
            current.closed = True
    return blocks
