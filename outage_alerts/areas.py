"""Your areas, and whether a notice's block names one of them.

KPLC spells the same place several ways (one notice has "ARGWINGS KODHEK" over "Part of Arwings
Kodhek", others "Springvalley" for "Spring Valley"), so each area takes aliases and a match allows
a letter or two of difference on longer names, always on whole words. A short or common name
can be held to the counties it is meant in ("KU @ Nairobi, Kiambu"), so "KU Kitui Campus" is not
taken for Kenyatta University's main campus.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Area:
    """A place you care about: the name to report it by, every spelling to look for, and the
    counties (or regions) it counts in, none meaning anywhere."""

    name: str
    aliases: tuple[str, ...]
    within: tuple[str, ...] = ()

    def allows(self, region: str, county: str) -> bool:
        """Whether a block under these headings can be this area: its county decides when the
        notice gives one, else its region; a block under neither is allowed."""
        if not self.within:
            return True
        heading = norm(county or region)
        return not heading or any(norm(place) in heading for place in self.within)


def norm(text: str) -> str:
    """Lower case, accents dropped, anything not a letter or digit a space."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain.lower()).split())


def parse_areas(spec: str) -> list[Area]:
    """`Kahawa West; Spring Valley|Springvalley; KU @ Nairobi, Kiambu`: areas split by ";" or new
    lines, spellings by "|", and after an "@" the counties or regions the area counts in, by ","."""
    areas = []
    for chunk in re.split(r"[;\n]", spec):
        spellings, _, within = chunk.partition("@")
        names = [n.strip() for n in spellings.split("|") if n.strip()]
        places = tuple(p.strip() for p in within.split(",") if p.strip())
        if names:
            areas.append(Area(names[0], tuple(dict.fromkeys(names)), places))
    return areas


def _distance(a: str, b: str, cap: int) -> int:
    """Levenshtein distance, stopping once it passes `cap`."""
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        row = [i]
        for j, cb in enumerate(b, 1):
            row.append(min(previous[j] + 1, row[j - 1] + 1, previous[j - 1] + (ca != cb)))
        if min(row) > cap:
            return cap + 1
        previous = row
    return previous[-1]


def _slack(length: int) -> int:
    """Letters of difference allowed: none under 9 letters ("Ruaka" must not meet "Ruiru"),
    one to 13 ("Arwings" for "Argwings"), two from 14."""
    return 0 if length < 9 else 1 if length < 14 else 2


@dataclass(frozen=True)
class Span:
    """A run of words that names an area: token positions (end exclusive), the alias, and
    whether it is written exactly as the alias (spaces and case aside) or is a variant within
    the slack."""

    start: int
    end: int
    alias: str
    exact: bool


def spans(area: Area, tokens: list[str]) -> list[Span]:
    """Every run of `tokens` (normalised words) that names `area`, left to right, never overlapping.

    Every run of one to (alias words + 1) consecutive words is compared with each alias, spaces
    ignored, so "Spring Valley" meets "Springvalley" and "Spring Vally"; a run must match on its
    own, never as part of a longer word. Where runs overlap, the closest spelling wins, then the
    longer run, then the earlier: "KM, Kenyatta University" is the exact two words, not a
    three-word variant that swallows "KM".
    """
    targets = []
    for alias in area.aliases:
        target = norm(alias).replace(" ", "")
        if target:
            targets.append((alias, target, _slack(len(target)), len(norm(alias).split()) + 1))
    candidates: list[tuple[int, int, int, str]] = []  # (distance, -size, start, alias)
    for start in range(len(tokens)):
        for alias, target, slack, width in targets:
            for size in range(1, width + 1):
                if start + size > len(tokens):
                    break
                run = "".join(tokens[start : start + size])
                if len(run) > len(target) + slack:
                    break
                distance = _distance(run, target, slack)
                if distance <= slack:
                    candidates.append((distance, -size, start, alias))
    taken: set[int] = set()
    out: list[Span] = []
    for distance, negative, start, alias in sorted(candidates):
        cover = set(range(start, start - negative))
        if cover & taken:
            continue
        taken |= cover
        out.append(Span(start, start - negative, alias, distance == 0))
    return sorted(out, key=lambda span: span.start)


def found(area: Area, text: str) -> str | None:
    """The alias of `area` that `text` first names, or None (see `spans`)."""
    hits = spans(area, norm(text).split())
    return hits[0].alias if hits else None
