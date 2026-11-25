"""A picture of the notice itself: the block that names your area, cut from the PDF, the names marked.

The block is found on its page by its AREA heading (pdfplumber's word positions), cut from that
heading down to the next AREA or region heading in the same column, and rendered (pypdfium2,
through pdfplumber). Every word that names one of your areas is marked: yellow where it is
written as you wrote it, orange where KPLC wrote a variant the matcher allowed.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

import pdfplumber
from PIL import Image, ImageDraw

from .areas import Area, norm, spans
from .notice import Interruption

RESOLUTION = 150  # dots per inch; a two-column block comes out about 830 pixels wide
EXACT = (255, 214, 0)
VARIANT = (255, 136, 0)
_AREA = re.compile(r"^AREA\b")
_HEADER = re.compile(r"\b(REGION|COUNTY|COUNTIES)\b")


@dataclass
class Snip:
    """One block's picture: PNG bytes, its page (from 1), and the words marked on it."""

    png: bytes
    page: int
    marked: list[tuple[str, bool]] = field(default_factory=list)  # (the words as printed, exact)


def _lines(words: list[dict]) -> list[list[dict]]:
    rows: list[list[dict]] = []
    for word in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if rows and abs(rows[-1][0]["top"] - word["top"]) < 3:
            rows[-1].append(word)
        else:
            rows.append([word])
    return rows


def _columns(words: list[dict], width: float) -> list[tuple[float, float]]:
    """The page's columns, from where its AREA headings start: one, or a left and a right."""
    starts = sorted(w["x0"] for w in words if _AREA.match(w["text"]))
    right = [x for x in starts if x > width * 0.4]
    if starts and right and min(starts) < width * 0.4:
        split = min(right) - 8
        return [(0.0, split), (split, width)]
    return [(0.0, width)]


def _region(words: list[dict], head: dict, column: tuple[float, float]) -> list[dict]:
    """The words of the block whose AREA heading is `head`: down to the next heading in its column."""
    inside = [w for w in words if column[0] - 2 <= w["x0"] < column[1]]
    below = [w for w in inside if w["top"] > head["top"] + 2]
    stops = [w["top"] for w in below if _AREA.match(w["text"])]
    for line in _lines(below):
        text = " ".join(w["text"] for w in line)
        if _HEADER.search(text) and text == text.upper() and not _AREA.match(text):
            stops.append(line[0]["top"])
    stop = min(stops, default=head["top"] + 360)
    return [w for w in inside if head["top"] - 1 <= w["top"] < min(stop, head["top"] + 360)]


def _heading(words: list[dict], head: dict) -> str:
    return " ".join(w["text"] for w in words if abs(w["top"] - head["top"]) < 3 and w["x0"] > head["x0"])


def _score(a: str, b: str) -> float:
    return SequenceMatcher(None, norm(a)[:400], norm(b)[:400]).ratio()


def snip(data: bytes, block: Interruption, areas: list[Area]) -> Snip | None:
    """The picture of `block` in the PDF `data`, its area names marked; None if it isn't found."""
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        best: tuple[float, int, list[dict]] | None = None
        for number, page in enumerate(pdf.pages):
            words = page.extract_words()
            columns = _columns(words, page.width)
            for head in (w for w in words if _AREA.match(w["text"])):
                column = next(c for c in columns if c[0] - 2 <= head["x0"] < c[1])
                same_column = [w for w in words if column[0] - 2 <= w["x0"] < column[1]]
                title = _score(_heading(same_column, head), block.area)
                if title < 0.7:
                    continue
                region = _region(words, head, column)
                score = title + _score(" ".join(w["text"] for w in region), block.text)
                if best is None or score > best[0]:
                    best = (score, number, region)
        if best is None:
            return None
        _, number, region = best
        page = pdf.pages[number]
        left = max(0.0, min(w["x0"] for w in region) - 8)
        top = max(0.0, min(w["top"] for w in region) - 8)
        right = min(page.width, max(w["x1"] for w in region) + 8)
        bottom = min(page.height, max(w["bottom"] for w in region) + 8)
        image = page.crop((left, top, right, bottom)).to_image(resolution=RESOLUTION).original
    image = image.convert("RGBA")
    scale = image.width / (right - left)
    tokens: list[str] = []
    owner: list[int] = []
    for index, word in enumerate(region):
        for token in norm(word["text"]).split():
            tokens.append(token)
            owner.append(index)
    marks: dict[int, bool] = {}
    for area in (a for a in areas if a.allows(block.region, block.county)):
        for span in spans(area, tokens):
            for index in {owner[k] for k in range(span.start, span.end)}:
                marks[index] = marks.get(index, False) or span.exact
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for index, exact in marks.items():
        word = region[index]
        box = [
            (word["x0"] - left - 1.5) * scale,
            (word["top"] - top - 1.5) * scale,
            (word["x1"] - left + 1.5) * scale,
            (word["bottom"] - top + 1.5) * scale,
        ]
        colour = EXACT if exact else VARIANT
        draw.rectangle(box, fill=(*colour, 110), outline=(*colour, 255), width=3)
    picture = Image.alpha_composite(image, overlay).convert("RGB")
    out = io.BytesIO()
    picture.save(out, "PNG", optimize=True)
    ordered = sorted(marks, key=lambda i: (region[i]["top"], region[i]["x0"]))
    return Snip(out.getvalue(), number + 1, [(region[i]["text"], marks[i]) for i in ordered])
