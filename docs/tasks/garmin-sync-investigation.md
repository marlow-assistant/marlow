# Garmin sync: an investigation, not a build

**Status: not started (Mike, 2026-12-19).** This doc decides *whether*
Marlow should fetch run detail from Garmin, and how, before any code is
written or installed. Its output is a recommendation with evidence, not a
branch. The daily baseline is handled separately and officially by
`apple-health-sync.md`.

## Why

Marlow coaches Mike's and Taylor's running from screenshots of Garmin
Connect, and the detail in them has been useful: cadence, stride length,
ground contact time, splits, heart rate through the run. Apple Health carries
none of that (inventory of Mike's export, 2026-12-19, in the Health doc), and
Garmin also keeps HRV, VO2 max, training load and readiness to itself.
Screenshots work but are manual, and Marlow transcribes them.

## What is known (2026-12-19)

- **No official route for individuals.** Garmin's developer program (the
  Health and Activity APIs) is for approved business partners.
- **The Garmin Connect phone app has no export.** Every route to an
  activity's original FIT file starts with signing in to the Garmin Connect
  website.
- **The unofficial libraries are fragile and have hurt people.**
  `python-garminconnect` sits on the website's own JSON endpoints. Its login
  library, `garth`, broke when Garmin changed its sign-in in March 2026 and is
  now marked deprecated. Forks exist (`garth-ng`, `garmin-auth`), unvetted.
  Users report HTTP 429 at login and **accounts locked for 48 hours or more**.
  The current library reportedly gets past Garmin's bot protection by
  impersonating a browser's network fingerprint (`curl_cffi`).
- **Strava is closed:** its MCP needs a subscription, personal API apps
  reportedly do too, its API terms restrict exposing athlete data to AI tools,
  and it has no sleep or health data.

## Posture

Skeptical by default. Specifically:

- **Nothing runs on a box, and no Garmin credential goes near Marlow,**
  until this doc ends in a go decision from Mike.
- **Mike's password is typed only by Mike,** in his own terminal on his Mac,
  never in a builder session (never nest `claude -p`, and never paste it into
  chat). A probe script is handed to him to run.
- **A library is code that holds the password.** Read it before running it:
  every place the credential and tokens go, every host it contacts, every
  dependency it pulls. Pin the version that was read.
- **Do not defeat Garmin's controls.** If the only working path is
  out-running Garmin's bot protection (fingerprint impersonation, CAPTCHA
  workarounds, rotating clients), that is a stop, not an engineering
  problem: it is an arms race we would lose on the user's own account, and
  it is the thing Garmin's terms most likely forbid.
- **Lockout is the worst outcome,** worse than no feature: it takes away the
  watch's own sync for days. Any design must sign in at most rarely, by hand.

## Questions, in order

Stop as soon as an answer kills the idea.

1. **What do Garmin's terms say** about automated access to a user's own
   Connect account? Is there account-level risk beyond lockout?
2. **Is there an official middleman?** Some training services are approved
   Garmin partners: Garmin pushes each activity (with its FIT file) and
   daily wellness to them, and they offer the user a documented API with a
   personal key. If one is free or cheap, reliable, and acceptable as a
   holder of this data, it replaces this whole problem with an official
   chain (Garmin → partner → Marlow) and no Garmin credential at all. Check
   current pricing, what its API returns (activity streams, FIT, wellness),
   its terms on AI use, and where it stores data. **This is the lead to chase
   first.**
3. **What triggers the lockouts?** From the libraries' issue trackers:
   sign-in frequency, repeated failed sign-ins, the token exchange, or
   traffic volume. Is fetching with saved tokens safe and only signing in
   risky?
4. **Do tokens survive without a password?** If a hand-made sign-in yields
   tokens that refresh themselves for months, the box never signs in. If they
   expire in days, the idea is dead.
5. **Read the candidate library** (current `python-garminconnect` and
   whatever login library it now uses): credentials, token storage, hosts
   contacted, dependencies, and whether it needs the bot-protection
   workaround above.
6. **Smallest surface we'd need:** list a user's activities since a date,
   download one activity's original FIT file, and refresh tokens. Compare a
   pinned library against a client of our own for just those three calls.
   Our own client only makes sense if the sign-in stays manual.
7. **Manual fallbacks**, for completeness: the website's per-activity
   "export original" plus Share to Marlow (files of any type are already
   accepted), and Garmin's full account export.

## If it goes ahead: the probe

Only after 1–5 come back acceptable. Two scripts for Mike's own terminal:
the first signs in once (including two-factor), saves tokens to a file in
his home folder, downloads his latest run's FIT file and prints the field
names it contains (no values). The second, run days later, does the same
from the saved tokens alone. Both must pass before any design work. The
real build would then follow the box rules: a scheduled server job (not an
agent tool) that holds the tokens in the env-secrets path, read-only, with
a backoff that stops on the first authentication failure and tells the
user, never retrying a sign-in.

## Output

A short recommendation at the top of this doc: go with the partner route,
go with saved tokens, or stop (screenshots stay). The evidence for it below,
with sources and dates.
