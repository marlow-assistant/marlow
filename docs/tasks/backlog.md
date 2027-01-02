# Backlog

**Status:** the single list of open work, opened 2026-11-12. One line per
item, with a pointer. It is an index, not a status board: an item's task doc
owns its status, and when the two disagree the task doc wins (fix the line
here). Ideas with no task doc yet keep a short sketch at the bottom.

What to build next, and why, is `backlog-analysis.md`. Where ideas come
from: Mike's wishlist on the box
(`~/marlow-identity/memory/marlow-features.md`), the only place Marlow can
capture one mid-conversation, and builder sessions.

**Keeping it current.** A new task doc adds its line here in the same
commit. When something ships, or is closed or parked for good, its line
goes; git keeps it. When a sketch below gets a task doc, it becomes a
one-line entry and its box wishlist entry gets a `→` pointer.

Tags: *not started*, *specced* (ready for an implementor), *in progress*,
*parked* (needs a trigger or Mike's call), *watching* (nothing to build yet).

## Next

- **Redo the ranking** (`backlog-analysis.md`), last done 2026-11-12, once the
  two PRs open on 2026-12-22 have merged. Do it soon: Claude usage is doubled
  until 2027-01-03, so there's room to get through a lot (Mike, 2026-12-22).

## Features

- **Friends alpha** (`friends-alpha.md`): the polish pass, then invite the
  first one or two friends. *in progress*
- **Marlow for L** (`marlow-for-l.md`): a third instance with three mail
  accounts, Google calendars, and read-only WhatsApp and Messenger. Mail,
  chats and calendar tools are on main; go-live runbook in
  `marlow-for-l-golive.md`. *in progress*
- **Siri** (`siri.md`): "Hey Siri, ask Marlow". A test build for Mike's phone; the
  answers decide the design. *in progress*
- **iPad** (`ipad.md`): the basics, Apple's standard toolbar and panels beside the
  chat are done. Dragging things into the chat and reading beside it shipped on
  iOS and web; waiting to hear how they feel in use. *watching*
- **Quote part of a reply** (`quote-reply.md`): shipped on iOS and web. Not
  yet tried on a real Android phone or an iPad. *watching*
- **Today widget** (`ios-widgets.md`): shipped for iPhone and iPad. Ticking a to-do
  off from the widget is a possible next step. *not started*
- **Native iOS for L, then TestFlight** (`ios-testflight.md`): a cable
  build now with the web app as a fallback; TestFlight with Taylor first,
  then L. *not started*
- **Onboarding without account connectors** (`marlow-for-l.md`): first-run
  setup still tells the user to connect Gmail and Calendar in their Claude
  account, which is wrong where our own mail and calendar tools stand in.
  Skipped while L's onboarding is supervised (say "skip that" at the
  connectors step). *parked* until an unsupervised user runs without
  connectors.
- **What a new day remembers** (`conversation-carryover.md`): the nightly
  reset also forgets last night's messages. Research how other assistants
  handle it, then choose; leaning to carrying 48 hours of messages over.
  *not started*
- **Message retention setting** (`message-retention-setting.md`). *specced*
- **Drive in the approval card** (`tool-approval-ux.md` pieces 2–3): show
  the document's title, then standing per-doc read approval. *not started*;
  Drive gives `claude -p` no tools yet (`onboarding-v2.md`).
- **Seeded morning brief** (`default-infrastructure.md` step 4). *not started*
- **Garmin on Taylor's box** (`garmin-sync.md`, "Rollout to a second
  user"). Shipped on Mike's. *next*
- **Fitbod's training review, again** (`fitbod.md`, "Still open"): see whether
  its trends are worth using. *waiting* on about six weeks of the same lifts.
- **Apple Health sync** (`apple-health-sync.md`): the same baseline from
  the phone, for users without a Garmin. *on hold*
- **To-dos backed by Trello** (`todos-and-reminders.md` part 3). Direction
  only.
- **Ideas seen-state sync** across clients (`ideas-seen-sync.md`). *not started*
- **Push the ideas spotlight** (`ideas-panel.md`): none has been set on any
  night yet. *watching*
- **Connectors without the startup lag** (`connector-startup-latency.md`),
  so slow ones like Trello can come back. *not started*
- **Which connectors Marlow sees, and what it may do with them**
  (`connector-policy.md`). Feature review *not started*.
- **Route permission requests to the right device**
  (`multi-device-permission-routing.md`). Placeholder.
- **Side chats** (`side-chats.md`). *parked*
- **Document fidelity** (`document-fidelity.md`): layout, pictures,
  formulas and changes from Office files, beyond their text. *parked* until
  Marlow misses something real.
- **README demo clip** (`readme-demo-clip.md`). *parked*, a maybe.
- **Hosted Marlow** (`hosted-marlow.md`). Far future.

## Polish and bugs

- **Walk a friend's first day** on the trial VM (`pre-invite-polish.md`
  item 1). *not started*
- **Unsent draft survives a kill; long replies read from the top; What's New
  fade** (`ios-chat-ux-gaps.md` #20, #22, #21), both clients. *not started*
- **Stop merging queued messages, and answer at the bottom**
  (`simplify-queued-sends.md`): remove the server's turn merging, which has
  never fired, then put every reply below the latest message on both
  clients. *not started*; the second half needs Mike's pick of approach.
- **Android back closes the top layer** (`android-back-gesture.md`), web
  only. *not started*
- **Re-pairing to a new box keeps the old conversation**
  (`repair-against-a-new-box.md`). *not started*
- **The rest of the iOS gaps** (`ios-chat-ux-gaps.md`).
- **Two definitions of "retry this"** in ChatStore
  (`ios-unify-transient-retry-classification.md`). *not started*, a design
  call.
- **GPL pronunciation data in every iOS build** (`dependency-licenses.md`):
  blocks TestFlight or any handed-out build. *not started*
- **Transcript persistence and durability** (`ios-transcript-scaling.md`, the
  halves after rendering). *parked*
- **Snappiness** (`reply-length-and-perceived-speed.md`): tool turns still
  ~12 s median to first word. *watching*
- **Snappiness lab** (`snappiness-lab.md`): try speed strategies on the Mac
  by feel (replayed timing, or the real CLI on a scratch identity); first up,
  a spoken status line on voice turns. *idea*

## Waiting on a real-device check

Built and merged; only a phone (or a box that turns the feature on) can close
these. Each task doc lists exactly what is unseen.

- Read aloud on either phone (`read-aloud.md`).
- Voice notes on L's instance (`voice-note-transcription.md`): a check-in
  picking one up unasked, and a note over ~10 minutes.
- Android: voice mode on the Pixel (`voice-mode-android.md`), push through
  Doze and the soft keyboard (`portable-web-client.md`), the location prompt
  (`message-location.md`), faces (`marlow-faces.md`), What's New
  (`whats-new.md`), the Usage panel being found (`usage-visibility.md`).
- The Usage panel's ≥90% yellow row, either client (`usage-visibility.md`).
- Funnel on real hardware (`funnel-ingress.md`), when a box turns it on.
- The next real first run (`onboarding-v2.md`).

## Infrastructure, security, durability

- **Credential renewal from the apps** (`credential-renewal.md`): Claude
  re-login from the reauth banner first (button, browser, paste), then
  keys, app passwords and Google sign-ins from Settings. The CLI probe
  passed (no pty needed). *specced*
- **Egress enforcement and unattended WebFetch** (`egress-and-webfetch.md`).
  *parked* on Mike's NemoClaw re-check.
- **Alert on a failed timer run** (`failure-alert-channel.md`). *parked*
- **The `deploy/README.md` §7 watchdog** isn't installed. No task doc.
- **`--bare` becoming the `-p` default** (`bare-default-risk.md`). *watching*
- **Confine promoted cron scripts** (`cron-script-confinement.md`). *not started*
- **Retire `inject_all`** (`memory-index-split.md`): the old memory mode, kept
  as a rollback for two weeks in August. *not started*, small.
- **Turn retention numbers** (`turn-retention.md`): undecided, Mike's call.
- **Probe suite / doctor mode** (`probe-suite-doctor-mode.md`). *parked*
  until a second occasion to run it.
- **Check-ins that ride a warm cache** (`checkin-warm-cache.md`): run just
  before the prompt cache expires instead of at a fixed time, for about 5-8%
  of usage. *parked* until usage nears a plan limit.
- **Compacting sooner when the context is very large** (`idle-compaction.md`,
  "Idea, 2026-12-22"): *watching* for context over 250K, or an auto-compact, on
  an ordinary day.
- **Make a new conversation start smaller** (`startup-context.md`): about 39K
  tokens before anyone speaks. First try dropping the CLI's list of 30 skills
  Marlow never uses. *not started*, needs a short probe.
- **Usage telemetry phase 2**, a standing reader (`usage-telemetry.md`).
  *parked*
- **Nightly consolidation piece 3** (`nightly-consolidation.md`; read
  `memory-file-shape.md` first). *parked*
- **Same-turn store validation** (`same-turn-store-validation.md`). *parked*
- **Chat poll slow phase** (`chat-poll-slow-phase.md`): removal, not
  addition. *parked*
- **Parked by decision, each with its trigger:** `run-claude-cancellation.md`,
  `deferred-cron-review-findings.md`, `web-client-review-leftovers.md`,
  `install-review-leftovers.md`, `auth-notify-state-across-restarts.md`,
  `resolve-paths-once.md` (the expensive half), `direct-port-ingress.md`,
  `phone-access-without-vpn.md`.

## Ideas without a task doc

Sketches: the symptom, what we already know, and the first step. None is a
spec, and the order means nothing.


### Friendlier display of tool use (raised 2026-08-12)

Render file edits as red/green diffs in the transparency sheet rather than
raw tool input. The live status line shows that something is happening; this
is about showing what it did. Unblocked since tool activity and reply text
both stream. Both clients. Keep it out of the message flow
(diagnostics belong in the transparency sheet).

### Which health app to trust for what (raised 2026-12-22)

A Settings pane listing the connected health sources, where the user picks
which one counts for lifting, cardio, sleep and recovery. Today the default
(Fitbod for lifting, Garmin for the rest) is written into the identity, and
someone who works differently tells Marlow, which keeps it in
`PREFERENCES.md`. Worth building when a third source arrives, such as Apple
Health, or when telling Marlow turns out not to be enough. Both clients.

### Standing "act while I'm away" tasks (raised 2026-09-28)

Narrow single-purpose watchers ("tell me if this listing changes") that keep
going after the conversation ends. Schedules already run fixed prompts the
user approved; this would act on Marlow's own judgment, so it needs a design
pass on guardrails first: what a watcher may do besides notify, how it
expires, and the unattended-WebFetch exposure in `egress-and-webfetch.md`.
A notify-only watcher built on the schedules store is the small version.

### Protocol overhead audit (raised 2026-08-21)

Mike's sense that a Marlow send/receive is "more work" than other
assistants' apps. Measure before changing anything: request and response
sizes and round trips for one turn, from the client. Related:
`reply-length-and-perceived-speed.md` (2026-11-04 read: tool turns median
12.4 s, p90 ~31 s, no-tool turns ~5 s, so lookups dominate, not transport)
and `chat-poll-slow-phase.md` (direction is removal, not addition).

### Anonymised usage report from other users (raised 2026-10-15)

A prompt a friend runs on their own Marlow to write an anonymised report of
how they use it, which they read before sending to Mike. The draft prompt is
on the box entry. Could ship as a skill or a Settings action once reviewed;
the report never leaves the box without the user sending it.

### Embeddable maps in replies (raised 2026-08-16)

An inline map card with labelled pins for "what's nearby" questions. Needs a
map component on both clients and a place data source. Mike's own caveat:
real but lower priority.

### Quota-aware memory maintenance ("dreaming", raised 2026-09-03)

A wider silent pass over all of `memory/`, timed to spend quota that would
otherwise reset unused. The `rate_limit_event` data answers "when does the
window reset". Weakened by `memory-file-shape.md`, which argues for a cheap
structural sweep, and by `consolidate` now ageing out past-dated entries.

### Google Doc to markdown on disk (raised 2026-08-18)

Fetch a Drive file straight to a markdown file without a base64 round-trip
through the model's context. Blocked upstream: the Drive connector gives
`claude -p` no tools (`onboarding-v2.md`; re-check with
`scripts/probe-drive-connector.sh` after a CLI update).

## Not on the backlog on purpose

- **A model-agnostic runtime** off `claude -p`: contradicts the first hard
  constraint in `CLAUDE.md`. Mike's to reopen, never an ordinary task.
