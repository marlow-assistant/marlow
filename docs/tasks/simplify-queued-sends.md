# Task: stop merging queued messages, and answer at the bottom

**Status:** not started, written 2026-12-22. Part 1 is ready to build. Part 2
changes how the chat reads, so agree the approach with Mike before building it.

The "one working status at the bottom of the chat" change it was waiting for is
on main (2026-12-22), so it can start any time.

## What Mike wants

Mike, 2026-12-22, after sending a second message while Marlow was working:

> If I send another message, it goes into scrollback, Marlow always answers at
> the bottom, and if Marlow answers twice (because it later processes the queued
> second message), then I get a response and then an immediate "Thinking..."
> again. I think that's ok.

He rarely sends messages in quick succession, so the code for it should be
simple. With two messages in flight the chat should read: message 1, message 2,
reply 1, "Thinking…", then reply 2.

These are two independent changes. Part 1 alone does not give him this.

## Part 1: remove turn coalescing (server)

When several plain chat messages are waiting as a turn ends, `_drain` joins
their prompts into one `claude -p` run. The last turn gets the reply and the
others end as `MERGED` (`coalesce-queued-turns.md`).

**Why remove it: it has never fired.** Counted on 2026-12-22 from the
`coalesced N turns into` log line, the only trace a merge leaves:

| Instance | Log since | `claude -p` runs | Merges |
| --- | --- | --- | --- |
| First | 2026-08-19 (feature shipped 08-23) | 2,456 | 0 |
| Second | 2026-10-17 | 1,382 | 0 |
| Third | 2026-12-10 | 257 | 0 |

The runs include scheduled jobs, which never merge. Boxes other than Mike's
were not checked. A merge needs two messages waiting at the moment a turn ends,
and turns are usually too short for that. Meanwhile every new `Turn` field has
to be classified for it, and a failed merged run would retry only its last
message (§10 of that doc).

**Remove**, in `server/queue.py`: `_can_coalesce`,
`_COALESCING_CLASSIFIED_TURN_FIELDS`, `MAX_COALESCED_TURNS`, the `_carry` slot
(also counted in `depth`), `TurnStatus.MERGED`, `Turn.merged_into`, and in
`_drain` the collecting loop, the absorbed-turn loop and every use of `run` as
a list (the joined prompt, the head turn's wait time, `answers`, the activity
log's `merged=`). In `server/app.py`: `merged_into` in the serialized turn;
also check what the activity log and its readers do with `merged`.

**Keep:**
- One queue, one turn at a time, in the order sent.
- `answers` on transcript rows and `answers_turn_ids`. Retries need them: a
  retry's reply answers the original message's turn, not its own.
- The clients' `merged` case (`web/src/lib/chatStore.ts`, `ChatStore.swift`),
  for now. Phones and boxes update separately, and a client without it would
  poll a merged turn from an older server until it gave up. It is a few lines;
  drop it once every box is past this change.

**Tests to delete or rewrite:** search `coalesc`, `merged` and `absorb` in
`tests/test_queue.py`, `test_spoken.py`, `test_transcript.py` and
`test_app.py`. Write first, and watch fail: two messages queued behind a
running turn make two more runs, in order, each with its own reply.

## Part 2: every reply goes below the latest message (web and iOS)

**Why it doesn't today.** A send appends the user's row and a reply placeholder
together (`post` in `web/src/lib/chatStore.ts`; `send` in `ChatStore.swift`).
A second send lands below the first placeholder, so reply 1 fills in above
message 2.

**The two orders already disagree.** The server gives reply 1 a higher `seq`
than message 2, and rows are placed by `seq` (SYN-4). From reading the code, a
client loading the conversation fresh shows message 1, message 2, reply 1,
while the client that sent them keeps reply 1 above message 2. Confirm that
with a test first. If it holds, this part makes the live view match what a
fresh load already shows.

**What depends on the reply sitting directly under its message:**
- *Follow-scroll* follows the last user row and the reply after it as a pair
  (`Chat.tsx`, `lib/replyFollow.ts`; `ChatView.swift`, `ReplyFollow`).
- *Placement:* the SYN-4 exception keeps a live placeholder directly under its
  message when another row lands (`insertionIndex` in `transcriptMerge.ts` and
  `TranscriptMerge.swift`).
- *Another device's message* also inserts a placeholder directly after it
  (`mergeUser`).

**What must not break:**
- A message keeps its `id` for life. Changing one remounts the row and breaks
  follow-scroll mid-stream.
- Retry (SND-6) and failed-send display (SND-8) pair by `clientMsgId`, not by
  position. Both should survive a move, but test a failed first message with a
  second one below it.
- One status, in the last row, for as long as Marlow works (STA-1, STR-11).
- A reload mid-turn resumes polling from the persisted placeholders (SND-7).

**A starting point, not a decision:** keep the stored messages as they are and
change only the order they are drawn in, so that unanswered placeholders come
after the last user message, oldest first. That leaves the outbox, polling and
Retry alone. The open question is what holds a finished reply in place once it
stops being a placeholder: without an answer, reply 1 would jump back above
message 2 as it completes. The other route moves the placeholder in the stored
list when a second message is sent. Also decide what happens when message 2 is
sent while reply 1 is already typing: moving text someone is reading may be
worse than leaving it.

## Done when

- Part 1 can ship alone. Part 2 is done only with both clients.
- `docs/chat-ux-contract.md` matches: the `merged` poll case, SYN-3, SYN-4, and
  a rule for reply order with several messages in flight.
- `coalesce-queued-turns.md` is marked removed, pointing here.
- Part 2 has a `changes.json` entry. Part 1 needs none if nothing a user can
  see changes.
- Python, web unit, the streaming and scroll Playwright specs, and iOS are
  green, and `/code-review high` has run.
- Mike has tried it on his box and phone: two messages in a row during a slow
  tool-using turn, on both clients.
