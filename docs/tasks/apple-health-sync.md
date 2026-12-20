# Apple Health sync: baseline health data from the phone

**Status: not started (Mike, 2026-12-19).** Direction picked: the iOS app
reads a fixed list of "safe" metrics from Apple Health, sends daily
summaries to the box, and Marlow reads them through a small MCP server. The
open questions below are Mike's. The run-level detail Health doesn't carry
is a separate investigation: `garmin-sync-investigation.md`.

## Why

Mike and Taylor both wear Garmin watches. Marlow coaches their running from
screenshots, and the baseline (how they slept, resting heart rate, how much
they moved) never reaches it unless someone sends it. With the baseline on
the box, Marlow can give a general nudge ("two quiet days and a short night;
a walk at lunch?") and mention last night's sleep in the morning brief.

**Why Apple Health and not Garmin directly.** It is the official chain:
Garmin Connect writes to Health, and Marlow reads from Health. No Garmin
credential, no unofficial library, nothing that breaks when Garmin changes
its sign-in (which it did in March 2026, see the Garmin doc). The cost is
detail: Health has none of Garmin's own metrics. Mike accepted that for the
baseline (2026-12-19). Strava was ruled out the same day: it carries no sleep
or health data, and its API now sits behind a subscription.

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
  Retention is an open question below.
- **An MCP server, read-only,** on the `todos_mcp.py` pattern: a stdio relay
  to the internal API over the instance's socket, deciding nothing and
  touching no file. Two or three tools, e.g. `health_days(from, to)` and
  `workouts(from, to)`, returning the stored facts. The tool reports when
  sync is off or the newest data is stale ("last sync 2 days ago"), so
  Marlow never mistakes a missing day for a sedentary one.
- **The morning brief** gets sleep by calling the tool, steered by the
  brief's own instructions (`morning.md` on the box), not by a new line in
  `turn_context`. A per-turn context line would cost tokens on every turn
  for a fact that matters once a day, and invite Marlow to remark on it. If
  calling the tool proves unreliable in the brief, a context line limited to
  the morning job is the fallback.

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

- `identity/CLAUDE.md`: the health tools exist, what they cover, the
  staleness rule, the "nudge, don't nag" tone, and the memory line.
- `changes.json`: new data Marlow stores (server and app parts).
- `docs/tasks/backlog.md`: this line goes when it ships.

## Open questions (Mike)

1. **Retention on the box.** 90 days is enough for trends and nudges; a year
   would let Marlow compare seasons. Proposal: 90 days.
2. **Nudges: reactive only, or scheduled?** Proposal: no new machinery.
   Marlow uses the data when it's already talking (the brief, check-ins, a
   question). A dedicated "you've been still" job is a later decision once
   the data has proved useful.
3. **Hourly heart rate** is the bulkiest field. Is it useful, or is resting
   heart rate plus workout averages enough? Proposal: keep it; it's the
   signal for "a stressful day" and costs little.

## Still owed (device-only)

None of this can be shown in the simulator. Observe on Mike's phone, and
record what was never seen:
- Background delivery on a locked phone does nothing, and the first unlock
  after waking syncs last night's sleep. How late does Garmin's sleep land?
- Garmin and the iPhone both writing steps: the daily total matches the
  Health app's own figure (the merge works).
- Revoking access in the Health app is noticed and shown in Settings.
