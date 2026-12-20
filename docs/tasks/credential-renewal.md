# Credential renewal from the apps

**Status:** idea, not started (Mike, 2026-12-20). Nothing to build until
Mike picks a direction; the Claude login half needs his call on design §7
principle 2 first.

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

The principle was a conservative reading taken when the terms were settled
(2026-10-19), not, as far as the docs record, something the terms text
requires. Whether to revisit it is Mike's call, after re-reading the
current terms. Until then:

- **Operator push** (point 4 above) is the useful part that stays inside
  the principle.
- `claude setup-token` doesn't help: a year-long token, but inference only,
  so no claude.ai connectors (probed 2026-10-17).

## Order, if built

1. Operator push for any instance's Claude pre-warn. Small, server only
   plus a push type both clients already render.
2. The slot list and Settings section, read-only, on both clients.
3. In-app renewal for pasted secrets, with Garmin as the first consumer.
4. Google copy-back in the app.
5. The Claude login, only if principle 2 changes.
