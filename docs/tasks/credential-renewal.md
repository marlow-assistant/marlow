# Credential renewal from the apps

**Status:** specced, not started (Mike, 2026-12-20). The Claude login comes
first: Mike decided the app may carry the login code to the CLI (design §7
principle 2, revised the same day). The CLI probe passed, so it is ready
to build.

## Why

Every credential Marlow holds is put on the box from a shell, by Mike:

- **Claude login.** A grant runs 28–30 days from the login, anchored
  (`marlow-for-taylor.md`, "Decided: a Pro subscription"). For Taylor's
  instance the renewal is Mike running `claude` on the box, texting her the
  link, and pasting back the code she texts him. In December 2026 her
  Marlow went yellow, then red, and stopped working before that round trip
  happened.
- **IMAP app passwords** (Marlow for L). Last until the account's password
  changes; added with `python -m server.mail add`.
- **Google Calendar OAuth** (Marlow for L). The app is published unverified
  "In production", so no 7-day expiry, but a refresh token still dies on
  revocation, a password change or long disuse. The sign-in is the loopback
  copy-back in `gcal.py`: open a link, sign in, copy the address the browser
  fails to load, paste it into `add` on the box.
- **Beeper token** (Marlow for L). Made in Beeper's settings, stored in
  `beeper.json`. (The bridges' own link to the phone is Beeper's to renew,
  not ours.)
- **Garmin Personal API key** (`garmin-sync.md`, in progress). Expires
  after 30 days to a year, the user's choice. That doc already parks
  "entering the key from the app" for after the first build.
- Weather needs none.

Each of these will fail eventually, and each failure today means Mike at
a laptop. The second and third instances are the ones that hurt: the person
whose login it is isn't the person with the shell.

## The other secrets

The agent already never sees these: they sit under `data_dir`, in
`SECRET_PATHS`, and only the server process reads them. The harness, not
the agent, owns them. So the clients can mediate them the same way they
mediate permission requests: the phone talks to the server's device-token
API, never to the sandbox.

1. **Facts from the server**: one list of
   credential slots, each with a kind, the account it names, a state
   (`ok`, `expiring`, `dead`, `missing`), an expiry where one is knowable
   (Claude, Garmin), and when it was last checked. Death is detected where
   it already is: `auth_monitor` for Claude, a 401 for Garmin, a refused
   login for IMAP, a refused refresh for Google.
2. **A Credentials section in Settings, on iOS and `web/`**, plus the
   existing banner pattern when one is dead. Wording lives in the apps.
3. **Renewal by kind:**
   - *Pasted secret* (IMAP app password, Beeper token, Garmin key): a
     secure field; the server checks it the way `add` and `check` do today
     (nothing is saved unless the login works), then writes it 0600. The
     reply says only whether it worked.
   - *Google copy-back*: the server's `start_sign_in` hands the app the
     link and keeps the PKCE verifier; the app opens it, the user pastes
     back the landed address, `finish_sign_in` runs on the server. Same
     flow as today, minus the shell. (A native redirect would need an iOS
     OAuth client per box and does nothing for `web/`; not worth it.)
4. **The operator hears too.** When a slot on any instance goes
   `expiring` or `dead`, Mike's phone gets a push as well as the user's.
   This one is cheap, needs none of the rest, and would have caught
   Taylor's lapse this week.

### Security notes for the build

- The write endpoints are device-token only. Not reachable over the relay
  socket the MCP servers use, not exposed on Funnel without the
  `funnel-ingress.md` hardening, body-capped, and the body never logged.
- A stolen device token could replace a credential. It can already read
  everything Marlow can; the new thing is pointing an account at one the
  attacker controls. Worth a line in the `/security-review`, probably not
  machinery.
- Needs `/security-review` (it touches credentials and auth) and a
  `changes.json` entry (it changes what Marlow stores).

## The Claude login, in the app

**Decided (Mike, 2026-12-20):** the app automates the cut and paste we do
by hand today, and nothing more. The user still signs in on Anthropic's
own page, in the system browser, and sees what they are signing in to.
Marlow never sees their password, never pretends to be Anthropic, and
runs the unmodified CLI's own `claude auth login`. What changes is who
carries the link and the code: the app, instead of a text message to Mike.

The terms were re-read before the call. The Claude Code legal page says
sign-in "must complete through Anthropic's own flow" and that developers
"may not collect, store, or intermediate" Claude.ai credentials or session
tokens. Mike's reading: the sign-in does complete in Anthropic's flow, by
the account's owner, on their own box; Marlow relays a one-time code
between the user and the CLI and stores nothing.

### The flow

1. The reauth strip (orange pre-warn or red needed, both clients) gets one
   button: **Sign in again**. Its text stops saying "SSH in and run
   `claude`".
2. Tapping it calls `POST /v1/claude-login`. The server starts
   `claude auth login`, reads Anthropic's URL from its output, and returns
   `{login_id, url}`. Then the app shows a sheet.
3. The sheet has two steps. **Open the Anthropic sign-in page** is a link
   button that opens the URL in the system browser: Safari on iOS (not an
   in-app web view, so the address bar shows Anthropic's domain), a new tab
   on `web/`. It's a tap of its own rather than opening automatically,
   because a browser blocks `window.open` that isn't in a click handler,
   and the URL only arrives after an async call. The user signs in and
   Anthropic's page shows the code with a copy button.
4. Below it, one field for the code and **Done**. On iOS a `PasteButton`
   (SwiftUI, no paste-permission prompt) fills the field.
5. **Done** sends `POST /v1/claude-login/{login_id}` with `{code}`. The
   server writes the code to the CLI's stdin and waits for it to exit.
   The reply is `{ok: true}` or `{ok: false, detail}` (see "Success" below).
6. On ok the sheet closes. The strip clears on the next `/health` poll; a
   paused queue resumes by itself (below).

That's the whole UI: a button, a browser trip, a paste. No Credentials
screen is needed for this half.

### Server, in detail

Where things are today (2026-12-20):

- **Starting the binary:** `invoke.py` owns every `claude` subprocess:
  `settings.claude_bin` (absolute path from `MARLOW_CLAUDE_BIN`; the probe
  found `~/.local/bin` isn't on PATH in an SSH shell, so don't rely on
  PATH) and `_scrubbed_env()`. Add the login runner there, or in a small
  `server/claude_login.py` that imports both from `invoke.py`. Either way
  one place starts the binary.
- **Not in the sandbox.** Turns run under `_confinement_prefix()` (bwrap),
  where `settings.credentials_path` is in `boundaries.SECRET_PATHS` and
  hidden. The login has to write that file, so it runs as the server's own
  user without the confinement prefix, the same as an SSH `claude` login.
  It's the unmodified CLI's login command with fixed arguments, nothing
  from the user on its command line.
- **Auth state:** `auth_monitor.get_status()` reads `.credentials.json`
  (`refresh_token_expires_at`, `phase`). `/health` (`server/health.py`)
  already sends `auth_ok` and `reauth_prewarn`, which drive both strips.
- **The paused queue:** `WorkQueue._wait_for_auth()` in `queue.py` polls
  `_reauth_needed()` every `auth_recheck_interval_seconds` and resumes on
  its own once the file shows a live grant. `AuthWatcher` resets its push
  state when the phase returns to OK. So nothing needs to be told that a
  login happened.
- **Routes** go on `public_app` in `app.py` with
  `Depends(require_device_token)`, which keeps them off the internal
  socket the sandbox can reach. Add both to `tests/test_public_surface.py`,
  which pins the public surface. Bodies fall under `BodyLimitMiddleware`'s
  small default cap, which is plenty.

The runner:

- **Start:** `asyncio.create_subprocess_exec(settings.claude_bin, "auth",
  "login", stdin=PIPE, stdout=PIPE, stderr=STDOUT, env=_scrubbed_env())`.
  Read lines until one contains an `https://` URL; the probe saw
  `If the browser didn't open, visit: https://claude.com/cai/oauth/authorize?...`.
  Only accept a URL whose host is `claude.com`, `claude.ai` or
  `anthropic.com` (or a subdomain), so a changed CLI or a surprise
  can't send the phone somewhere else. If no URL arrives within ~20 s,
  kill it and return an error that includes nothing from the output but a
  fixed message. The "Opening browser to sign in…" line is harmless; on a
  headless box there is no browser to open.
- **One at a time.** A module-level slot holds the process, its
  `login_id` (`secrets.token_urlsafe`) and its start time. A new start
  kills the old one. A finish with a stale id is a 404.
- **Finish:** take `code`, strip it, refuse anything empty, over ~1 KB,
  or containing a newline or control character. Write `code + "\n"`,
  close stdin, wait up to ~60 s for exit.
- **Success** is the exit code 0 **and** `auth_monitor.get_status()` now
  reporting a grant whose `refresh_token_expires_at` is later than the
  one read at start (or present where none was). Either alone isn't
  proof. On failure, `detail` is the CLI's last non-empty output line,
  which the probe showed is a plain sentence ("Login successful." on the
  good path). Check it can't contain the code before passing it on; if
  unsure, send a fixed message instead.
- **Timeout:** kill a login that hasn't finished ten minutes after start.
- **Don't hold the queue.** A `-p` turn may run while the CLI rewrites
  `.credentials.json`. Several CLI processes sharing one login is ordinary
  Claude Code use (an interactive session beside a `-p` one), and the CLI
  writes the file itself. Building a hold for it is machinery for an
  unmeasured race; revisit only if a turn is seen to fail across a login.

### Rules

- **The code is never stored or logged**: not in the transcript, the
  activity log, the journal, an exception message or a crash report, and
  it never reaches the agent. Grep the log calls in the new module for
  `code` before review. The URL is fine to log at debug; it carries no
  secret, only a PKCE challenge and state.
- Only a device paired to that instance can start it. On Taylor's
  instance that is Taylor's phone, which is the point: Mike is out of the
  loop.

### Clients, in detail

Both clients ship together (CLAUDE.md, "done only when both clients have
it").

- **iOS:** the strip is `ChatView.swift` (the private `ChatStatus`
  enum's `.reauthNeeded` / `.reauthPrewarn` cases, their text and colours,
  near the end of the file); its state is `ChatStore.reauthNeeded` /
  `reauthPrewarn`, set from `/health`. Add the button to those two cases
  only, a sheet view for steps 3–5, and two calls in `Networking/APIClient.swift`, beside `health()`. Run
  `xcodegen generate` if you add a file, and check the test count moves.
- **web/:** the strip text is `web/src/lib/statusStrip.ts`; `Chat.tsx`
  passes `reauthNeeded` / `reauthPrewarn` through. Same button, a sheet in
  the existing modal style, and the two calls in `web/src/lib/api.ts`. Keep
  `login_id` in `sessionStorage` while the sheet is open: on Android the
  browser trip can push the PWA out of memory, and coming back to an empty
  sheet means starting over.
- **The contract:** update STA-2/STA-3 in `docs/chat-ux-contract.md` (the
  strip's wording and the new button).
- Wording lives in the apps; the server sends `ok` and `detail` only.

### Tests

- **Server, test first.** Follow `tests/conftest.py`'s fake-claude pattern
  (stubs are real executables, since the runner execs `claude_bin`): a fake
  that prints the two lines the probe saw, reads a line from stdin, and on
  a known code writes a `.credentials.json` with a later
  `refreshTokenExpiresAt` and exits 0. Cases: URL returned; non-allowlisted
  URL refused; no URL → timeout error; good code → ok; wrong code (fake
  exits 1) → not ok; exit 0 without a new grant → not ok; second start kills
  the first; stale `login_id` → 404; code with a newline or over the cap →
  422; neither route reachable without a device token; the code appears in
  no log record (capture logs in the good and bad paths).
- **iOS and web:** the strip shows the button in both reauth states and
  not in the others; the sheet posts the code it was given; a failed
  finish shows the detail and keeps the sheet open.

### Shipping

- A `changes.json` entry (category: how Marlow behaves; part: both), in
  the same PR: "When Marlow's Claude sign-in runs out, you can sign in
  again from the app."
- `/code-review high` and `/security-review` (it handles a credential and
  adds two routes).
- No identity change: the agent never sees this.
- Try it on Mike's box first (pre-warn is enough to test, no need to wait
  for expiry), then Taylor's before her next expiry, about a month
  after the December 2026 re-login.

### The probe: passed (2026-12-20, CLI 2.1.301, on Mike's box)

Run as the instance user from Mike's own shell, with a scratch HOME and a
scrubbed env, through a small Python script that started
`claude auth login` with stdin and stdout as pipes, exactly as the server
would. Findings:

- **No terminal needed.** With stdout a pipe, the CLI printed "If the
  browser didn't open, visit:" and the `claude.com` authorize URL on its
  own line. Read the URL from that line.
- **The code goes in on stdin.** It waits at "Paste code here if
  prompted >"; one line written to stdin and stdin closed gave
  "Login successful." and exit 0.
- **A full login.** `.credentials.json` appeared with
  `subscriptionType: pro` and `refreshTokenExpiresAt` 28 days out, the
  usual anchored grant. `claude -p` on it showed `apiKeySource: none` and
  every claude.ai connector in its init event (`pending` at init, as they
  load; the two the account never authorised said `needs-auth`), unlike a
  `setup-token` token, which lists none.
- `~/.local/bin` is not on the instance user's PATH in an SSH shell; the
  server uses the absolute path it already resolves for `claude -p`.

So the server half is a plain subprocess with pipes; no pty.

### Not this

- `claude setup-token`: a year-long token, but inference only, so no
  claude.ai connectors (probed 2026-10-17).
- An embedded web view for Anthropic's page: it hides the address bar, and
  it is the part that would look like offering Claude.ai login in our app.

## Order

1. Claude login in the app: server, iOS and `web/` together, with a
   `changes.json` entry and `/security-review`.
2. Operator push for any instance's pre-warn, so Mike knows when a login
   is due even if the user ignores the banner.
3. The slot list and Credentials section in Settings, read-only.
4. In-app renewal for pasted secrets, with Garmin as the first consumer.
5. Google copy-back in the app.
