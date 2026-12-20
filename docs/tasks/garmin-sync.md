# Garmin sync: runs, sleep and heart rate from Garmin's Personal API

**Status: shipped 2026-12-20, server and both clients; live on Mike's
box. Taylor's box is next (Rollout, below); Fitbod alongside it is
`fitbod.md`.** The box
pulls each user's own Garmin data with a Garmin Personal API key, keeps a
fixed "safe" set of it, and Marlow reads it through a small read-only MCP
server. This replaces Apple Health as the route for Garmin wearers.
`apple-health-sync.md` is on hold, kept for users without a Garmin. The
investigation that got here (2026-12-19) is recorded at the end: the
research, the probe on Mike's account, and the sources.

## Why

Mike and Taylor both wear Garmin watches. Marlow coaches their running from
screenshots of Garmin Connect, and the detail in them has been useful. The
baseline (sleep, resting heart rate, how much they moved) never reaches
Marlow unless someone sends it.

**What it is for (Mike, 2026-12-19): context at key moments, not
move-nudges.** The watches already nag about moving, and Marlow mustn't
duplicate that. The use is the weekly review and the training plan the user
sets up. The example: training for a marathon, the user asks for a weekly
training review and a daily "did you run yet?" check-in. Those combine the
weather tool (when is good to run this week?) with this data: the last
runs, their pace, cadence and stride, whether training time is happening,
and the sleep and heart-rate trend. Both are ordinary schedules calling
ordinary tools, so this feature adds no scheduling machinery for the
agent. Fitness coaching is also a different register from mail and
calendar help, and the identity should say so.

**Persist first, surface second.** Build a store with a sound data set,
watch real data arrive, then decide how much to surface. The tools below
are the minimum surface. Anything more waits for data.

**Why Garmin directly, and not Apple Health.** Garmin opened a free,
self-serve Personal API on 2026-10-21. The box pulls the data itself, so
none of Health's phone-side limits apply: Health is unreadable while the
phone is locked, the sync can only run in the iPhone app, and the phone's
and the watch's steps have to be merged. It also carries what Health never
gets: cadence, stride length, power, splits, HRV and VO2 max. It is
official: a key the user makes and can delete, no password, no sign-in
automation. Its costs are a key to renew at least yearly and a
personal-use-only licence (below). For a user without a Garmin, Apple
Health remains the plan.

## What Garmin gives (probe on Mike's account, 2026-12-19)

Shapes only, no values:
- **Activities.** About 90 summary fields each:
  - average and max HR, cadence, **average stride length**, power;
  - HR and power time in zones, split summaries;
  - training effect and load, VO2 max.

  They also carry start and end coordinates, a location name, the owner's
  full name and profile-image URLs. The whole history came back in one
  request, back to March 2025, probably when the watch was bought.
- **The original FIT file.** Identical to the website's "Export Original"
  (not stripped). Per second: HR, cadence, power, speed, altitude, GPS.
  Mike runs watch-only, so ground contact time and vertical oscillation
  are empty. That's fine (Mike, 2026-12-19): **stride length and cadence**
  are what matter.
- **Sleep:** stages in seconds, score, respiration, sleep stress.
- **HRV:** a nightly summary and readings.
- **All-day HR:** samples, resting HR, and the 7-day resting average.
- **A daily summary** (inner shape still to read at build time).
- **VO2 max,** daily per sport.
- **One key reads everything,** nutrition included. Its scopes are
  `CONNECT_READ` plus Personal API fitness, nutrition, user and wellness
  read, and there is no narrower key. So the allowlist below is ours to
  enforce.

## Scope: the safe list

The box calls exactly these endpoints and keeps exactly these fields. A
test pins the endpoint set, so nothing can slip in. Widening the list is a
new decision with its own `changes.json` entry.

| Source | Kept |
|---|---|
| Activity list | per activity: type, start (local), **where: the start point rounded to 1 decimal (~10 km, as the phone's location is kept on disk, `server/location.py`) and the place name Garmin gives**, duration and moving time, distance, average and max HR, average and max cadence, average stride length, average speed, elevation gain and loss, average power, time in HR zones, training effect, calories |
| Original FIT file | per lap: duration, distance, pace, average HR, cadence, stride length where present, power. The file itself is parsed on arrival and not kept. |
| Sleep | per night: bedtime, wake time, minutes asleep, minutes per stage, sleep score |
| Daily summary: stress | daily average and max, minutes at rest / low / medium / high |
| Daily summary: Body Battery | daily high and low, charged and drained |
| HRV | nightly summary value and status |
| All-day heart rate | resting HR; hourly min / average / max |
| Daily summary | steps, floors, active and resting calories, intensity minutes, resting HR |
| VO2 max | daily running value |

**Deliberately out:**
- **Precise location and routes (Mike, 2026-12-19).** Marlow keeps where
  an activity happened at town level, never the route. The start point is
  rounded on arrival, the end point is dropped, and the GPS track goes with
  the FIT file, which is discarded once its laps are read. Garmin's own
  privacy zone (no logging near home) is a second layer, not this one. A
  test pins the rounding.
- **Identity fields:** the owner's name, display name, profile-image URLs.
- **Women's health:** Garmin's menstrual-cycle endpoints are never called.
  The same goes for anything reproductive or sexual that Garmin adds, by
  the reasoning in `apple-health-sync.md`: it is the most personal data on
  the account.
- Weight and body composition, food and hydration logs, SpO2, fitness age,
  profile settings.
- Per-second samples. The box keeps summaries and laps, never
  second-by-second heart rate.

## How it works

### The key

- **One key per person, made by that person** in Garmin Connect web →
  Settings → Personal API token. The terms are shown at creation. The
  expiry is the user's choice, from 30 days up to a year. The key reads
  only its maker's account, which is also the only use the Personal tier
  allows.
- **Held by the server process, never the agent,** in the shape of the mail
  passwords (`server/mail.py`). It lives in the data dir
  (`garmin_key.json`, 0600), which is in `SECRET_PATHS`, so no turn can
  read it. It is added from the instance user's shell:
  - `python -m server.garmin add` asks at a hidden prompt, checks the key
    with Garmin, and saves it only if Garmin accepts it;
  - `check` makes one cheap call;
  - `remove` deletes the key;
  - `shapes` prints the keys of each answer, never values, for reading
    Garmin's shapes when one changes;
  - `probe` (2026-12-20) asks a few endpoints off the safe list (training
    readiness and status, an activity's own summary, overnight SpO2) and
    prints field names only, storing nothing: what this watch offers,
    before deciding to fetch it. Those paths sit on a separate probe-only
    list the sync can't use. A 429 from any by-hand command pauses the
    sync until midnight, as one from the sync does.
  - `backfill YYYY-MM-DD` is the paced first fill (below). `backfill` with
    no date refills the last 90 days' daily summaries, HRV and VO2 max only
    (about 20 calls): heart rate and sleep already stored aren't asked
    again, and the activity history isn't walked. It's for after a fix to
    how a day is read.

  A key on the command line is refused: Garmin's own README warns a key
  there shows up in shell history and the process list.
- **Token:** traded from the key, it lasts 24 hours and is cached in memory.
  That makes one exchange a day.
- **A 401 means the key is dead.** Sync stops, the status says so, and the
  tool tells Marlow, so it can tell the user to make a new key (Garmin also
  emails a week before expiry). The sync never retries a 401.
- **Entering the key from the app:** not in the first build. It would send
  a credential through the API to be stored. The key is read-only and
  revocable, which lowers the bar, but that is a decision for when a
  second user needs it. Until then the deployer adds it (Mike deploys
  boxes).

### The sync

A scheduled server job, not an agent tool and not a turn. Same process
as the schedules (`server/schedules.py`).

- **When: every half hour, inside the user's "Your day" window,** the
  existing day start and end preference (`server/preferences.py`).
  Nothing overnight. Hourly at first (Mike, 2026-12-19); half-hourly from
  2026-12-20 (Mike), after the first backfill made ~200 calls in 7 minutes
  with no 429. A quiet day at that rate is ~100–150 calls, spread out.
- **And once before a briefing** (the morning and week-ahead jobs), if the
  last check is over half an hour old, even before "Your day" starts: on
  2026-12-20 the 7:30 brief ran five seconds before the day's first check
  and went without the night's sleep. Every other stop holds (a dead key,
  a 429 pause, a backfill running). The brief waits 15 s at most; a slow
  Garmin finishes in the background. The log says `garmin: night of
  <date> stored` when a night lands, by date only, so its arrival time is
  on record.
- **A quiet check is one call:** the activity list since the newest
  activity seen. A new activity adds one file download and lap parsing.
- **Wellness once per day, once it has landed:**
  - last night's sleep, on each check until it has landed;
  - for a finished day, on the first check of the next day: the daily
    summary, HRV and VO2 max as range calls, plus that day's all-day HR,
    and its sleep if still missing.

  Today's own steps and stress are not fetched until tomorrow morning.
  That's simpler and sparing; revisit if a check-in wants the day so far.
- **Laps only for runs, and only recent ones:** a new running activity
  within the 90-day window gets its file downloaded once. Other types keep
  the summary alone.
- **Freshness is bounded by the watch.** Nothing reaches Garmin until the
  watch syncs to the phone's Garmin Connect app. Polling faster than that
  buys nothing.
- **Rate budget.** Garmin's terms reserve the right to rate-limit, so be
  sparse:
  - ask only for days not yet fetched;
  - download each activity's file once;
  - on a 429, stop for the day and say so in the status;
  - never retry in a loop.
- **Backfill** is one deliberate run, started by hand with
  `python -m server.garmin backfill 2025-03-30`, not part of the routine
  sync. It pages through the activity history and fills 90 days of
  wellness, one call every three seconds (two drew no 429 over ~200 calls,
  2026-12-20; Garmin publishes no limit, so Mike asked for half as slow
  again). While it runs, both apps' Settings say "Syncing older data…".
  Activities older than 90 days fold
  straight into the monthly summaries. Wellness older than 90 days is not
  backfilled: its depth is unknown (one night a year back came back nearly
  empty), and the monthly tail then builds up going forward.
- **Budget per pass:** 40 calls. A pass that hits it stops, and the next
  one carries on from where it got to, never asking for a day twice.
- **TLS 1.3.** Garmin's host accepts nothing older. A test pins the client
  context.
- **Egress:** `personal.connectapi.garmin.com` is on the egress allowlist
  (`boundaries.EGRESS_ALLOWLIST`), ready for enforcement. It is the
  server's own traffic, not the agent's.
- **Where:** `server/garmin_sync.py`. A loop in the server process, like the
  to-do reminders, ticks every 5 minutes. A new key clears a rejected
  key's stop.

### The store

- `server/garmin_store.py`: one JSON file per user under `data_dir`
  (`garmin.json`, 0600), keyed by local date, plus activities by Garmin's
  id. Locked per process and with an flock on a sidecar file, because the
  server's loop and a shell `backfill` are two processes on one file. Named for its data, not its source: if Apple
  Health is ever built, it feeds this same store's day and workout
  records, not a second one. Rename to `health_store.py` then if it helps.
- **Retention (Mike, 2026-12-19):** full daily detail for 90 days. Past
  that, days are folded into **monthly summaries**, and the detail is
  deleted:
  - averages for sleep, resting HR, HRV, steps, stress, Body Battery high
    and VO2 max (to a tenth: it is a long trend, Mike, 2026-12-20);
  - totals, counts and average pace, cadence and stride for workouts, by
    type.

  The last 30 days matter most for coaching, and the monthly tail keeps
  "this time last year" possible at a fraction of the size. No
  user-chosen retention for now. Add one only if someone asks.

### The MCP server, read-only

On the `todos_mcp.py` pattern: a stdio relay to the internal API over the
instance's socket, deciding nothing and touching no file
(`server/garmin_mcp.py`, answered by `server/garmin_tools.py`). Three tools:
- `garmin_days(from, to)`, by default the last 7 days;
- `garmin_activities(from, to, type)`, laps included, by default the
  last 14 days;
- `garmin_months(from, to)`.

They return the stored facts as JSON with fixed units (metres, seconds,
bpm, steps per minute), at most 92 days at a time. All three are a standing
grant (`boundaries.VETTED_PATHLESS_TOOLS` and `marlow-settings.json`),
because the check-ins they exist for are scheduled turns.

- **Freshness is part of every answer.** Each result carries when the box
  last checked Garmin, the newest activity's time, and whether the key is
  working. So a 6pm "did you run yet?" can say "nothing since the 5pm
  check", not "you haven't run", and Marlow never mistakes a missing day
  for a sedentary one.
- **A missing run is a question, not a verdict (Mike, 2026-12-19).** The
  shape he wants for that check-in:
  - it doesn't look like you've done today's run (the one agreed from the
    weather and your schedule);
  - if you have, sync your watch to the Garmin app so I can see it;
  - if you haven't, what's stopping you? Go now.

  Marlow owns the uncertainty, tells the user how to fix a stale sync,
  and still coaches. That wording is the model's, steered by the identity
  and the check-in's own instructions. The tool only supplies the facts.
- **Not in the morning brief yet (Mike, 2026-12-19).** Wait until real data
  shows when sleep actually lands. With the box pulling, sleep arrives as
  soon as the watch has synced after waking, which may well be before the
  brief, but that's to be seen. No new line in `turn_context` either.

### Both clients

The sync runs on the box, so the "both clients" rule holds without an
exception. Each client's Settings gets a Garmin section showing:
- whether a key is set, and if it's working;
- the last check and the newest activity;
- any 429 pause;
- "Turn off and delete Garmin data" (`DELETE /v1/garmin`), which clears
  the store **and removes the key**, so the sync stops rather than
  refilling at the next check. Adding Garmin again is done on the box.

The status is `GET /v1/garmin`.

Wording lives in the apps: the server sends facts. Key entry stays on the
box for now (above).

## Privacy

This is the most sensitive data Marlow would hold. Once a tool returns it,
it is in the CLI's session history on the box like everything else Marlow
reads.
- It never leaves the box except as part of the model call, like the rest
  of the conversation. No export, and no push payload containing it.
- Garmin's Personal API FAQ makes the user responsible for how a third
  party, such as an AI service, processes the data. The FAQ does not
  forbid it, and use must stay personal and non-commercial. Marlow fits
  that: one self-hosted instance per person, reading its own user's
  account. A hosted Marlow serving others would not fit, and would need
  Garmin's business tier and its AI clauses.
- The identity tells Marlow not to copy health figures into memory files
  unless the user asks (the same line as location).
- The store and key sit under `data_dir`, so both are already in
  `SECRET_PATHS` and hidden from the agent's own file tools. The MCP tool
  is the only read path. Confirm that when building.

## The same PR

- `identity/CLAUDE.md`:
  - the Garmin tools exist, and what they cover;
  - use them at key moments (reviews, training check-ins, when asked),
    never as a move reminder;
  - the freshness rule, and what to tell the user when the key is dead;
  - coaching is its own register;
  - Garmin's scores (sleep score, Body Battery, stress) are its estimates,
    not facts. Prefer the measured numbers (hours slept, resting HR, HRV)
    and the trend over Garmin's verdict on a single night;
  - the memory line.
- `changes.json`: new data Marlow fetches and stores (server and app parts).
- `docs/tasks/backlog.md`: this line goes when it ships.

## Decided (Mike, 2026-12-19)

- **Garmin over Apple Health** for Garmin wearers; Health is on hold.
- **Retention:** 90 days of detail, then monthly summaries. No user option
  yet.
- **Hourly heart rate:** kept.
- **Run detail:** watch-only is fine; stride length and cadence matter.
- **Location:** town level is useful and safe to keep: the start point is
  rounded like the phone's location on disk, and the place name is kept.
  No routes, for now.
- **Stress and Body Battery: in,** to see what the records show before
  deciding against them. Body Battery may be useful to a coach. The
  evidence, as found 2026-12-19: Body Battery is Firstbeat's proprietary
  composite of HRV, stress and activity. No independent validation of the
  score turned up, only Garmin's and Firstbeat's own papers. A 2025
  peer-reviewed study (Physiological Reports, 13 adults, 536 nights, a
  Fenix 6) found Garmin's overnight HRV agreed with ECG only moderately
  (concordance 0.87, about 10% mean error), behind some other wearables.
  So it's a trend signal, not a measurement.
- **Sleep scores are low-trust (Mike, 2026-12-19):** they nearly always
  call the night bad. Keep the durations and stages, and keep the score
  for now, but Marlow leans on durations and trends, not the verdict.
- **Sync:** every half hour within "Your day", nothing overnight, plus one
  check just before a briefing.
- **Morning brief:** not until real data has been seen arriving.
- **Nudges:** no move reminders and no new scheduling machinery. This data
  is context for reviews and check-ins the user sets up.

## Trial on Mike's box (done, 2026-12-20)

On a box, every command here runs as the instance's user from the
software checkout, with the server's venv:
`cd ~/marlow-server && ~/.venvs/marlow-server/bin/python -m server.garmin …`
(plain `python` isn't there, and `server` only imports from that folder).

1. Deploy the branch, then run
   `python -m server.garmin add` (a new key; the probe's 30-day key works
   if it's still alive).
2. Run `python -m server.garmin shapes` and paste the output. It shows
   keys, never values. Check the field names the store reads from the
   daily summary (`totalSteps`, `averageStressLevel`,
   `bodyBatteryHighestValue` and the like) and from HRV (`hrvSummaries`,
   `lastNightAvg`). Those two answers were never opened up by the probe,
   so they are the likeliest to need a fix. If one doesn't match, those
   days come back without the field, not wrong.
3. Run `python -m server.garmin backfill 2025-03-30`: a few minutes.
   Done 2026-12-20: about 200 calls, no 429. The daily summary turned out
   to be grouped (`movement.steps`, `stress.avgLevel`,
   `bodyBattery.maxValue`), not flat, so steps, stress and Body Battery
   came back empty; read fixed, then `backfill` with no date refills them.
   VO2 max came back empty over a week though Garmin Connect shows one:
   `shapes` now asks over 90 days to tell "no update in the window" from
   "this endpoint doesn't serve it".
4. Settings → Garmin on both phones: connected, last checked, newest
   activity, stored counts.
5. Ask Marlow about last week's runs and sleep. Compare against Garmin
   Connect:
   - per-lap cadence and step length against the app's laps. Step length
     is computed as distance ÷ (2 × strides), and should match Garmin's
     "stride length";
   - town-level place, and no route.
6. Leave it for a day and check the log (`garmin:` lines) for 429s and the
   calls per pass. Half-hourly passes of 1–2 calls on a quiet day; no 429
   on the box at any point, the backfills included.

## Rollout to a second user

Taylor's watch is the same model as Mike's, so the same fields should
come back, but check before trusting it:

1. `update.sh` with `MARLOW_USER=taylor`: it also installs the identity.
2. Taylor makes a key in Garmin Connect on the web; it is typed at
   `python -m server.garmin add` on the box as Taylor's instance user,
   never sent over chat or email.
3. `shapes` and `probe` before any backfill: field names only.
4. `backfill` with a date about a year back, at one call every 3 s.
5. The app on Taylor's phone, and Settings → Garmin.

## Still owed

- Read the Personal API's supplemental terms, shown at key creation (Mike
  has accepted them once). Record anything on AI services or storage.
- Whether hourly steps are anywhere (the daily summary has none: it is
  grouped, `movement.steps.value`, seen 2026-12-20).
- Wellness history depth (the one night a year back came back nearly
  empty).
- Whether Taylor's watch and runs give the same shape.
- Observed after a run: how long until it shows on the box, at half-hourly
  checks. Sleep: on 2026-12-20 the night was on Garmin by the day's first
  check (7:30), but that check landed five seconds after the morning
  brief; a check now runs just before each brief, and the log's
  `garmin: night of <date> stored` lines record when each night lands.

## Trends, training load and recovery time (2026-12-20)

Asked what would make the data more useful, Marlow's own list led with
baselines. Built from data already fetched, no new calls:

- **`trends` in `garmin_days`,** as of the last date asked for: 28-day
  medians of resting HR, HRV, sleep and breathing rate (at least 7 days
  each), Garmin's own HRV range for the person (`baseline.balancedLow/Upper`,
  previously dropped), the VO2 max change over 30 and 90 days, and
  Garmin's per-workout `activityTrainingLoad` summed over 7 and 28 days.
  Garmin's load, not one of ours: `probe` found it in the activity list.
- **Also kept:** breathing rate (night and day), sleep stress and awake
  count; per workout, the training-effect messages, hill-adjusted pace,
  fastest 1 km, mile and 5 km, the record flag and power zones.
- **Stored activities gain new fields** at their next listing, laps kept,
  nothing downloaded again; a `backfill` from 90 days back relists them.
- **Recovery time** is in no JSON answer (`probe`: readiness, training
  status and SpO2 all 404). It should be in the activity file's
  undocumented message 140, which a personal key still receives intact
  (see "FIT stripping"). `probe` prints that message's fields by number
  beside the list's VO2 max, training effect and load for the same run, so
  the known ones can be matched and recovery time found among the rest.
  Only a field number goes into the code. **Matched the same day:** field 4
  held the aerobic training effect x10 and field 7 the VO2 max in Garmin's
  fixed point (/65536 x 3.5), exactly as the list gave them; field 9 held a
  plausible recovery time in minutes. Runs downloaded from then on keep
  `recovery_h`; runs stored before keep none.
- **Recovery for every workout, and how much is left** (Mike, 2026-12-20).
  The watch's recovery time is whole-body, updated after any workout it
  records, strength included, so every recent workout's file is read for
  it (one call each; laps still for runs only). `trends.recovery` is the
  latest workout that carries one, with `left_h` counted down from when it
  ended, and `days_since_workout` counts any kind. A workout imported from
  another app through Apple Health may have no file: Garmin's 404 for it
  keeps it from the list and the pass goes on. Both Garmin and a strength
  app see each other's workouts through Apple Health, so a session can be
  listed twice; deduplicating across sources is left to later, if at all.
- **Wear gaps:** the tool says a missing hour means no reading.

## Later (Mike asked to keep these, 2026-12-20)

Weighed while the baselines, training load and recovery time were built,
and left for a question they'd answer:

- **Stress and Body Battery by the hour.** A new endpoint, one more call a
  day and a safe-list change; daily figures plus baselines answer most of
  "when did the day go wrong".
- **Training readiness and training status.** `probe` got 404 for both:
  the Personal API doesn't serve the path, or the watch doesn't make them.
  A 404 can't say which.
- **Overnight SpO2.** Also 404. Mike's watch records it with Pulse Ox on
  (it costs battery). It was left out to keep the data minimal, not for
  risk; retry `probe` after a night with it on.
- **Awake periods with times, skin temperature.** Not in anything fetched;
  skin temperature likely needs a newer watch.
- **Sets and reps for strength sessions.** The sessions arrive as
  activities already; sets would need more of the activity file read.

Declined: VO2 max older than the 90-day backfill (Mike, 2026-12-20).

---

## Investigation record (2026-12-19)

### Routes considered

- **Garmin's Personal API: chosen.** Garmin's FAQ says it is for
  "individual Garmin users who want programmatic access to their own
  data", with no approval step. To use it:
  1. Make a key at Settings → Personal API token, with an expiry of 30,
     90 or 180 days or one year. The key is shown once.
  2. `POST https://personal.connectapi.garmin.com/personalapitoken-service/personal-api/personal-api-key/token`
     with `Authorization: ApiKey <key>`. That returns a JWT bearer token,
     good for 24 hours. There are no refresh tokens.
  3. Deleting the key kills it and every token made from it.

  Data calls go to the same host, on the same service paths the Connect
  website uses. Garmin publishes a Python client
  (`garmin/connect-personal-api-python`, Apache-2.0, needs only
  `requests`). It is non-commercial, with rate limits but no published
  figures. Garmin "may not include all information displayed in the
  Garmin Connect app".
- **A partner middleman** (an approved training service relaying Garmin
  data, such as intervals.icu): dropped. It adds a second holder of the
  data, and the direct route is official.
- **Unofficial libraries** (`python-garminconnect` and `garth`): rejected.
  `garth` broke when Garmin changed its sign-in in March 2026 and is
  deprecated. The current route reportedly impersonates a browser's
  network fingerprint to get past bot protection. Users report HTTP 429 at
  sign-in and accounts locked for 48 hours or more. That breaks this doc's
  rule never to defeat Garmin's controls, and the lockout risk was the
  reason to be wary in the first place.
- **Strava:** closed. Its MCP needs a subscription, and personal API apps
  reportedly do too. Its API terms restrict passing athlete data to AI
  tools, and it has no sleep or health data.

### FIT stripping

From October 2026, Garmin strips undocumented fields (VO2 max, recovery
time, performance condition) from files delivered through its partner
sync API. The probe settled whether this hits a personal key. It doesn't:
the API copy of a run and the website's "Export Original" matched in size,
message count, the 14 undocumented message types, and message 140 (VO2
max, recovery).

### The probe

A standard-library script Mike ran in his own terminal, about ten
requests. The key went in at a hidden prompt; nothing was written to disk,
and only shapes were printed. It needs a Python with TLS 1.3: macOS's
`/usr/bin/python3` (LibreSSL 2.8) can't connect, and Homebrew's Python
can. Results are summarised under "What Garmin gives" above. A second pass
on the website-exported file counted valid versus filler values for the
run-dynamics fields. Every lap and session average for ground contact and
vertical oscillation held the filler.

### Sources (read 2026-12-19)

- Garmin, Personal API FAQ: developer.garmin.com/gc-developer-program/personal/personal-faq/
- Garmin, Connect Developer Program overview: developer.garmin.com/gc-developer-program/overview
- Garmin, `connect-personal-api-python` (README and source): github.com/garmin/connect-personal-api-python
- DC Rainmaker, "Garmin Revamps and Opens Up Connect Developer API Program", 2026-10-21, with its comment thread
- the5krunner, "Garmin personal API gives athletes their own data back", 2026-10-22 (updated 2026-12-16)
- Commentary on the business agreement's AI clauses: openwearables.io, sahha.ai (secondary sources, and they disagree with each other)
