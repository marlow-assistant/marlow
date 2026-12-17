# Voice notes from chats, as text

**Status:** designed 2026-12-17; waiting on Mike's pick between on demand
and proactive (below), and on one shape probe on the box. *not started*

## Why

L receives long WhatsApp voice notes and doesn't get round to listening.
Text messages she reads from the notification preview. Today `chats_read`
shows a voice note as `[voice]` (`messaging._describe`), so Marlow can say
one arrived but not what it says. The box already transcribes dictation
(`server/transcribe.py`); the missing piece is getting the audio.

## The fetch: verified and unverified

Read on 2026-12-17 from the Beeper Server on Mike's box (L's, version
4.3.428, port 23374), from its own OpenAPI spec at `/v1/spec`, which
answers without a token, and from Beeper's published docs and SDK.

- **Bytes come over the loopback API.** `GET /v1/assets/serve?url=<url>`
  streams the file (`application/octet-stream`; 206 with Range requests;
  downloads it first if Beeper hasn't cached it). Bearer token like every
  other endpoint. So the boundary holds: no reading `/var/lib/beeper-l`.
  Verified present in the box's spec; a 401 without a token, also verified.
- **Not `POST /v1/assets/download`.** It downloads to Beeper's disk and
  returns a `file://` path there, which L's user can't (and mustn't) read.
- **`serve` also accepts `file://`,** so anyone with the token can read any
  file `beeper-l` can, Beeper's own database and token store included.
  Our client must pass only `mxc://` and `localmxc://` URLs, taken from
  Beeper's own message answer, never from the model. It stays GET-only.
- **Where the URL is:** each message has `attachments[]`, each with
  `type` (`audio` for a voice note), `isVoiceNote`, `duration` (seconds),
  `mimeType`, `fileSize`, `id` ("typically an mxc:// URL") and `srcURL`
  ("public URL or local file path"). The message's own `type` is `VOICE`.
  The messages endpoint already returns them, so no extra call to find one.
- **Beeper may transcribe already.** An attachment can carry
  `transcription: {transcription, engine, language}` (added 2026-05). If
  Beeper fills it on this headless server, we may need no engine at all;
  but the engine is unknown and may be off-box, so check which before
  showing it.
- **Token scopes exist** for OAuth tokens (`read`, `write`); L's token was
  made in the app and its scope is unknown. A read-only token would be a
  second guard on the send side, worth a separate look.

**Unverified until the probe runs:** that a real WhatsApp voice note has
`isVoiceNote`, which of `id` or `srcURL` is the `mxc://` one, that `serve`
returns Ogg/Opus (`OggS`), whether `transcription` is filled and by what
engine, and that `fileSize`/`duration` are present. The probe is a
shape-only script (keys, schemes, sizes; no text, names or audio), run as
L's user; it is not in the repo.

## Transcription

The existing engine, unchanged: Parakeet 110M via sherpa-onnx, CPU,
English only, one segment at a time box-wide on its own worker thread.
WhatsApp notes are Ogg/Opus, which `ParakeetEngine.decode` already accepts
(`ALLOWED_FORMATS["audio/ogg"]`).

- **Long notes are split.** `decode` refuses anything over
  `MAX_SEGMENT_SECONDS` (35 s), a memory guard for the recognizer. A note
  is decoded whole (16 kHz mono is 64 KB a second, so 10 minutes is 38 MB),
  then cut into ≤ 25 s pieces at the quietest point near each cut, so a
  word isn't split, and each piece goes to the worker as its own job. One
  job per piece lets a dictation segment run between them rather than wait
  behind a whole note.
- **Bounds.** A note over 15 minutes or 10 MB is not transcribed ("a
  20-minute voice note"). The download is read with that cap, not whole.
- **Cost.** Measured 2026-10-22 on Mike's box: 0.07× real time, so a
  2-minute note is ~8 s of one core and 10 minutes ~40 s. Load ~2.5 s
  once. Beside a `claude -p` turn, which mostly waits on the network, it
  is small; it does compete for cores with a turn's local tools.
- **Kept, per process.** Text by attachment id in memory, so reading the
  same chat twice transcribes nothing; lost on restart, which is fine.
- **English only.** A note in another language comes back as confident
  English-shaped nonsense. Unknown how many of L's are. If many, Parakeet
  v3 (25 European languages) is the swap, a model change for all boxes.

## Where the text surfaces: the choice

### (a) On demand, in `chats_read` (recommended)

When Marlow reads a chat, which asks L each time, each voice note in the
returned window is shown transcribed:
`- Tue 16 Dec 18:02 a friend: [voice note, 2:14] "…the text…"`. "What did she
say in that voice note?" works; nothing happens unasked.

- **Privacy:** the transcript reaches the model only in a turn L started
  and approved, the same as the chat's text messages today. Audio never
  leaves the box.
- **Latency:** the relay's 30 s timeout (`chats_mcp.TIMEOUT_SECONDS`) and
  messaging's 20 s won't fit a 10-minute note (~40 s plus the download).
  Either raise both for `chats_read`, or transcribe up to ~3 minutes of
  audio per call and mark the rest "[voice note, 6:40, transcribing; ask
  again shortly]" while it finishes in the background. The second keeps a
  turn from hanging; recommended.
- **Small:** one tool, no new state beyond the memory cache.

### (b) Proactively, in the check-in and morning brief

`chats_list unread_only`, which scheduled turns call, shows each unread
voice note's start: "a 2-minute voice note from a friend: 'can you pick up…'".

- **Privacy and injection:** scheduled turns deliberately never read
  whole chats (the 2026-12-11 split in `marlow-for-l.md`: anyone can
  message her, and scheduled turns fetch web pages unasked). A transcript
  is a long message from anyone, so (b) must clip it to the same 200
  characters as any snippet. A one-line gist ("mostly about X") needs the
  model to read the whole transcript, which is exactly a whole message in
  an unattended turn; that breaks the split, so (b) gives the opening, not
  a summary.
- **Cost:** every unread voice note from anyone is transcribed, whether
  she cares or not, on the schedule's clock. Ten 2-minute notes is ~85 s
  of CPU per check-in, once each with the cache.
- **Only the last message.** `chats_list` previews one message per chat;
  a voice note followed by a text is never seen. Covering that means
  reading each unread chat's messages: more calls, more audio.

(a) can be built first and (b) added on top: the fetch, split and cache are
shared; (b) is the list-side call plus the clip.

## Build notes (once a direction is picked)

- `messaging._READ_PATHS` gains `/v1/assets/serve`, GET only, and its `url`
  must match `^(mxc|localmxc)://[A-Za-z0-9._~/-]+$`. A binary transport
  beside the JSON one, same uid pin, no redirects, read with a byte cap.
- The tool runs in `messaging.call` from `/internal/chats/tool`; the
  transcription goes through `server/transcribe.py`'s worker, not a new
  thread, so the box-wide one-at-a-time rule holds.
- A box without the speech model shows `[voice note, 2:14]` as today, plus
  the duration.
- Tests: the scheme check refuses `file://` and a model-supplied URL; the
  split cuts ≤ 25 s at the quietest point; the cap refuses an oversized
  body; the cache; the not-installed path. A fake engine, as now.
- `identity/CLAUDE.md`: Marlow can read voice notes as text, English only,
  and says when one was too long or in progress.
- `changes.json`: server part, "voice notes in WhatsApp read as text".
- `/security-review`: the Beeper boundary (the `file://` hole above).
