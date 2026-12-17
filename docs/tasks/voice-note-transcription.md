# Voice notes from chats, as text

**Status:** built on a branch 2026-12-17, proactive in check-ins (Mike's
pick); not yet run against a real voice note. Waits on the shape probe and
a box test. *in progress*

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

**Unverified until the probe runs** (built to the spec meanwhile): that a real WhatsApp voice note has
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

## Where the text surfaces (Mike, 2026-12-17: proactive)

In the check-ins, like mail: Marlow has been good at picking out what
matters there, and voice notes should get the same treatment. So
`chats_list`, which scheduled turns call, transcribes unread voice notes.

- **Which notes.** For each unread chat (up to 10), its recent messages
  are fetched and every unread voice note is listed under the chat, not
  only the last message, which a following text would hide.
- **Whole or the start: a trust filter.** Anyone can message L, and a
  check-in runs unattended and fetches web pages unasked (the 2026-12-11
  split in `marlow-for-l.md`). A 200-character clip is no trust fix, and
  people ramble, so the opening alone often says nothing (Mike). The
  filter is the sender instead: a note is shown whole in a **one-to-one
  chat where L has written** among its recent messages, and only its start
  in a group or a chat she never writes in. `chats_read`, which asks
  first, always shows it all.
- **Waiting.** A tool call waits up to 40 s (`VOICE_BUDGET_SECONDS`) for
  its notes; one not done by then is shown as still being transcribed and
  finishes in the background, so the next check-in, or a "what did she
  say?", has it. The relay's timeout went from 30 to 90 s to cover that
  plus two Beeper round trips.
- **Once each.** Heard notes are kept in memory by media URL, failures too,
  so a later check-in neither downloads nor transcribes again. A restart
  forgets them; the next check-in pays once more.
- **Privacy.** Audio never leaves the box. The text goes into the turn, so
  to Anthropic like any message text, including in unattended turns, which
  until now saw only 200-character snippets. That is the change L should
  be told about (`changes.json`, `access`).
- **Cost.** Every unread voice note from anyone is transcribed, whether
  she cares or not: ten 2-minute notes is ~85 s of one core, once.

## Built (2026-12-17, branch, not on a box)

- `transcribe.Transcriber.note`: decode whole (cap 15 minutes), cut at
  quiet moments into ≤ 25 s pieces (`cut_points`), each piece its own job
  on the one worker, chained as each finishes.
- `messaging._fetch_asset`: `GET /v1/assets/serve`, only for URLs matching
  Beeper's media shape (`mxc://` or `localmxc://`, no dots in the path),
  the same listener-uid pin and no redirects, read to at most 10 MB. Only
  bytes starting `OggS` reach the decoder.
- Shown as `[voice note, 2:14] "…"`, or with a reason: too long, still
  being transcribed, couldn't be transcribed. A box without the speech
  model shows `[voice note, 2:14]` and fetches nothing extra.
- Messenger's voice clips are most likely not Ogg; they'd show "couldn't be
  transcribed". Unchecked; only WhatsApp is promised.

## To check on the box

1. The shape probe first (above): confirms the field names this is built
   on (`isVoiceNote`, `isUnread`, which field holds the `mxc://` URL) and
   that the bytes are Ogg. If a name differs, the feature quietly shows
   `[voice note]` as before; nothing breaks.
2. Deploy the branch to Mike's box; on L's instance ask "any new voice
   notes?" and "what did the voice note from … say?". Then let a check-in
   run with an unread note in a chat she writes in, and one in a group.
3. Look for the log line "transcribed a voice note: N piece(s) in Xs" and
   how long a long note took.

Open: English only (Parakeet v3 if many notes aren't), and whether
Beeper's own `transcription` field is filled (the probe says).
