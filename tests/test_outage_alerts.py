"""The listing, the parser, the matcher and the message, on text shaped like KPLC's own."""

from __future__ import annotations

from datetime import date
from typing import ClassVar

import pytest

from outage_alerts import telegram
from outage_alerts.areas import Area, found, parse_areas
from outage_alerts.kplc import Notice, list_notices, recent
from outage_alerts.notice import parse
from outage_alerts.report import Reading, compose, hits

PAGE = """
<div>Nov 19, 2026 15:18 pm</div>
<a href="https://kplc.co.ke/storage/01M7TGHN6R9VFBPQ2YAGNDZBVA.pdf" class="x">
    Power Maintenance Notice - 19.11.2026
    <svg></svg></a>
<a href="https://kplc.co.ke/storage/01M52D3HG8793C6RJYE1ZTM0C9.pdf">
    Special Power Supply Interruption Notice - 16.10.2026</a>
<a href="https://www.kplc.co.ke/storage/01JVCQ8RJYH48W20C99ZRZNVCN.pdf">Cost Handbook</a>
<a href="https://kplc.co.ke/storage/01M7TGHN6R9VFBPQ2YAGNDZBVA.pdf">Power Maintenance Notice - 19.11.2026</a>
"""

NOTICE = """Power Maintenance Notice
Notice is hereby given under Rule 27 of the Electric Power Rules

NAIROBI REGION
AREA: PART OF SPRING VALLEY
DATE: Thursday 26.11.2026                         TIME: 9.00 A.M. – 5.00 P.M.
Peponi Rd, Eldama Park, Peponi Gardens, Part of Spring Valley Rd & adjacent
customers.

PARTS OF KIAMBU COUNTY
AREA; RUAKA, GACHIE
DATE: Saturday 28.14.2026
Ruaka Town, Gachie Mkt, Two Rivers & adjacent customers.

TIME: 8.30 A.M. – 4.30 P.M.

COAST REGION
PARTS OF KILIFI COUNTY
AREA, GANDA, MITANGANI
DATE: Monday 30.11.2026 to Tuesday 01.12.2026      TIME: 9.00 A.M. – 4.00 P.M.
Galana Energies, Sun Park Areas, Mitangani, Ngurureni, Ganda Areas, Kasambiji
Area, Mere, Kwa Chief, Madunguni and adjacent customers.
"""


def test_the_listing_gives_each_notice_once_newest_first_and_skips_other_pdfs():
    notices = list_notices(PAGE)
    assert [n.title for n in notices] == [
        "Power Maintenance Notice - 19.11.2026",
        "Special Power Supply Interruption Notice - 16.10.2026",
    ]
    assert notices[0].published == date(2026, 11, 19)
    assert [n.title[-10:] for n in recent(notices, date(2026, 11, 25))] == ["19.11.2026"]


def test_the_parser_reads_each_block_whatever_its_punctuation_and_order():
    blocks = parse(NOTICE, published=date(2026, 11, 19))
    assert [b.area for b in blocks] == ["PART OF SPRING VALLEY", "RUAKA, GACHIE", "GANDA, MITANGANI"]
    first, second, third = blocks
    assert first.days == [date(2026, 11, 26)] and first.time == "9.00 A.M. – 5.00 P.M."
    assert first.places.endswith("& adjacent customers.") and first.region == "NAIROBI REGION"
    assert second.county == "PARTS OF KIAMBU COUNTY" and second.time == "8.30 A.M. – 4.30 P.M."
    assert second.days == [date(2026, 11, 28)], "the mistyped month is recovered from the weekday"
    assert third.days == [date(2026, 11, 30), date(2026, 12, 1)]
    assert "Kwa Chief" in third.places, "a wrapped line starting 'Area,' stays in the list"
    assert third.region == "COAST REGION" and third.county == "PARTS OF KILIFI COUNTY"


def test_a_mistyped_date_without_the_notice_date_is_left_unread():
    assert parse(NOTICE)[1].days == []


def test_areas_take_aliases_spacing_and_a_letter_of_slack_only_on_long_names():
    areas = parse_areas("Spring Valley; Two Rivers|2 Rivers\nKwa Chief")
    assert [a.name for a in areas] == ["Spring Valley", "Two Rivers", "Kwa Chief"]
    valley, rivers, chief = areas
    assert found(valley, "Part of Spring Vally Rd") == "Spring Valley"
    assert found(valley, "Springvalley Est") == "Spring Valley"
    assert found(rivers, "near 2 Rivers Mall") == "2 Rivers"
    assert found(chief, "Kwa Chiefs") is None, "short names match exactly, on whole words"
    assert found(Area("Ruiru", ("Ruiru",)), "Ruiri Town, Ruaraka") is None
    assert found(Area("Kahawa West", ("Kahawa West",)), "KAHAWA WEST") == "Kahawa West"


def _reading(notice_date: date = date(2026, 11, 19)) -> Reading:
    notice = Notice("Power Maintenance Notice - 19.11.2026", "https://kplc.co.ke/storage/X.pdf", notice_date)
    return Reading(notices=[(notice, parse(NOTICE, notice_date))])


def test_tomorrow_comes_first_with_its_places_and_later_days_follow():
    areas = parse_areas("Peponi Gardens; Mitangani")
    message = compose(_reading(), areas, date(2026, 11, 25))
    assert "⚠️ <b>Tomorrow, Thu 26 Nov</b>" in message
    assert "<b>PART OF SPRING VALLEY</b>, 9.00 A.M. – 5.00 P.M. (names Peponi Gardens)" in message
    assert "<i>Peponi Rd, Eldama Park" in message and "&amp; adjacent" in message
    assert "Mon 30 Nov: <b>GANDA, MITANGANI</b>" in message and "Tue 1 Dec: <b>GANDA" in message
    assert "No planned outage" not in message


def test_the_all_clear_is_given_only_when_the_schedule_covers_tomorrow():
    areas = parse_areas("Gitambaya")
    clear = compose(_reading(), areas, date(2026, 11, 25))
    assert "✅ <b>No planned outage tomorrow</b> (Thu 26 Nov) for Gitambaya." in clear
    assert "Nothing else listed for your areas through Tue 1 Dec." in clear
    late = compose(_reading(), areas, date(2026, 12, 1))
    assert "isn't covered yet: no all-clear" in late and "✅" not in late


def test_no_all_clear_when_the_listing_or_a_notice_cannot_be_read():
    areas = parse_areas("Gitambaya")
    down = compose(Reading(listing_error="ConnectTimeout"), areas, date(2026, 11, 25))
    assert "Couldn't read KPLC's notices tonight (ConnectTimeout), so no all-clear" in down
    day = date(2026, 11, 25)
    morning = compose(Reading(listing_error="ConnectTimeout"), areas, day, lead=day)
    assert "Couldn't read KPLC's notices this morning" in morning
    reading = _reading()
    reading.failed.append(
        (Notice("Special Notice - 24.11.2026", "https://kplc.co.ke/s.pdf", None), "PDFSyntaxError")
    )
    soft = compose(reading, areas, date(2026, 11, 25))
    assert "in the notices I could read" in soft and "Couldn't read <a href" in soft


def test_one_block_naming_several_areas_is_one_line():
    found_hits = hits(_reading(), parse_areas("Peponi Rd; Eldama Park"), date(2026, 11, 26))
    assert len(found_hits) == 1 and found_hits[0].names == ["Peponi Rd", "Eldama Park"]


def test_telegram_refusals_raise_without_echoing_the_token(monkeypatch):
    class Reply:
        ok, status_code = False, 401
        headers: ClassVar[dict[str, str]] = {"content-type": "application/json"}

        @staticmethod
        def json():
            return {"ok": False, "description": "Unauthorized"}

    monkeypatch.setattr(telegram.requests, "post", lambda *a, **k: Reply())
    with pytest.raises(RuntimeError) as error:
        telegram.send("123:SECRET", "42", "hi")
    assert "Unauthorized" in str(error.value) and "SECRET" not in str(error.value)


def test_a_valid_date_with_the_wrong_weekday_is_corrected_from_the_notice_date():
    text = (
        "PARTS OF HOMA BAY COUNTY\nAREA: RUGA, NGERE, KIJAWA\n"
        "DATE: Thursday 26.07.2026          TIME: 9.00 A.M. – 5.00 P.M.\n"
        "Ruga, Akelle, Ngere & adjacent customers.\n"
        "AREA: NOWHERE\nDATE: Monday 26.07.2026\nNowhere & adjacent customers.\n"
    )
    ruga, nowhere = parse(text, published=date(2026, 11, 19))
    assert ruga.days == [date(2026, 11, 26)], "a November notice's 'Thursday 26.07' is Thursday 26 November"
    assert nowhere.days == [], "no Monday the 26th within three weeks: undated, never a July day"
    assert parse(text)[0].days == [date(2026, 7, 26)], "without the notice date it is taken as written"


def test_an_area_held_to_counties_counts_only_there() -> None:
    (ku,) = parse_areas("Kenyatta University|KU @ Nairobi, Kiambu")
    assert ku.aliases == ("Kenyatta University", "KU") and ku.within == ("Nairobi", "Kiambu")
    assert ku.allows("NAIROBI REGION", "") and ku.allows("NORTH EASTERN REGION", "PARTS OF KIAMBU COUNTY")
    assert not ku.allows("NAIROBI REGION", "PARTS OF KITUI COUNTY"), "the county decides over the region"
    assert ku.allows("", ""), "a block under no heading is not ruled out"
    assert parse_areas("Ruaka")[0].allows("COAST REGION", "PARTS OF KILIFI COUNTY")
    text = (
        "NAIROBI REGION\nPARTS OF KITUI COUNTY\nAREA: KWA VONZA\nDATE: Thursday 22.10.2026\n"
        "Seku University, KU Kitui Campus & adjacent customers.\n"
    )
    notice = Notice("N - 15.10.2026", "https://kplc.co.ke/s/N.pdf", date(2026, 10, 15))
    reading = Reading(notices=[(notice, parse(text, date(2026, 10, 15)))])
    assert hits(reading, [ku], date(2026, 10, 21)) == []
    assert len(hits(reading, parse_areas("KU"), date(2026, 10, 21))) == 1


def test_the_morning_report_leads_with_today():
    areas = parse_areas("Peponi Gardens; Gitambaya")
    morning = compose(_reading(), areas, date(2026, 11, 26), lead=date(2026, 11, 26))
    assert "⚠️ <b>Today, Thu 26 Nov</b>" in morning and "Tomorrow" not in morning
    clear = compose(_reading(), parse_areas("Gitambaya"), date(2026, 11, 27), lead=date(2026, 11, 27))
    assert "✅ <b>No planned outage today</b> (Fri 27 Nov) for Gitambaya." in clear


def test_a_late_evening_report_names_its_day_after_midnight():
    # The 22:00 report for Thu 26 Nov, started after midnight, still leads with Thursday: now "today".
    late = compose(_reading(), parse_areas("Peponi Gardens"), date(2026, 11, 26), lead=date(2026, 11, 26))
    assert "⚠️ <b>Today, Thu 26 Nov</b>" in late
    ahead = compose(_reading(), parse_areas("Peponi Gardens"), date(2026, 11, 24), lead=date(2026, 11, 26))
    assert "⚠️ <b>Thu 26 Nov</b>" in ahead
