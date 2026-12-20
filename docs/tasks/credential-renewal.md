# Credential renewal from the apps

**Status:** idea, not started (Mike, 2026-12-20). Nothing to build until
Mike picks a direction. The Claude login stays in the CLI under design §7
principle 2, which the terms back (re-read 2026-12-20).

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

## The shape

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

## The Claude login: blocked by principle 2

Design §7 principle 2: *"Sign-in only through Anthropic's own flow, in the
CLI. No in-app login relay that carries the login code through Marlow."*
That rules out the one renewal that hurts most.

Mechanically it would be easy now: the CLI (2.1.323) has a plain
`claude auth login` subcommand, so the server could run it, send the app
Anthropic's URL to open in the system browser (Anthropic's own page, the
user's own account), and feed the pasted code to its stdin. No TUI
scraping, and the binary is unmodified. But the code would pass through
Marlow, which is exactly what the principle forbids.

**The terms do say it (re-read 2026-12-20).** The Claude Code legal page,
"Authentication and credential use", says sign-in "must complete through
Anthropic's own flow", and that developers "may not collect, store, or
intermediate" Claude.ai credentials or session tokens. It also says third
parties may not "offer Claude.ai login into their own applications". The
same page allows an end user to sign in to the unmodified binary with their
own subscription, hosted by a platform. Nothing addresses relaying the
login code specifically.

The relay above is user-driven: the user signs in on Anthropic's page and
copies the code. But the code would cross Marlow's API and server code to
reach the CLI, and a "Sign in to Claude" screen in the Marlow app looks
like offering Claude.ai login in our own app. Read literally, that is
intermediating. Texting the code to Mike is not, because none of our code
touches it. So principle 2 stands. The page's advice for a specific use
case is to contact Anthropic. That is the route if Mike wants this.

**Within the principle:**

- **Operator push** (point 4 above).
- **The user runs the CLI themselves, over SSH from their phone.** An SSH
  app on their phone, and a key in the instance user's `authorized_keys`
  restricted to `command="claude auth login"`, with no pty forwarding or
  port forwarding. They open Anthropic's link, sign in, and paste the code
  into the CLI. Mike isn't in the loop, and none of Marlow touches the
  code. It needs no Marlow code, only a setup step per instance and a line
  in the banner's wording. Unproven: whether `auth login` reads the code
  cleanly without a full terminal, and how readable it is in a phone SSH
  client. Try it on Taylor's instance before the next expiry.
- `claude setup-token` doesn't help: a year-long token, but inference only,
  so no claude.ai connectors (probed 2026-10-17). The authentication docs
  also present it for the account owner's own CI and scripts.

## Order, if built

1. Operator push for any instance's Claude pre-warn. Small, server only
   plus a push type both clients already render.
2. The slot list and Settings section, read-only, on both clients.
3. In-app renewal for pasted secrets, with Garmin as the first consumer.
4. Google copy-back in the app.
5. The Claude login in the app, only with Anthropic's agreement. Meanwhile,
   SSH with the restricted key, which can be done before any of the above.
