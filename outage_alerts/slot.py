"""Which report a run is for: the morning one (07:00 Nairobi, today first) or the evening one (22:00,
tomorrow first), when it fell due, and when the next one takes over.

GitHub starts scheduled runs late, sometimes by hours, so a run works out its slot from the clock
rather than trusting its start time: a run that starts after the next slot has fallen due is stale
and sends nothing, since the next report says everything it would.

    python -m outage_alerts.slot --cron "7 4 * * *"   # the slot a scheduled run was meant for
    python -m outage_alerts.slot --name morning       # the latest morning slot
    python -m outage_alerts.slot                      # the slot the clock is in now

Each prints name=, due=, until=, since=, lead= and stale= lines (for $GITHUB_OUTPUT); since= is the
UTC time from which a run counts as this slot's (its due time, less the early grace).
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

NAIROBI = ZoneInfo("Africa/Nairobi")
SLOTS = {"morning": time(7, 0), "evening": time(22, 0)}
# The UTC hour of each slot's cron line in .github/workflows/daily.yml.
CRON_HOURS = {4: "morning", 19: "evening"}
# A run a little before its slot (a fast clock, an early cron) still counts for that slot.
EARLY = timedelta(minutes=15)


@dataclass(frozen=True)
class Slot:
    name: str
    due: datetime  # when this report fell due (Nairobi)
    until: datetime  # when the next report falls due

    @property
    def lead(self) -> date:
        """The day the report leads with: today in the morning, tomorrow in the evening."""
        return self.due.date() + timedelta(days=0 if self.name == "morning" else 1)

    @property
    def since(self) -> datetime:
        """From when a run counts as this slot's (UTC): its due time, less the early grace."""
        return (self.due - EARLY).astimezone(UTC)

    def stale(self, now: datetime) -> bool:
        return now >= self.until


def _due_times(start: date) -> list[datetime]:
    """Every slot's due time from `start` over the next three days, in order."""
    return sorted(
        datetime.combine(start + timedelta(days=k), at, NAIROBI) for k in range(3) for at in SLOTS.values()
    )


def latest(name: str, now: datetime) -> Slot:
    """The latest `name` slot due at or before `now` (allowing EARLY)."""
    now = now.astimezone(NAIROBI)
    due = datetime.combine(now.date(), SLOTS[name], NAIROBI)
    if due > now + EARLY:
        due -= timedelta(days=1)
    until = next(t for t in _due_times(due.date()) if t > due)
    return Slot(name, due, until)


def by_clock(now: datetime) -> Slot:
    """The slot the clock is in: whichever report fell due last."""
    candidates = [latest(name, now) for name in SLOTS]
    return max(candidates, key=lambda slot: slot.due)


def from_cron(cron: str) -> str:
    """The slot a cron line stands for, by its hour field (UTC)."""
    fields = cron.split()
    if len(fields) != 5 or not fields[1].isdigit() or int(fields[1]) not in CRON_HOURS:
        raise ValueError(f"not one of the report's cron lines: {cron!r}")
    return CRON_HOURS[int(fields[1])]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--cron", help="the cron line that started this run")
    group.add_argument("--name", choices=sorted(SLOTS), help="the slot asked for")
    parser.add_argument("--now", type=datetime.fromisoformat, help="pretend it is this time")
    args = parser.parse_args(argv)
    now = (args.now or datetime.now(NAIROBI)).astimezone(NAIROBI)
    if args.cron:
        slot = latest(from_cron(args.cron), now)
    elif args.name:
        slot = latest(args.name, now)
    else:
        slot = by_clock(now)
    print(f"name={slot.name}")
    print(f"due={slot.due.isoformat()}")
    print(f"until={slot.until.isoformat()}")
    print(f"since={slot.since:%Y-%m-%dT%H:%M:%SZ}")
    print(f"lead={slot.lead.isoformat()}")
    print(f"stale={'true' if slot.stale(now) else 'false'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
