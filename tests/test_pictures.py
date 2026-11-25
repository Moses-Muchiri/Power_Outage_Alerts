"""The notice pictures: the block found on its page, the names marked, and the album sent."""

from __future__ import annotations

import io
import json
from datetime import date

from PIL import Image

from outage_alerts import __main__ as cli
from outage_alerts import telegram
from outage_alerts.areas import Area, norm, parse_areas, spans
from outage_alerts.kplc import Notice, pdf_text
from outage_alerts.notice import parse
from outage_alerts.report import Reading, caption, pictures
from outage_alerts.snip import EXACT, VARIANT, snip


def _escape(text: str) -> str:
    latin = text.encode("cp1252").decode("latin-1")
    return latin.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _pdf(lines: list[tuple[float, float, str]], width: float = 842, height: float = 1190) -> bytes:
    """A one-page PDF with each (x, y from the top, text) written in Helvetica 10."""
    body = (
        "BT /F1 10 Tf "
        + " ".join(f"1 0 0 1 {x} {height - y} Tm ({_escape(text)}) Tj" for x, y, text in lines)
        + " ET"
    )
    stream = body.encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] "
        "/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % number + obj + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    out.write(b"".join(b"%010d 00000 n \n" % o for o in offsets))
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref))
    return out.getvalue()


NOTICE = _pdf(
    [
        (42, 60, "NAIROBI REGION"),
        (42, 80, "AREA: PART OF SPRING VALLEY"),
        (42, 92, "DATE: Thursday 26.11.2026"),
        (260, 92, "TIME: 9.00 A.M. – 5.00 P.M."),
        (42, 104, "Peponi Rd, Eldama Park, Peponi Gardens & adjacent customers."),
        (42, 130, "AREA: KITSURU"),
        (42, 142, "DATE: Friday 27.11.2026"),
        (260, 142, "TIME: 9.00 A.M. – 5.00 P.M."),
        (42, 154, "Kitsuru Springs & adjacent customers."),
        (444, 60, "PARTS OF KIAMBU COUNTY"),
        (444, 80, "AREA: JACRIDGE, KIWANJA"),
        (444, 92, "DATE: Friday 27.11.2026"),
        (640, 92, "TIME: 8.30 A.M. – 4.30 P.M."),
        (444, 104, "Jackrige Sch, Kiwanja Mkt, Gitambaya & adjacent customers."),
        (444, 130, "AREA: RUAKA"),
        (444, 142, "DATE: Saturday 28.11.2026"),
        (444, 154, "Ruaka Town & adjacent customers."),
    ]
)
AREAS = parse_areas("Jacridge|Jackridge; Kiwanja; Peponi Gardens")


def _reading() -> Reading:
    notice = Notice(
        "Power Maintenance Notice - 19.11.2026", "https://kplc.co.ke/storage/X.pdf", date(2026, 11, 19)
    )
    return Reading(notices=[(notice, parse(pdf_text(NOTICE), notice.published))], pdfs={notice.url: NOTICE})


def _colours(png: bytes) -> set[tuple[int, int, int]]:
    with Image.open(io.BytesIO(png)) as image:
        return {tuple(c[:3]) for _, c in image.convert("RGB").getcolors(1 << 20)}


def test_spans_tell_an_exact_spelling_from_a_variant() -> None:
    area = Area("Jacridge", ("Jacridge", "Jackridge"))
    found = spans(area, norm("Jackrige Sch, Jack Ridge, Jacridge Est").split())
    assert [(s.alias, s.exact) for s in found] == [
        ("Jackridge", False),
        ("Jackridge", True),
        ("Jacridge", True),
    ]
    assert spans(Area("Kiwanja", ("Kiwanja",)), norm("Kiwanda, Kiwanjas").split()) == []
    ku = Area("Kenyatta University", ("Kenyatta University", "KU"))
    found = spans(ku, norm("Farmers Choice, KM, Kenyatta University, Nyayo Est, KU Sch").split())
    assert [(s.start, s.end, s.exact) for s in found] == [(3, 5, True), (7, 8, True)]


def test_the_picture_is_the_block_in_its_column_with_the_names_marked() -> None:
    blocks = parse(pdf_text(NOTICE), date(2026, 11, 19))
    block = next(b for b in blocks if b.area == "JACRIDGE, KIWANJA")
    picture = snip(NOTICE, block, AREAS)
    assert picture is not None and picture.page == 1
    assert picture.marked == [("JACRIDGE,", True), ("KIWANJA", True), ("Jackrige", False), ("Kiwanja", True)]
    with Image.open(io.BytesIO(picture.png)) as image:
        width, height = image.size
    assert 700 < width < 900, "one column wide, not the page"
    assert 70 < height < 150, "the block alone: from its heading to the next"
    colours = _colours(picture.png)
    assert EXACT in colours and VARIANT in colours


def test_a_block_that_is_not_in_the_pdf_has_no_picture() -> None:
    block = parse(pdf_text(NOTICE), date(2026, 11, 19))[0]
    block.area = "NOWHERE AT ALL"
    assert snip(NOTICE, block, AREAS) is None


def test_tonight_pictures_one_per_block_with_its_days_and_a_caption() -> None:
    chosen = pictures(_reading(), AREAS, date(2026, 11, 25))
    assert [(hit.block.area, days) for hit, days in chosen] == [
        ("PART OF SPRING VALLEY", [date(2026, 11, 26)]),
        ("JACRIDGE, KIWANJA", [date(2026, 11, 27)]),
    ]
    text = caption(chosen[1][0], chosen[1][1], 1, variants=True)
    assert text.startswith("<b>Fri 27 Nov</b> · JACRIDGE, KIWANJA · 8.30 A.M. – 4.30 P.M.")
    assert "page 1" in text and "🟧 KPLC's variant" in text
    assert "🟧" not in caption(chosen[0][0], chosen[0][1], 1, variants=False)
    shots, missed = cli.photos(_reading(), AREAS, date(2026, 11, 25))
    assert len(shots) == 2 and missed == 0 and shots[0][0].startswith(b"\x89PNG")


def test_photos_go_as_one_silent_album_or_a_single_photo(monkeypatch) -> None:
    calls = []

    class Reply:
        ok, status_code = True, 200
        headers = {"content-type": "application/json"}  # noqa: RUF012

        @staticmethod
        def json():
            return {"ok": True}

    def post(url, **kwargs):
        calls.append((url.rsplit("/", 1)[1], kwargs))
        return Reply()

    monkeypatch.setattr(telegram.requests, "post", post)
    telegram.send_photos("T", "42", [(b"a", "one"), (b"b", "two")])
    telegram.send_photos("T", "42", [(b"c", "x" * 2000)])
    (album, sent), (single, alone) = calls
    assert album == "sendMediaGroup" and set(sent["files"]) == {"p0", "p1"}
    assert [m["media"] for m in json.loads(sent["data"]["media"])] == ["attach://p0", "attach://p1"]
    assert sent["data"]["disable_notification"] == "true"
    assert single == "sendPhoto" and len(alone["data"]["caption"]) == telegram.CAPTION
