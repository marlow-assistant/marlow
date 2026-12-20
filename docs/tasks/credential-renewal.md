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

1. The reauth banner (yellow or red, both clients) gets one button:
   **Sign in again**.
2. The app calls `POST /v1/claude-login`. The server starts
   `claude auth login` as the instance user, reads Anthropic's URL from its
   output, and returns it with a login id. One login at a time; a second
   start kills the first.
3. The app opens that URL in the system browser: Safari on iOS (not an
   in-app web view, so the address bar shows Anthropic's domain), a new tab
   on `web/`. The user signs in and Anthropic's page shows the code.
4. Back in the app, a sheet with one field and **Done**. On iOS a paste
   button (`UIPasteControl`, so no paste prompt) fills it from the
   clipboard.
5. The app sends `POST /v1/claude-login/<id>` with the code. The server
   writes it to the CLI's stdin and waits for it to exit. Success is
   `auth_monitor` reading a new `refreshTokenExpiresAt`, not the exit code.
   The reply is ok, or the CLI's last line of output on failure.
6. The banner clears on the next `/health` poll; a paused queue resumes as
   it does after an SSH login today.

That's the whole UI: a button, a browser trip, a paste. No Credentials
screen is needed for this half.

### Rules

- **The code is never stored or logged**, never in the transcript, the
  activity log or a crash report, and never reaches the agent. Body-capped
  and device-token only, like the other write endpoints.
- **The CLI runs through the module that already shells out to `claude`**
  (`invoke.py`, or one helper beside it that shares its scrubbed env), so
  there is still one place that starts the binary.
- **Hold the queue while a login runs,** at most ten minutes, then kill the
  CLI. A `-p` turn reading `.credentials.json` while the CLI rewrites it is
  a race we don't need. At pre-warn time the queue is otherwise running, so
  this matters there.
- Only a device paired to that instance can start it. On Taylor's
  instance that is Taylor's phone, which is the point: Mike is out of the
  loop.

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
