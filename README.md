# Power_Outage_Alerts

A Telegram bot that tells you twice a day whether Kenya Power (KPLC) has a planned power
interruption for your areas: at 07:00 for today, at 22:00 for tomorrow, and what else the published
schedule holds for them.

It reads KPLC's own notices: the weekly **Power Maintenance Notice** and any **Special Power Supply
Interruption Notice** on [kplc.co.ke/customer-support](https://www.kplc.co.ke/customer-support#powerschedule).
They are text PDFs, so there is no browser, no X/Twitter login and no OCR. It runs free on GitHub
Actions (standard runners cost nothing in a public repository); nothing runs on your own machine.

## What a report looks like

> ⚡ **KPLC planned outages** · Wed 21 Oct
>
> ⚠️ **Tomorrow, Thu 22 Oct**
> • **PART OF SPRING VALLEY**, 9.00 A.M. – 5.00 P.M. (names Spring Valley)
>   *Peponi Rd, Eldama Park, Peponi Gardens, Part of Spring Valley Rd & adjacent customers.*
>
> Nothing else listed for your areas through Sat 24 Oct.
>
> Read: Power Maintenance Notice - 15.10.2026, …

Then, silently, a picture of each block that names your areas, cut from KPLC's own PDF, with
the names marked: yellow where KPLC spelt it as you did, orange where it wrote a variant the
matcher allowed. Each caption gives the day, the area, the time, and the notice and page it came
from.

It sends an all-clear only when it has read every recent notice and the published schedule
reaches the day it leads with. Otherwise it says why: the site was down, a notice wouldn't read, or this week's
notice isn't out yet. If an area is named but its date is mistyped beyond repair, it still tells
you and links the notice.

## How it matches

KPLC spells places several ways (one notice heads a block "ARGWINGS KODHEK" and lists "Part of
Arwings Kodhek"). Each area takes aliases, words are compared ignoring case, accents, punctuation and
spaces, and names of 9 letters or more may differ by a letter (two from 14). Shorter names must
match exactly, so "Ruaka" never meets "Ruiru". A month KPLC mistyped
("Saturday 14.14.2026") is recovered from the weekday and the notice's own date.

## Setup

1. **Make the bot.** In Telegram, open [@BotFather](https://t.me/BotFather), send `/newbot`, and
   follow it. Keep the token it gives you. Then open your new bot and send it `/start` (a bot can't
   message you first).
2. **Add three repository secrets** (Settings → Secrets and variables → Actions → New repository
   secret):
   - `TELEGRAM_BOT_TOKEN`: the token from BotFather.
   - `TELEGRAM_CHAT_ID`: your Telegram user id for a private chat, or a group's id.
   - `OUTAGE_AREAS`: your areas, `;` between areas and `|` between spellings of one area, the
     first spelling the name it reports, e.g.
     `Kahawa West; Spring Valley|Springvalley; Two Rivers|2 Rivers`. List the spellings KPLC
     uses; the matcher also allows a letter of difference on names of 9 letters or more.
     Prefer the specific name over a common word: a bare town name can be several places. A
     short name can be held to the counties it counts in with `@`, e.g.
     `Kenyatta University|KU @ Nairobi, Kiambu`, so "KU Kitui Campus" is not taken for it.
     They stay secret: the public logs show only how many notices were read.
3. **Try it**: Actions → *Daily outage report* → *Run workflow*. A manual run always sends.

It then reports at 07:00 Nairobi time (leading with today) and 22:00 (leading with tomorrow). A
failed run (Telegram refused, or KPLC unreachable) turns red, and GitHub emails you.

**On time.** GitHub starts scheduled runs late, at times by hours (this repository's 19:17 runs began
after 03:00). So the schedule (07:07 and 22:07) is the backup, and any always-on machine with
[gh](https://cli.github.com) signed in can start each report on time, e.g. from its crontab:

```cron
0 7 * * *  gh workflow run daily.yml -R <you>/Power_Outage_Alerts -f slot=morning
0 22 * * * gh workflow run daily.yml -R <you>/Power_Outage_Alerts -f slot=evening
```

Each report goes once, whichever run gets there first; a run that starts after the next report is
due sends nothing. A manual run with no slot always sends.

## Run it locally

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m outage_alerts --dry-run --areas "Kahawa West; Spring Valley"
.venv/bin/python -m outage_alerts --dry-run --areas "Kahawa West" --today 2026-11-26
.venv/bin/python -m outage_alerts --dry-run --areas "Kahawa West" --lead 2026-11-26   # the morning report
.venv/bin/python -m outage_alerts.slot   # which report the clock is in
.venv/bin/python -m outage_alerts --dry-run --areas "Kahawa West" --pictures out/   # the pictures too
.venv/bin/python -m pytest -q
```

## Limits

- Planned interruptions only: faults and emergency outages are never announced ahead.
- It reads what KPLC publishes on its site. A notice posted only on X is missed.
- GitHub can start a scheduled run late or skip one at busy times. Without a machine starting the
  reports, a report can come hours late, or not at all when the next one is already due.

The first version (Selenium, an X cookie and Tesseract OCR) lives in this repository's history,
commit `f00be69`.
