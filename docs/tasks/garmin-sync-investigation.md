# Garmin sync: an investigation, not a build

**Status: probe passed (Mike's account, 2026-12-19); design awaits Mike's go.** This
doc decides *whether* Marlow should fetch data from Garmin, and how, before
any code is written or installed. The daily baseline from Apple Health is
separate (`apple-health-sync.md`).

## Recommendation (2026-12-19)

**Use Garmin's own Personal API, and drop the unofficial libraries
entirely.** Garmin opened a free, self-serve Personal tier of its Connect
Developer Program on 2026-10-21. A user creates a key in Garmin Connect's
web settings, and a client trades it for a 24-hour access token. No
password and no sign-in flow are automated, there is no bot protection to
get past, and the key can be deleted in one click. That answers this doc's
central fear (account lockout from an unofficial sign-in) by removing it,
not by being careful around it. Questions 3 to 6 below (lockouts, token
survival, reading `garth`) no longer need answering.

The partner-middleman lead (an approved training service such as
intervals.icu relaying Garmin data) is dropped as well. It adds a second
holder of the data, and the direct route is now official.

**The probe passed** (below): the key works, the original FIT file comes
back unstripped, and sleep, HRV, all-day heart rate and VO2 max all return.
Run dynamics are a matter of the sensor worn on the run, not of the API.
**Next:** Mike's go on a design, which this doc does not start.

## Why

Marlow coaches Mike's and Taylor's running from screenshots of Garmin
Connect, and the detail in them has been useful: cadence, stride length,
ground contact time, splits, heart rate through the run. Apple Health
carries none of that (inventory of Mike's export, 2026-12-19, in the Health
doc), and Garmin keeps HRV, VO2 max and Body Battery to itself.

## What the research found (2026-12-19)

### Garmin's Personal API

- **Who and how.** It is for "individual Garmin users who want programmatic
  access to their own data", with no application or approval step (Garmin's
  Personal API FAQ). The key is made at Garmin Connect web → Settings →
  Personal API token: choose an expiry of 30, 90 or 180 days or one year,
  and accept the terms. The key is shown once. Garmin emails about a week
  before it expires. It is free (press coverage of the launch, 2026-10-21;
  Garmin's own pages name no price).
- **Auth.** `POST https://personal.connectapi.garmin.com/personalapitoken-service/personal-api/personal-api-key/token`
  with `Authorization: ApiKey <key>` returns a bearer token. The token lasts
  24 hours, or until the key expires if that is sooner. There are no
  refresh tokens: the client asks again with the key. Deleting the key on
  the settings page kills it and every token made from it.
- **Data.** Pull only. Garmin's overview says the Personal tier includes
  activity data (JSON and the original FIT file), health data (JSON) and
  women's health data (JSON). Garmin's own Python client
  (`garmin/connect-personal-api-python`, Apache-2.0, needs only `requests`)
  wraps these endpoints, among others:
  - activity list by date range;
  - activity detail;
  - the original file (a ZIP holding the FIT);
  - daily sleep, HRV, all-day heart rate, daily summaries (where resting
    HR probably lives), steps, stress, Body Battery, VO2 max, SpO2;
  - menstrual cycle, weight, food logs.

  It has no wrappers for training readiness, training status, recovery
  time or performance condition. The endpoint paths are the same services
  the Connect website uses, now behind an official token.
- **Limits.** For personal use: "not intended for commercial applications
  serving multiple end users". There are rate limits, with no figures
  published. The FAQ says the API "may not include all information
  displayed in the Garmin Connect app". How far back history goes is not
  stated.
- **AI.** Garmin's FAQ takes up third-party AI services directly and says
  neither yes nor no. The user is responsible for understanding how a third
  party processes the data, and commercial use is prohibited. The
  business-tier agreement has AI clauses: no training models on Garmin data,
  plus a transparency statement and consent before AI processing. Whether
  those clauses reach the Personal tier is unconfirmed. The "Supplemental
  Terms for Personal API Access" are shown at key creation and are not
  linked anywhere public that we found.

### Open points, as they stood before the probe

1. **Are FIT files stripped?** From October 2026, Garmin removes
   undocumented fields (VO2 max, recovery time, performance condition) from
   files delivered through its partner sync API. Whether a personal-key
   download is stripped is disputed in public reports. Some say script
   downloads from the same endpoint match the website's. Run dynamics
   (stride length, ground contact time, vertical oscillation) live in
   developer and undocumented fields too, so this decides whether the
   coaching detail arrives at all. The probe answers it.
2. **The supplemental terms.** Mike reads them when creating the key. The
   questions: may the data go to an AI service acting for the user, and does
   anything forbid storing it on a home server?
3. **History depth and rate limits.** Unpublished. The probe asks for a few
   months back and notes what comes back.

### Unofficial libraries (for the record)

`python-garminconnect` and its sign-in library `garth` broke when Garmin
changed its sign-in in March 2026. `garth` is deprecated, and the forks are
unvetted. The current route reportedly impersonates a browser's network
fingerprint to get past bot protection, and users report HTTP 429 at
sign-in and accounts locked for 48 hours or more. Under the posture below
that was already a stop. It is moot now.

### Strava

Closed. Its MCP needs a subscription, and personal API apps reportedly do
too. Its API terms restrict passing athlete data to AI tools, and it has no
sleep or health data.

## Posture

Unchanged in spirit, simpler in practice:

- **Nothing runs on a box, and no Garmin key goes near Marlow,** until the
  probe passes and Mike says go.
- **The key is a credential.** Mike makes it in his own browser and pastes
  it only into his own terminal or the box's env-secrets file, never into
  chat or a builder session. It goes in the env, not on the command line:
  Garmin's own README warns that `--api-key` shows up in shell history and
  the process list. A one-year expiry means a yearly renewal, and the box
  must say so plainly when the key dies (a 401), not fail quietly.
- **Each person gets their own key.** Taylor makes one for Taylor's own
  instance. One person's key never reads another's account, which is also
  the only use the Personal tier allows.
- **Read-only, and never retry on 401.** The client does not retry a 401,
  and we keep it that way. A dead key is the user's job to replace.
- **Personal and non-commercial.** Marlow is self-hosted, one instance per
  person, so it fits. A hosted Marlow serving others would not, and would
  need the business tier.
- **Rate budget.** Garmin's terms reserve the right to rate-limit, so be
  sparse. Sync a few times a day, not on demand. Ask only for days not yet
  fetched. Download each activity's file once. On a 429, stop for the day
  and say so; never retry in a loop. A backfill is one deliberate run,
  paced, not part of the routine sync.
- **No location.** Activity summaries carry start and end coordinates, and
  the FIT file carries the GPS track. The store keeps neither, nor the
  location name, the owner's name or profile URLs (the Health doc already
  excludes workout routes).
- **The Health doc's safe list applies here too.** Garmin offers menstrual
  cycle, weight and food logs. They are not fetched. A test pins the list of
  endpoints the client may call.

## Probe result (Mike's account, 2026-12-19)

Run once, about ten requests, no errors. Shapes only were read: no values
were copied out. Recorded here as shapes and counts, per the repo rule.

- **Python needs TLS 1.3.** Garmin's API host accepts only TLS 1.3. macOS's
  `/usr/bin/python3` (LibreSSL 2.8) can't connect, and Homebrew's Python
  can. The box's Python is modern, but a test should pin this.
- **Token:** 24 hours, as documented. Scopes: `CONNECT_READ`,
  `PERSONAL_API_FITNESS_READ`, `PERSONAL_API_NUTRITION_READ`,
  `PERSONAL_API_USER_READ`, `PERSONAL_API_WELLNESS_READ`. There is no
  narrower key: it reads everything, nutrition included, so the endpoint
  allowlist is ours to enforce.
- **Activity list:** about 90 keys per activity. That covers average and
  max HR, cadence, **average stride length**, power, HR and power time in
  zones, split summaries, training effect and load, and a VO2 max value.
  It also carries **start and end coordinates, a location name, the
  owner's full name and profile-image URLs**, which a store must drop. One
  request asking for three years returned the whole history back to the
  account's first activity.
- **Original file: not stripped.** The API's file and the website's "Export
  Original" of the same run match: same size, same message count, the same
  14 undocumented message types, and message 140 (VO2 max, recovery) in
  both. The stripping reported for partner apps does not apply to a
  personal key.
- **Run dynamics depend on the sensor.** That run's per-second records
  carry heart rate, cadence, power, speed, altitude and GPS, plus several
  undocumented fields. Ground contact time, vertical oscillation and their
  lap and session averages are defined in the file but hold the FIT
  "invalid" filler throughout. The watch alone doesn't measure them. They
  come from a chest strap or foot pod worn on the run (Mike to confirm
  which runs had one). Stride length is in the activity summary regardless.
- **Wellness:** these all came back populated:
  - sleep: stages in seconds, sleep score and its insight text,
    respiration, sleep stress;
  - HRV: nightly summary and readings;
  - all-day HR: per-sample values, resting HR, and the 7-day resting
    average;
  - a daily summary;
  - VO2 max: daily, per sport.

  A sleep night a year back came back with the record's shape but nearly
  empty. That is either no data for that night or a limit on wellness
  history; unresolved.

## Decided (Mike, 2026-12-19)

- **Watch only: no ground contact time.** Neither of us runs with a
  strap or pod, and that's fine. What matters from a run is **stride
  length and cadence (steps per minute)**, along with HR, pace, power and
  splits. All of these arrive from the watch alone.
- **History starts around March 2025,** probably when the watch was
  bought, so the API's history is likely complete. A first backfill is one
  paced run over that range.
- **Sync during waking hours only, hourly to start.** Nothing overnight.
  Mike suspects half-hourly will be wanted, so Marlow can respond soon
  after a run, and that an idle "anything new?" check every half hour
  won't trip the rate limit. That is unproven: start hourly, watch for
  429s, then tighten.
  - A quiet check is one call: the activity list since the last activity
    seen. The token is fetched once a day. A new activity adds its
    detail and one file download.
  - Wellness for a day (sleep, HRV, resting HR) is fetched once it has
    landed, not on every check.
  - Nothing on the box makes Garmin fresher than the watch's own sync to
    the phone app. Polling faster than that buys nothing.
  - The box has no "waking hours" setting yet. The design picks one: a
    per-user window in the user's time zone.

## The probe

One script for Mike's own terminal, read before running. It uses only
`requests` (or Garmin's pinned client) and takes the key from an environment
variable:

1. Trade the key for a token. Print the token's expiry, never the token.
2. List activities over the last 90 days. Print the count, the date of the
   oldest one, and types only.
3. Download the latest run's original file and unzip it in memory. Print
   the FIT message types and field names, plus the developer fields
   present, with no values. Then check by hand: are stride length, ground
   contact time, vertical oscillation and power there?
4. Call sleep, HRV, daily summary and VO2 max for yesterday. Print the
   top-level keys only.
5. Try a date a year back for one endpoint, to see how deep history goes.

If 3 shows the run dynamics, or Mike decides the wellness data alone is
worth it, design follows. Design means a scheduled server job, not an agent
tool, plus a store and a read-only MCP shaped like the Health doc's. If the
files are stripped and wellness isn't wanted, stop: screenshots stay.

## Effect on the Apple Health doc

For Garmin wearers, this route pulls sleep, resting HR and all-day HR from
the box on a schedule, with no phone involved. That removes the Health
doc's worst constraint: a locked phone syncs nothing. Apple Health stays
the route for anyone without a Garmin. Whether Mike's and Taylor's
instances use Garmin instead of Health, or both, is Mike's call after the
probe.

## Sources (read 2026-12-19)

- Garmin, Personal API FAQ: developer.garmin.com/gc-developer-program/personal/personal-faq/
- Garmin, Connect Developer Program overview: developer.garmin.com/gc-developer-program/overview
- Garmin, `connect-personal-api-python` README: github.com/garmin/connect-personal-api-python
- DC Rainmaker, "Garmin Revamps and Opens Up Connect Developer API Program", 2026-10-21, with its comment thread
- the5krunner, "Garmin personal API gives athletes their own data back", 2026-10-22 (updated 2026-12-16)
- Commentary on the business agreement's AI clauses: openwearables.io, sahha.ai (secondary sources, and they disagree with each other)
