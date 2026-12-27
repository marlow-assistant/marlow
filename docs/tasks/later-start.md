# Task — a later start on weekends and holidays

**Status (2026-12-27): built on the server and both clients. On Mike's box and
phone since 2026-12-26. On Sunday 2026-12-27 cron held the 7:30 briefing and an
8:00 job there, and each ran once from 9:00. No weekday holiday has run on it
yet.** Mike's idea, on Boxing Day: the briefing comes at 7:30 even
when nobody is getting up.

## What it does

Settings > Your day > **Weekends and holidays**: a switch, a time ("Not
before"), a region, and **Include optional holidays**. Off by default.

On those days:

- Recurring jobs due between 04:00 and that time run at that time instead, a
  minute apart, in their usual order.
- A check-in before it is skipped; the next one covers it.
- These keep their own time: reminders (`notify`), one-offs, entries set only
  for a Saturday or Sunday, and the overnight upkeep. Their time was chosen, or
  nobody sees it.

Per-day schedules were considered and left out: "Saturdays at 10" is something
to ask Marlow for. So are days off work, which would need their own list.

## Why it isn't a second "day starts"

"Your day" deliberately doesn't move the briefing: that entry is the user's and
Marlow's (`default-infrastructure.md`, tier 3). A weekend start beside the
weekday one would look right in Settings and leave the briefing at 7:30.
Holding early jobs works for every job without editing the user's file.

## How a job waits

Cron can't say "unless it's a holiday". So an early job gets two crontab lines,
its own time marked `--early` and the later one marked `--late`, and the server
decides which runs when each fires (`schedules.py`, "the later start";
`app.cron_message`). The other answers `skipped`. Rendering today's crontab
from today's date was the alternative; it would be wrong whenever nothing had
re-rendered it since yesterday, and the cron entrypoint also renders, on the
system Python, without the holidays package.

The early run asks the settings. The late run doesn't ask again: it runs only a
job whose early run was held today (`server/held_jobs.py`, a file, since an
update can restart the server in between). So turning this on after the
briefing came doesn't send it twice, and changing the region while one waits
doesn't lose it. Turning the later start off, or moving it to a time already
past, while a job waits does skip that job for the day: its late line is gone.
Accepted; it takes a change in that one window.

The date is the schedule store's zone's. An entry that fires again within an
hour of the later start gets no catch-up.

## Which days count

The `holidays` Python package (MIT), worked out offline, so nothing about the
user leaves the box. Regions: Canada's provinces and territories, US states and
territories, and the UK's four nations. The time zone gives a country at best,
so the region is asked for, never guessed; without one, only weekends count.

**Optional is opt-in** (Mike, 2026-12-26: he wants it, others might not). It
means something different in each country:

| | Always counts | Optional adds |
|---|---|---|
| Canada | the province's statutory holidays | its optional ones: in Alberta, Boxing Day, Easter Monday, Heritage Day, Truth and Reconciliation |
| US | federal holidays the state also keeps | the state's own, and federal ones it doesn't keep |
| UK | bank holidays | nothing, so no switch |

The US base is not the package's state list: that has every day a state marks
(Susan B. Anthony Day, Lyndon Baines Johnson Day), far more than people get off.

The hint under the switch names the days, and they come from the box, from the
same data that decides (`GET /v1/holidays`). So it can't promise a day that
doesn't count. A link goes to Wikipedia's page for Canada and the US, and
to gov.uk for the UK.

## Still open

- Run on Mike's box over a weekend and a holiday: the briefing arrives once, at
  the later time.
- The dates are the package's. `update.sh` runs `pip install` without
  `--upgrade`, so a box keeps the version it first got, and a one-off holiday
  announced later (a coronation) is missed. Accepted: the cost is one briefing
  at the usual time.
