"""Your areas, and whether a notice's block names one of them.

KPLC spells the same place several ways (one notice has "ARGWINGS KODHEK" over "Part of Arwings
Kodhek", others "Springvalley" for "Spring Valley"), so each area takes aliases and a match allows
a letter or two of difference on longer names, always on whole words.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Area:
    """A place you care about: the name to report it by, and every spelling to look for."""

    name: str
    aliases: tuple[str, ...]


def norm(text: str) -> str:
    """Lower case, accents dropped, anything not a letter or digit a space."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain.lower()).split())


def parse_areas(spec: str) -> list[Area]:
    """`Kahawa West; Spring Valley|Springvalley`: areas split by ";" or new lines, aliases by "|"."""
    areas = []
    for chunk in re.split(r"[;\n]", spec):
        names = [n.strip() for n in chunk.split("|") if n.strip()]
        if names:
            areas.append(Area(names[0], tuple(dict.fromkeys(names))))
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


def found(area: Area, text: str) -> str | None:
    """The alias of `area` that `text` names, or None.

    Every run of one to (alias words + 1) consecutive words is compared with the alias, spaces
    ignored, so "Spring Valley" meets "Springvalley" and "Spring Vally"; a run must match on its own,
    never as part of a longer word.
    """
    words = norm(text).split()
    for alias in area.aliases:
        target = norm(alias).replace(" ", "")
        if not target:
            continue
        slack = _slack(len(target))
        span = len(norm(alias).split()) + 1
        for start in range(len(words)):
            for size in range(1, span + 1):
                run = "".join(words[start : start + size])
                if len(run) > len(target) + slack:
                    break
                if _distance(run, target, slack) <= slack:
                    return alias
    return None
