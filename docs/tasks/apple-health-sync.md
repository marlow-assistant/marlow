# Apple Health sync: baseline health data from the phone

**Status: on hold (Mike, 2026-12-19).** Superseded for Garmin wearers by
`garmin-sync.md`. There the box pulls the same baseline, plus run detail,
straight from Garmin's Personal API, with no phone in the loop. This doc is
kept for a user without a Garmin (an Apple Watch wearer, say), and for
workouts logged only in other apps. It is not scheduled. If it is built, it
is the phone half only: the store, retention, MCP tools, freshness rule,
purpose and privacy are `garmin-sync.md`'s, and this sync feeds the same
store.

## Why

Mike and Taylor both wear Garmin watches. Marlow coaches their running from
screenshots, and the baseline (how they slept, resting heart rate, how much
they moved) never reaches it unless someone sends it. With the baseline on
the box, Marlow has it as context at the moments that matter.

**What it is for (Mike, 2026-12-19): context at key moments, not
move-nudges.** The watches already nag about moving; Marlow mustn't
duplicate that. The use is the weekly review and the training plan the user
sets up. The example: training for a marathon, the user asks for a weekly
training review and a daily "did you run yet?" check-in. Those combine the
weather tool (when is good to run this week?) with this data (the last runs,
whether training time is happening, the sleep and heart-rate trend). Both
are ordinary schedules calling ordinary tools, so this feature adds no
scheduling machinery. Fitness coaching is also a different register from
mail and calendar help, and the identity should say so.

**Persist first, surface second.** Build a store with a sound data set,
watch real data arrive, then decide how much to surface. The tools below are
the minimum surface; anything more waits for data.

**Why Apple Health and not Garmin directly** (as first decided,
2026-12-19). It was the official chain at a time when the only direct
routes to Garmin were unofficial libraries, which broke in March 2026.
Later the same day, the research found Garmin's own Personal API, and
Garmin wearers moved to `garmin-sync.md`. Health remains the route for
everyone else. Strava was ruled out the same day: it carries no sleep or
health data, and its API now sits behind a subscription.

## What Garmin actually writes to Health

From an inventory of Mike's Health export (2026-12-19; type names, sources
and counts only, no values), Garmin Connect writes:

- **Daily:** steps, walking/running distance, flights climbed, active and
  resting energy, resting heart rate, sleep (enough records per night to
  suggest stages; not confirmed).
- **All-day heart rate:** dense samples through the day and night.
- **Workouts:** type, start and duration, distance, energy, and metadata for
  average and maximum speed, elevation gained and lost, indoor or outdoor.

It does **not** write: cadence, stride length, ground contact time, vertical
oscillation, running power, splits, routes, HRV, VO2 max, training load,
training readiness or Body Battery. Heart rate *during* a workout isn't
stored with the workout, but it can be read from the all-day samples over
the workout's time window.

Strength workouts in the same export came from other apps (a gym-logging
app, Apple's Fitness app), which is why "any logged workout" is in scope and
not only Garmin's.

## Scope: the safe list

Read access is requested for exactly these types and nothing else. Apple's
permission sheet shows the user this list, so the list is also the promise.

| Health type | Sent as |
|---|---|
| Sleep analysis | per night: bedtime, wake time, minutes asleep, minutes per stage when present |
| Resting heart rate | daily value |
| Heart rate | hourly min / average / max |
| Steps | daily total, plus hourly totals |
| Flights climbed | daily total |
| Active energy, resting energy | daily totals |
| Workouts | type, source app name, start, duration, distance, energy, average and maximum speed, elevation, indoor flag, average and maximum heart rate (from the samples in its window) |

**Deliberately out:**
- **Reproductive and sexual health, by name:** menstrual flow, cycle
  tracking and symptoms, ovulation and basal body temperature, sexual
  activity, contraceptives, pregnancy, lactation and pregnancy tests. Health
  holds these for many women, and they are the most personal data on the
  phone. HealthKit grants read access one type at a time, so an app that
  never requests these types cannot read them, and the user sees exactly
  the "in" list on Apple's permission sheet (Taylor included).
- Weight and body composition, nutrition, mobility metrics (walking
  steadiness, asymmetry), mindfulness and mood, ECG, blood oxygen, blood
  pressure and glucose, medications, clinical records, and anything a future
  iOS adds.
- Widening the list is a new decision with its own `changes.json` entry,
  never a quiet addition. A test pins the requested type set to the table
  above, so a new type can't slip in.
- **Workout routes.** Not requested at all, so GPS traces never leave the
  phone. That also keeps every coordinate rule in CLAUDE.md out of play.
- Raw samples. The phone sends summaries; the box never holds second-by-second
  heart rate.

## How it works

### On the phone

- **Opt-in.** A Health section in Settings, off by default. Turning it on
  shows Apple's permission sheet. Turning it off stops sending; a separate
  "Delete health data from Marlow" control clears the box's store (both
  clients, below).
- **Statistics queries, not raw samples, for anything summed.** The export
  shows the iPhone and Garmin both writing steps, distance and energy for
  the same hours. HealthKit's statistics queries merge sources by the user's
  priority order in the Health app; summing raw samples would double-count.
- **Re-send a trailing window.** Garmin writes late: last night's sleep
  lands when the watch syncs, often after waking. Each sync sends the last 7
  days in full and the server replaces those days. No sync cursor to get
  wrong.
- **When it runs:** when the app comes to the foreground, and from
  HealthKit background delivery (an observer query on the safe types).
  **Health data is unreadable while the phone is locked**, so background
  wakes on a locked phone do nothing. In practice the sync follows the
  first unlock of the day. That is a device-only question; see "Still owed".
- The phone does the aggregation in the user's current timezone and labels
  each day with its local date. The server stores what it's sent.

### Wire

`POST /v1/health` with a device token: a list of day records (the table
above) for up to 7 local dates, plus workouts in that window. Validation is
strict and bounded (counts, ranges, string lengths, a type allowlist), and a
malformed day is dropped, not the whole batch. Sizes are small: a day is
well under 2 KB. Facts only: units are fixed (metres, kcal, bpm, minutes),
and all wording stays in the app and the model.

### On the box

- `server/health_store.py`: one JSON file per user under `data_dir`, keyed
  by local date, one writer behind a lock (the to-do store's shape).
- **Retention (Mike, 2026-12-19):** full daily detail for 90 days. Past
  that, days are folded into **monthly summaries** (averages for sleep,
  resting heart rate and steps; totals and counts for workouts by type), and
  the detail is deleted. The last 30 days matter most for coaching; the
  monthly tail keeps "this time last year" possible at a fraction of the
  size. No user-chosen retention for now; add one only if someone asks.
- **An MCP server, read-only,** on the `todos_mcp.py` pattern: a stdio relay
  to the internal API over the instance's socket, deciding nothing and
  touching no file. Two or three tools, e.g. `health_days(from, to)` and
  `workouts(from, to)`, returning the stored facts. The tool reports when
  sync is off or the newest data is stale ("last sync 2 days ago"), so
  Marlow never mistakes a missing day for a sedentary one.
- **Not in the morning brief yet (Mike, 2026-12-19).** Last night's sleep
  may not be on the box when the brief runs: Garmin syncs to Health late,
  and the phone can't read Health until it's unlocked. Marlow on the box can
  read the store at any time, cron included, but the store is only as fresh
  as the phone's last sync. Until real data shows when sleep actually
  arrives, the realistic use is the pattern over recent days, and the brief
  stays as it is. No new line in `turn_context` either.
- **Freshness is part of every answer.** Each tool result carries when the
  box last heard from the phone, so a "did you run yet?" check-in at 6pm can
  say "nothing since the 2pm sync" rather than "you haven't run".
- **A missing run is a question, not a verdict (Mike, 2026-12-19).** The
  shape he wants for that check-in: it doesn't look like you've done today's
  run (the one agreed from the weather and your schedule); if you have,
  sync Garmin and open Marlow on your phone so I can see it; if you haven't,
  what's stopping you? Go now. Marlow owns the uncertainty, tells the user
  how to fix a stale sync, and still coaches. That wording is the model's,
  steered by the identity and the check-in's own instructions; the tool
  only supplies the facts (newest workout, last sync time).

### Both clients

A web page cannot read Apple Health, and Android's Health Connect needs a
native app, so **the sync itself is iOS-only.** That is a stated exception
to "both clients", not a silent one. The web client still gets the parts
that don't need a phone: the Settings section shows whether health sync is
on, when the box last heard from it and from which device, and offers
"Delete health data from Marlow". An Android-only user sees "available from
the iPhone app". An Android sync through Health Connect would be its own
project, if someone asks.

## Privacy

This is the most sensitive data Marlow would hold. Once a tool returns it,
it is in the CLI's session history on the box like everything else Marlow
reads.
- It never leaves the box except as part of the model call, like the rest
  of the conversation. No export, no push payload containing it.
- The identity tells Marlow not to copy health figures into memory files
  unless the user asks (the same line as location).
- The store sits under `data_dir`, so it is in `SECRET_PATHS` already and
  hidden from the agent's own file tools; the MCP tool is the only read path.
  Confirm that when building.

## The same PR

- `identity/CLAUDE.md`: the health tools exist and what they cover; use
  them at key moments (reviews, training check-ins, when asked), never as a
  move reminder; the freshness rule; coaching is its own register; and the
  memory line.
- `changes.json`: new data Marlow stores (server and app parts).
- `docs/tasks/backlog.md`: this line goes when it ships.

## Decided (Mike, 2026-12-19)

- **Retention:** 90 days of detail, then monthly summaries (above). No user
  option yet.
- **Hourly heart rate:** kept.
- **Morning brief:** not until real data has been seen arriving.
- **Nudges:** no move reminders and no new scheduling machinery. Health data
  is context for reviews and check-ins the user sets up.

## Still owed (device-only)

None of this can be shown in the simulator. Observe on Mike's phone, and
record what was never seen:
- Background delivery on a locked phone does nothing, and the first unlock
  after waking syncs last night's sleep. **How late does Garmin's sleep
  land on the box?** This decides whether sleep ever goes into the brief.
- After a run, how long until it is on the box, with and without opening
  the Marlow app? This decides how useful a "did you run yet?" check-in is.
- Garmin and the iPhone both writing steps: the daily total matches the
  Health app's own figure (the merge works).
- Revoking access in the Health app is noticed and shown in Settings.
