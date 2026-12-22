# Task — check-ins that ride a warm cache

**Status: PARKED (Mike, 2026-12-21).** The replay says it works, for about
5-8% of usage. Build it if usage starts getting close to a plan limit.

## Why

The CLI's prompt cache lasts an hour (`idle-compaction.md`, "On the idle
window"). A turn after a longer gap re-writes the whole conversation.
Check-ins run at fixed times, usually hours after the last turn, so they
mostly pay for that and little else. On Mike's instance, 2026-11-21 to 12-21,
at estimated API prices:

- the check-in was the largest single item: 93 runs, 27% of usage (all chat
  together was 24%);
- about 94% of a check-in's cost was re-writing the conversation;
- `consolidate` does far more work for about half the price per run, because
  `ideas` has warmed the cache 30 minutes earlier.

Mike's idea: let one or two check-ins a day run just before the cache would
go cold, instead of at a fixed time.

## What the replay showed

The same month, with the check-ins at 11:30, 15:30 and 19:30, and one evening
job moved to within an hour of the last check-in (that move needs no code and
saved about 6% by itself; the numbers below are on top of it).

- **First two check-ins flexible: 5-8% of total usage.** 53 of about 62 found
  a warm cache. The top of the range needs a morning window that opens at
  08:45, too soon after the morning brief to find much new.
- **They nearly pay for themselves.** A warm check-in keeps the cache alive
  another hour, so the next turn is more often warm too. The replay had
  slightly fewer cold turns than the same month with no check-ins.
- **Making the evening one flexible as well saved no more**, because the
  evening job then lost its warm cache.

Rough: it counts cold turns from recorded gaps and sizes. The script was not
kept. **These numbers fit one set of settings only**: a 07:30-22:00 day with
check-ins every 4 hours, and Mike's own jobs around them. Another interval
would save a different amount, so replay it for that user before quoting one.

## Shape

- **The windows come from the user's settings** (Mike, 2026-12-21), never from
  fixed clock times. `schedules.checkin_crons` already turns "Your day" and
  "every N hours" into times. Each flexible check-in gets a window around its
  time, 3/8 of the interval either side and at most 90 minutes:

  | every | window around each time | least time between two check-ins |
  |---|---|---|
  | off | no check-ins, no windows | |
  | 1 h | ±22 min | 16 min |
  | 2 h | ±45 min | 30 min |
  | 3 h | ±67 min | 46 min |
  | 4 h | ±90 min | 60 min |
  | 5 h | ±90 min | 2 h |
  | 6 h | ±90 min | 3 h |

  The windows never overlap, so the number of check-ins a day stays what the
  user chose. A settings change recomputes them, as it re-renders the crontab
  today. The 3/8 is a starting point, not a measurement.
- Inside the window it runs **about 45 minutes after the last turn of any
  kind**, if nothing has run since.
- **If no chance comes, it runs when the window closes.** A check-in is never
  skipped to save usage.
- The last check-in of the day stays at a fixed time. That was measured only on
  Mike's schedule, where another job follows it within the hour; re-check it
  for a user without one, and where the day holds a single check-in.

## Watch for

- **Idle compaction starts at 50 minutes** and its clock counts chat turns
  only, so a check-in at 45 does not hold it off: a conversation over the
  threshold would be compacted minutes after the check-in warmed it. Decide
  whether a check-in should reset that clock.
- Crontab lines can't express "45 minutes after the last turn". This needs a
  watcher in the server, like `idle_compaction.py`, and it must survive a
  restart without running a check-in twice or losing one.
- Windows follow the user's time zone, as the fixed times do.
- Settings and `identity/CLAUDE.md` describe fixed check-in times. Both
  clients and the identity need new wording, and it gets a `changes.json`
  entry.
- The one-hour cache is the CLI's choice. Re-measure it before building.
