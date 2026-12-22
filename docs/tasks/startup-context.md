# Task — make a new conversation start smaller

**Status: PROPOSED 2026-12-22.** Measured; nothing built or probed.

## Why

A new conversation costs **about 39K tokens before anyone speaks** (39,338 on
the first call on 2026-12-22; 36-44K over the week before). Marlow starts one
every day, and the same text is written again whenever the prompt cache has
expired. While the cache is warm it is cheap, but it still takes up room in
every call. It is also the floor idle compaction works against.

## What is in it

Read from one session file on Mike's box, in characters, because the logs
don't split tokens by part:

| part | characters |
|---|---|
| `CLAUDE.md` | 20.6K |
| The CLI's list of skills | 18.8K |
| `SOUL.md`, `USER.md` and the memory index | 13.4K |
| Names of 75 tools loaded on demand | 9.3K |
| The CLI's own system prompt | about 8K |
| Connector instructions | 4.8K |
| `PREFERENCES.md` | 4.3K |

The definitions of the tools that are always loaded come on top; the session
file doesn't show their size.

## What to try, in order

1. **Drop the skills list.** It describes 30 skills, mostly for coding and
   office files, and Marlow used none of them in the 33 session files since
   2026-11-22. At a guess it is 5-6K tokens. Removing `Skill` from
   `VETTED_BUILTIN_TOOLS` (`server/boundaries.py`) might remove the list too.
   Don't reach for a flag that turns off slash commands without checking that
   `/compact` still works: idle compaction depends on it. If Marlow is ever to
   have a skill of its own (`marlow-harness-affordances.md`, piece 2, parked),
   this closes that door until it is reversed.
2. **Connectors Marlow doesn't use.** Their tool names and instructions load
   for every connector on the account. `marlow-tool-surface-trimming.md` did
   this once and saved 4,901 tokens; new connectors have appeared since.
   Check what is really unused before denying anything.
3. **`CLAUDE.md`, last.** It is the largest part and all of it is there for a
   reason. Trim only lines that no longer change what Marlow does, never to
   hit a number.

## How to check it

Compare the first call of a new conversation before and after, as cache reads
plus cache writes plus input tokens, on the same CLI version and model. Mike runs the
probe in a clean shell, never from inside a builder session. It has to show:

- the skills list is gone from the session file (no `skill_listing`
  attachment), and by how many tokens the first call shrank;
- `/compact` still works;
- the other tools in the init event are unchanged.

A CLI update can bring any of this back, so measure again after one.
