"""Which report a run is for, however late GitHub starts it."""

from __future__ import annotations

from datetime import date, datetime

import pytest

from outage_alerts.slot import NAIROBI, by_clock, from_cron, latest, main


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, day, hour, minute, tzinfo=NAIROBI)


def test_each_cron_line_names_its_slot() -> None:
    assert from_cron("7 4 * * *") == "morning" and from_cron("7 19 * * *") == "evening"
    with pytest.raises(ValueError):
        from_cron("17 16 * * *")


def test_the_morning_report_leads_with_today_and_runs_until_the_evening_one() -> None:
    slot = latest("morning", at(27, 7, 2))
    assert slot.due == at(27, 7) and slot.until == at(27, 22) and slot.lead == date(2026, 11, 27)
    assert not slot.stale(at(27, 15)) and slot.stale(at(27, 22, 30))


def test_an_evening_run_that_starts_after_midnight_is_still_the_evening_report() -> None:
    slot = latest("evening", at(28, 3, 22))  # GitHub started the 22:00 run five hours late
    assert slot.due == at(27, 22) and slot.lead == date(2026, 11, 28)
    assert not slot.stale(at(28, 3, 22))
    assert latest("evening", at(28, 7, 30)).stale(at(28, 7, 30))  # the morning report has taken over


def test_a_run_a_little_early_counts_for_its_slot() -> None:
    assert latest("morning", at(27, 6, 50)).due == at(27, 7)
    assert latest("morning", at(27, 6, 30)).due == at(26, 7)


def test_the_clock_picks_whichever_report_fell_due_last() -> None:
    assert by_clock(at(27, 12)).name == "morning"
    assert by_clock(at(27, 23)).name == "evening" and by_clock(at(28, 2)).name == "evening"


def test_the_command_prints_lines_for_github_output(capsys) -> None:
    assert main(["--cron", "7 19 * * *", "--now", "2026-11-28T03:22:00+03:00"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert "name=evening" in out and "lead=2026-11-28" in out and "stale=false" in out
    assert "since=2026-11-27T18:45:00Z" in out
