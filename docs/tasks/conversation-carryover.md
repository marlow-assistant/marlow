# Task — what a new day's conversation remembers

**Status: PROPOSED (2026-12-22).** Not started. Step 0 is research, and Mike
picks the direction after it.

## Why

`consolidate` retires the conversation every night (`nightly-consolidation.md`,
piece 1), and the next turn starts an empty one. That was built to stop
conversations growing forever, on the view that an assistant's focus is mostly
recent. But a nightly cutoff is not "forget what is older than 48 hours". At
breakfast, last night's message is as far away as last month's.

The case that raised it: a weekly roundup arrived in the evening and Mike read
it the next morning. A follow-up naming an item worked, because that job also
saves its findings to a file and Marlow searched for it. "Add the second one"
might not have, and some jobs save no file at all.

The reset does two things that need not go together: it clears out the tool
output, and it forgets what was said.

## What was measured

Mike's box, the 31 days to 2026-12-22, tokens estimated at 4 characters each:

| | tokens |
|---|---|
| first call of a new conversation (median) | 39K |
| a conversation's daily peak (median) | 132K |
| 48 hours of messages, both sides (median) | 6K |
| 48 hours of messages, both sides (maximum) | 17K |

So nearly all of a day's growth is tool output and working, not messages.

## What exists today

- **The day's conversation**, compacted when it goes quiet above 110K
  (`idle-compaction.md`).
- **Memory files**: the one-line descriptions are always in view, the files are
  opened when needed.
- **The server transcript**: every message for 30 days
  (`server-transcript.md`). The agent can't read it.

There is nothing between "today, in full" and "whatever was worth a file".

## Step 0 — how others do it

Look before choosing. Cover the current consumer personal assistants from the
large AI companies (Mike has named three; ask him if they aren't in the
session's memory) and any open-source ones with a documented design. Prefer
what the makers publish, then independent analysis, and mark what is only
inferred from behaviour. For each:

- Does a conversation ever end? What decides it: time, size, topic, the user?
- What tiers of memory are there, and what moves something between them?
- Does older material fade by design, and can the user see or correct it?
- How is a fact that has stopped being true retired?
- What do users say it forgets, or won't let go of?

Also read the research on repeated summarization and on tiered memory. Two
starting points, both read in part on 2026-12-22: arXiv 2610.31778 (what users
asked for is lost more often with each compaction) and arXiv 2605.06527 (models
miss outdated memories when a question assumes the old fact).

Write findings up here without naming the products (`CLAUDE.md`). **Done when**
this doc says which option below to build, or a better one, and why.

## Options

**A. Carry the last 48 hours of messages.** Keep the nightly reset. Start each
new conversation with the messages of the past two days, both sides, in order
and with times, and no tool output. About 6K tokens on a typical day.
- For: exact words, small, covers every job, and the window is a number we can
  change.
- Against: a hard edge at 48 hours, only moved later.

**B. Never cut; compact instead.** The nightly job tidies memory and compacts,
and the conversation goes on.
- For: Mike's point, 2026-12-22. Something summarized three times is naturally
  less detailed than something fresh, so memory ages by itself with no rule for
  what to drop. It is also the least code.
- Against: nobody can see or correct what the summary holds. What survives is
  the model's pick each time, not simply the newest. A closed issue can be
  carried forward from summary to summary, and Marlow raising closed things is
  already a complaint (`memory-file-shape.md`). Mike agrees that running
  forever "feels wrong".

**C. Ageing on purpose.** A's exact messages for two days, then a short summary
per day for about a week, then one per week, then only the memory files. The
nightly job writes them as files.
- For: B's fading, but readable, correctable and in git.
- Against: the most to build, and a second store that can go stale beside
  `memory/`.

**Leaning:** A first. It is small, and C can be added on top if two days proves
too short. B deserves a real test rather than a dismissal: the argument against
it is mostly reasoning, not evidence from Marlow.

**A cheap way to compare:** take a few real weeks from the box, build the
start-of-day context each option would have produced, and ask the same questions
of each: something from last night, from three days ago, from two weeks ago, and
something since closed. Offline, on the box, with nothing from it committed.

## If A is built

- The server adds the messages to the first turn of a new conversation only.
  They then stay in the cached prefix, so there is no cost per turn beyond
  carrying them.
- `turn_context._notices_sentence` already reads messages from the transcript
  into a turn. Start there.
- Say plainly that these are past messages, not new requests, so nothing in
  them is acted on twice.
- Messages can quote email. The one-conversation design already accepted that
  risk within a day (`one-conversation.md`); this extends it to two more.
- Cap the size, dropping the oldest first. The largest 48 hours seen was 17K.
- **Not covered:** anything a job read but did not say.
- The nightly job reads the same conversation, so it must not file the carried
  days' facts again.
- It changes what Marlow remembers, so it needs a `changes.json` entry and a
  line in `identity/CLAUDE.md`.
