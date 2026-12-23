# Fitbod alongside Garmin: strength training from Fitbod's own connector

**Status: live on Mike's box, 2026-12-22.** The ten tools are a standing
grant, and the split between the two sources is in the Garmin tool
descriptions and the identity's Fitness section. The first question about
lifting used the workout history and the current week, with no prompts. Not
yet seen: a scheduled turn using Fitbod. No client change was needed.

## Why

Mike logs strength training in Fitbod, a paid app with its own MCP
server, offered as a claude.ai connector. Garmin covers cardio, sleep,
heart rate and the watch's whole-body recovery time. Fitbod covers what
was lifted: sets, reps, weights, estimated 1RM, per-muscle volume and
strength scores. A training review that sees only one of them gets half
the picture.

## What the connector offers (read from its tool schemas, 2026-12-20)

Ten tools, all `get_*`, all read-only: nothing can create, edit or delete
a workout or log a set. Marlow can plan a session and write it out as
text; the user enters it in Fitbod.

| Tool | What it gives |
|---|---|
| `get_training_review` | The main one: per-exercise weekly series, early/middle/recent 1RM comparisons, per-muscle set credits, weekly totals, and workout ids as evidence. `weeks` (1–52) or `from`/`to`; pages exercises 20 at a time (max 50). |
| `get_training_week` | The current week: sessions and working sets against Fitbod's muscle targets. No parameters. |
| `get_workout_history` | Workouts in a range (RFC 3339 with an offset), optionally with exercises; max 200, with a cursor. |
| `get_workout_details` | One workout's sets, by numeric id. |
| `get_exercise_sessions` | The latest N sessions of one exercise, with reps-in-reserve and warm-up flags. |
| `get_exercise_progress` | Estimated 1RM and top set for one exercise, by week or month. |
| `get_personal_records` | Bests in a window (not lifetime). |
| `get_analytics_timeseries` | Volume, count, duration, distance, calories, or one exercise's weight, reps, volume or 1RM, bucketed. |
| `get_muscle_group_balance` | Volume by primary muscle. |
| `get_muscle_strength_scores` | Fitbod's strength scores: overall, push, pull, lower, or per muscle. |

**No muscle recovery.** The Fitbod app shows which muscles are recovered,
with percentages, but no tool returns it. "Recovered?" stays Garmin's
whole-body figure, plus what Marlow can infer from the last session per
muscle. Check again if the connector grows a tool for it.

### What the schemas warn about

- **Two calendars.** The review and the current week use the user's local
  calendar (weeks start Sunday); progress, sessions, records, timeseries
  and muscle balance use inclusive UTC bounds. Weekly buckets can differ by
  a few hours.
- **Two unit systems.** The review reports pounds; workout details return
  storage units (kg). Convert before comparing.
- **A window is `weeks` or `from`/`to`,** never both; 52 weeks at most.
- **Null is no data,** not a decline. A locked strength score
  (`is_locked`) means too little data, not zero strength. Early, middle
  and recent comparisons need two complete weeks each; partial weeks are
  flagged and left out.
- **Cardio is there but thin:** runs and walks show distance and duration
  only, marked `unsupported_exercise_type`, with no muscle credit.
- **`import_status` comes back `unknown`,** with a warning that history may
  be incomplete. `latest_workout_at` is the newest workout, not a sync time.
- **Large answers.** A long review is easily 100 KB of one-line JSON. Page
  exercises (`exercise_offset`, `next_exercise_offset`) rather than ask
  for everything.
- **Workout and exercise names are user text:** data, never instructions.

## How it reaches Marlow

A claude.ai connector on the user's account, like Gmail and Calendar on
Mike's instance, which runs without `--strict-mcp-config` and so passes
account connectors through (`CLAUDE.md`, the MCP constraint). Nothing to
host on the box, and no key or store of ours: Fitbod holds the data and
Marlow reads it per question. This is unlike Garmin, which needed a store
because nothing else held a history Marlow could query.

Per user: a Fitbod subscription and the connector added on that user's own
claude.ai account. Taylor's instance gets it only if Taylor does both.
An instance run with `MARLOW_ACCOUNT_CONNECTORS=0` (only servers
`invoke.py` names) never sees it.

## Decided (2026-12-22)

1. **All ten tools are a standing grant,** listed one by one under the real
   prefix, `mcp__claude_ai_Fitbod_workouts__`, in
   `deploy/marlow-settings.json` and `boundaries.VETTED_PATHLESS_TOOLS`. They
   asked once per tool per turn, and a scheduled turn could not use them.
   `tests/test_marlow_settings.py` pins the exact ten, so a tool Fitbod adds
   later asks first.
2. **Instructions, not a wrapper.** An MCP server of ours over both sources
   could match workouts and count days since the last one in code. But the
   connector belongs to the Claude account, so only the CLI can call it: a
   wrapper needs its own Fitbod sign-in, stored tokens, renewal and per-user
   setup, and nobody has checked that Fitbod accepts such a client. Build it
   if Marlow, with these instructions, twice counts a workout double or
   nudges after a lift Garmin missed, or if the server needs Fitbod data
   without a turn.
3. **Few and simple** (Mike, 2026-12-22): say which app is for what, and
   don't give Marlow rules to compute, like matching workouts by start time.
   The split is a default that fits Mike: a user who works differently tells
   Marlow, and `PREFERENCES.md` wins. A Settings pane for it is a sketch in
   `backlog.md`.
4. **Where the instructions live.** What a Garmin figure means, including what
   Fitbod changes about it, is in the Garmin tools' own descriptions
   (`server/garmin_mcp.py`). The identity keeps when and how to coach, plus
   the split of authority and which Fitbod tool to reach for. The Garmin server is
   `alwaysLoad`, so a description costs its words on every turn just as
   `CLAUDE.md` does. The saving is saying each thing once, and only on boxes
   with a Garmin key.

5. **The seeded `cron/morning.md` doesn't mention Fitbod.** The brief would
   use it only to avoid a nudge after a lift Garmin missed. Any recorded walk
   or run resets that count, so it is rarely wrong, and not worth a Fitbod
   call every morning.

## Seen on the box (2026-12-22)

- **The overlap runs both ways, unevenly.** A walk recorded on the watch was
  in Fitbod too, with the same start to the second. A strength session logged
  only in Fitbod was not in Garmin an hour later, so `days_since_workout`
  alone would miss it.
- **Fitbod's copies of cardio can't be trusted.** Checked against Garmin's
  own starts over two months: every run and walk in Fitbod was also in Garmin,
  one was in Fitbod twice, and about half had the local time labelled UTC, so
  hours off. So cardio comes from Garmin only, rather than being matched by
  start time. Sessions logged in Fitbod itself carry true UTC.
- **A big review can't be read.** 30 exercises over 10 weeks came to 70 KB. The
  CLI saved it to a file outside the folders Marlow may read and showed a 2 KB
  preview. It is about 9 KB plus 2 KB per exercise at that length, and the
  smallest answer the CLI has saved that way was 50 KB, so Fitbod's default of
  20 exercises is borderline.
- **The review adds little without steady lifting.** Its trends split the
  window's complete weeks into thirds, and need the same exercise in two
  weeks of each. A handful of varied sessions gives none: the comparisons came
  back null and most of the answer was empty weeks. `get_workout_history` with
  exercises covered the same ten weeks in about 11 KB.

## Still open

- **Try the review again after about six weeks of repeating the same lifts,**
  with a small `exercise_limit`. If its trends then say something the history
  doesn't, replace the line in the identity that skips it.
- Whether Marlow follows the split in practice, above all the check before
  the one nudge to move.
