# Marlow for L: a third instance, with messaging

**Status: building.** The mail tools are on main, and the read-only chats
tools are built (2026-12-11); neither has run on the box yet. The Beeper
Server trial on the install-trial VM went well (2026-12-10, below). "L" is a code name for a family
member of Mike's in the UK; the repo names no one else.

## What L wants

From a conversation with Mike's Marlow, 2026-12-10:

- **Three mail accounts**, probably all Gmail.
- **WhatsApp and Facebook Messenger**, which matter most to her.
- **SMS**, which no iPhone app can read. Out.
- **Olio and Trash Nothing**, which have no API but send mail notifications,
  so mail covers them.
- The rest is what Marlow already does: reminders, a morning brief,
  calendar.
- She is wary of giving Meta her data. That rules out Meta's own assistant
  inside WhatsApp, and it argues for bridges that run on the box rather than
  on a third party's servers.

## Decided (Mike, 2026-12-10)

- **Her own instance on the box** under a new Linux user, like Taylor's
  (`install.sh --instance`). The cost and blast-radius notes in
  `friends-alpha.md` and `marlow-for-taylor.md` apply: Mike has root and can
  read everything, and she should agree to that knowingly.
- **For now, on Taylor's Claude login.** A stopgap, see Risks.
- **Our own mail MCP** in place of the claude.ai Gmail connector, which takes
  one account and would be Taylor's anyway.
- **Marlow never sends** a WhatsApp or Messenger message. A "switch to
  WhatsApp" affordance that opens the right chat is wanted instead.
- **Web first, iOS later.** Build and set up on the web client; cut over to
  the native app once it works. Web and iOS share the server transcript, so
  the cutover is pairing.

## Shape

### Claude login and connectors

Her instance signs the CLI in with Taylor's account. claude.ai connectors are
per account, so Taylor's Gmail and Calendar come along. **Deny them in L's
own policy** (`mcp__claude_ai_Gmail`, `mcp__claude_ai_Google_Calendar`, and
any others on that login): a deny in the instance's settings removes the
tool's name from the listing entirely, probed 2026-08-24. Verify after setup
by asking her Marlow to list its tools. Not `--strict-mcp-config`; see
`CLAUDE.md`.

### Mail: an IMAP MCP of our own

**Built 2026-12-11** (`server/mail.py`, `server/mail_mcp.py`), not yet on the
box. Read-only IMAP with an app password per account; 2-Step Verification
must be on for Google to offer one. Why IMAP over the Gmail API: a Google
OAuth app in Testing status has refresh tokens that expire after 7 days, and
publishing one with the restricted Gmail scopes needs a security assessment.
IMAP also takes any non-Gmail account she adds later.

- **Read-only by construction:** every mailbox opened with `EXAMINE`, every
  fetch a `BODY.PEEK`, and no command that changes mail anywhere in the
  module. The tests pin all three against a fake server that records what
  was sent.
- **Tools:** `mail_accounts`, `mail_search` (newest first across all
  accounts, or one; Gmail search syntax on Gmail accounts, searched in All
  Mail; plain text over the last year elsewhere) and `mail_read` (one
  message in full). Ids look like `a1-1234`: account, then IMAP UID.
- **Drafts (Mike, 2026-12-11: the Gmail connector can, so this should).**
  `mail_draft` saves a new email or a reply to the account's `\Drafts`
  mailbox with the `\Draft` flag: an IMAP APPEND, the module's one write.
  Gmail shows it in Drafts on every device, a reply threaded under the
  original (In-Reply-To, References, `Re:`). The recipient is always the
  `to` Marlow passes, never the original's Reply-To, so the approval card
  shows it. L sends it herself. There is
  no SMTP in the module, and a test checks the imports.
- **Policy:** the same split as Mike's Gmail connector. `mail_accounts` and
  `mail_search` (sender, subject, a snippet) are a standing grant, so the
  scheduled brief can use them; `mail_read` and `mail_draft` ask each
  time, so a scheduled run can't open a message or write a draft. The
  approval card shows a draft's to, subject and the start of its body.
  The prompt is the CLI's, though, not the server's:
  `/internal/mail/tool` answers any call that reaches the socket, so a Bash
  call that got past `bash_policy` could read a body, or save a draft, without one. Accepted
  for now, since it's her own mail; the to-do tools trust the socket the
  same way.
- **Passwords:** `~/.marlow/data/mail_accounts.json` (0600), in the data dir
  every turn's sandbox replaces with an empty tmpfs. The MCP relay inside
  the sandbox holds no password; it posts to `/internal/mail/tool` and the
  server, outside, does the IMAP.
- **Only where set up:** `invoke.py` adds the mail server to a turn only when
  that file exists, so Mike's and Taylor's instances never see it.
- **Identity:** `identity/CLAUDE.md` says that where the mail tools exist,
  they are what the brief and the check-in mean by "Gmail", and not to send
  her to claude.ai to connect mail.

To add an account, L turns on 2-Step Verification and makes an app password
(Google Account → Security → App passwords), then on the box, with her
there to type it:

```sh
sudo -iu l bash -c 'cd ~/marlow-server && ~/.venvs/marlow-server/bin/python -m server.mail add'
```

It signs in before saving anything, and asks for an IMAP host only for a
non-Gmail address. `list`, `check` and `remove a2` do what they say. If the
egress allowlist is ever turned on, it needs `imap.gmail.com:993`.

### Calendar: Google's API, read-write (Mike, 2026-12-11)

**Built 2026-12-11** (`server/gcal.py`, `server/gcal_mcp.py`), not yet on the
box. The first plan was read-only iCal; Mike wanted writes (an assistant that
can put things in the calendar is the point, and the Calendar connector
can), and iCal can never write, so calendar is built once, over the API.

- **Tools:** `cal_accounts`, `cal_events` (every calendar of every account in
  time order; a range and a search), `cal_create`, `cal_update`,
  `cal_delete`. Times in and out are in her zone.
- **Policy:** reading is vetted; every write asks, like the connector's. An
  invitation emails strangers in her name, so `cal_create` sends one only
  when it names attendees (`sendUpdates=all`, else `none`), and the card
  says so; update and delete email guests only with `notify_guests`.
- **Update and delete name the event:** they take the id and the event's
  current title, which the server checks before writing, so the card's
  "event: Dentist" is the event that changes.
- **A repeating series is refused** unless the call says `all_occurrences`,
  which the card then shows: listing gives single occurrences, and a
  series id has the same title, so a card naming one event could otherwise
  delete them all (/security-review, 2026-12-11). Still open: the card for
  `notify_guests` says guests are emailed but not who (they are on the
  event already, perhaps from someone else's invitation).
- **OAuth.** One Google Cloud project (Mike's), serving every instance. The
  device-code sign-in doesn't allow Calendar scopes, and the copy-paste
  (OOB) flow is retired, so: a Desktop client, a loopback redirect nothing
  listens on, and PKCE. `add` prints a link; she signs in on her phone; the
  page it lands on fails to load, and she copies its address back. The code
  in it is useless without the verifier, which stays on the box. The app
  stays unverified "In production": no 7-day token expiry (that is Testing
  only), a one-time "not verified" screen per account, and a lifetime cap
  of 100 users. "Personal" mode was out: it only serves the account that
  made the project.
- **Tokens** in the data dir (`calendar_accounts.json`, 0600; the client in
  `google_oauth_client.json`), only on the server side. A refresh token dies
  when she changes her Google password, as an app password does: `add`
  again replaces it.
- If the egress allowlist is ever turned on, it needs `oauth2.googleapis.com`
  and `www.googleapis.com`.

### Messaging: Beeper Server, behind a read-only MCP of ours

Beeper's official CLI (`beeper-cli` on npm) installs a headless **Beeper
Server** on `127.0.0.1:23373`, no desktop app needed. It runs the
open-source mautrix bridges **on the box** (`local-whatsapp`,
`local-facebook`), so messages go from WhatsApp or Messenger to the box and
stop there. There is a Beeper account underneath (a `beeper.com` Matrix
login, with an encrypted note-to-self room), which L should know about.

**The agent never gets the Beeper credential or the CLI.** The CLI has
`send`, `messages edit/delete`, `presence` and a raw `api` passthrough, and
`auth` has only `status` and `logout`: there is no token with limited scope,
and the CLI's `--read-only` flag is enforced by the client that sets it. So:

- The Beeper Server runs as **its own Linux user**, as a system unit with
  `User=` (the CLI's own `targets enable server` writes a systemd *user*
  unit, which needs linger to start at boot). Its data dir and token are
  out of the agent's reach.
- Marlow exposes a **read-only MCP of our own**: list chats (unread first),
  read a chat's recent messages, search. The server holds the token and
  calls the Beeper API; the agent asks, the trusted side decides. Sending is
  missing from the tool set, not switched off.
- Port 23373 is reachable by every user on the box. Without the token it is
  useless, which is why the token is the thing to guard.

**Built 2026-12-11, against Beeper's published API and a fake server; not
yet run against a real one.** `server/messaging.py` answers three tools
through the relay `server/chats_mcp.py` (which shares `server/mcp_relay.py`
with the mail relay):

- `chats_list`: recent chats, most recent first, with network, title,
  unread count and the last message; `unread_only`, `network`, `limit`.
- `chats_read`: one chat's recent messages, oldest first. The chat id is
  checked against Beeper's `!opaque:server` shape and %-quoted into the path.
- `chats_search`: Beeper's message search, each hit naming its chat.
- **Reads only, in the client too:** it issues GETs to three paths
  (`/v1/chats`, `/v1/chats/<id>/messages`, `/v1/messages/search`) and
  refuses any other, so send, edit, mark-read and `POST /v1/focus` are out
  of reach whatever the arguments.
- **The same split as mail** (Mike, 2026-12-11): `chats_list` and
  `chats_search` are vetted and show the start of each message (200
  characters); `chats_read`, a whole chat, asks each time, so a scheduled
  turn never reads one. Anyone can message her, and scheduled turns fetch
  web pages unasked, so the two grants would compound. That holds for whole
  chats only: a short message fits in its 200-character snippet, so a
  scheduled turn can still see, and fetch out, what list and search return.
  Mail's list view and the Gmail connector's carry the same risk on main
  (`_connector_comment`); the fix is the unprompted-WebFetch question across
  all three, not a chats-only change (/security-review, 2026-12-11).
- **The token only reaches the Beeper Server.** `setup` pins the uid
  listening on the port (refusing our own) and every request checks it in
  `/proc/net/tcp` first, so whoever grabs the port while Beeper is down
  gets nothing; redirects are never followed, since urllib would carry the
  token across one. `setup` prints the uid and its user: it should be the
  Beeper Server's.
- **Times** are shown in her zone (`todos.user_zone`), ordered by the full
  timestamp.
- **Token** in `~/.marlow/data/beeper.json` (0600), the data dir every
  turn's sandbox hides; `setup` checks it against the server before saving
  and accepts only a loopback URL. The server is added to a turn only where
  that file exists.
- **To try on the box**: the token is created in Beeper's settings
  (Integrations, Approved connections), or by the CLI's own login. Then, as
  `l`:

  ```bash
  sudo -iu l bash -c 'cd ~/marlow-server && ~/.venvs/marlow-server/bin/python -m server.messaging setup'
  ```

  Unverified until then: field names on real chats (`network` strings,
  `preview`, `phoneNumber` on a WhatsApp participant), and whether the
  messages endpoint's default page is enough without a `limit`.

### "Switch to WhatsApp / Messenger"

A chip on a Marlow reply that opens the native app at the right chat, in
**both clients**.

- WhatsApp single chats: `https://wa.me/<number>`. `chats_list` already
  gives one, from the other participant's `phoneNumber`, which Beeper's API
  documents on a chat's participants (unverified on a real chat; the trial
  saw it on contacts). No number, no link.
- Messenger: `https://m.me/<id>` would need a Facebook id, and Beeper's API
  documents none (2026-12-11). Open the app and name the chat, as for a
  group, unless the box shows one.
- Groups (WhatsApp has no group deep link): open the app and name the chat.
- The server sends structure (network, a link or none, the chat's title);
  the clients word and draw it.

### Clients

Web first. Before L moves to iOS, **push state must be visible remotely**:
whether permission was granted, a token registered and uploaded, and which
paired devices hold which channel. Taylor's push looked broken on
2026-12-10 until the pairing file showed otherwise, and L is in another
country. The iOS registrar fails silently today. Then a USB install while
Mike is in the UK (the dev profile lasts about a year); TestFlight for
updates after that, which means production APNs for her instance.

## Beeper trial (2026-12-10, install-trial VM, Mike's own accounts)

- `npm install -g beeper-cli` (0.6.2, `linux-arm64` on the VM; an x86_64
  build for the box is unconfirmed), `beeper setup --server --install
  --email` with an emailed code. No browser.
- `beeper accounts add whatsapp` fails as ambiguous between `whatsapp` and
  `local-whatsapp`, even though the first is an exact id. Name the local
  one. WhatsApp links by QR in the terminal.
- `local-facebook` offers two sign-ins: **Messenger Android** (username,
  password, then an SMS code) and messenger.com cookies. Android worked. It
  looks like a new phone signing in, where cookies used from another IP look
  like a stolen session. **The CLI echoed the password as it was typed**:
  whoever signs L in should clear the terminal afterwards, and L should type
  it herself.
- Chat JSON: `network`, `type`, `title`, `unreadCount`, `preview`,
  `isReadOnly`, participants. Enough for a morning summary.
- The server came back after a VM restart. `Linger=no`, so it most likely
  started on login rather than at boot; moot for the box (above).

## Risks

- **Taylor's login.** Shared Pro limits across Taylor, her Marlow and L's.
  Anthropic's consumer terms treat a Pro account as one person's, so this
  is a stopgap until L has her own plan. The monthly re-login needs
  Taylor's credentials.
- **Messenger from the box's IP.** L signs in from the UK; the bridge then
  talks to Facebook from a home IP in another country. A security
  checkpoint is likely at some point, and clearing it may need her phone or
  Mike's hands. The trial ran from a UK laptop, so it says nothing about
  this. Watch the first week.
- **WhatsApp linked device** lapses if her phone is offline about 14 days.
  Low risk.
- **Mail app passwords** are revoked when she changes her Google password.
- **Root on the box** reads her messages too. Say it to her plainly.

## Onboarding (parked, Mike 2026-12-11)

First-run setup has a step that sends the user to claude.ai to connect Gmail
and Calendar. On L's instance that is wrong (her mail and calendar are our
tools, and the Claude login is Taylor's). Not fixed: Mike supervises her
onboarding and skips that step ("skip that" marks it done). Fix it when an
unsupervised user runs without account connectors: the onboarding step and
`identity/FIRST-RUN.md` would check for our tools instead.

## On the box: Mike's checklist

In order; each part assumes the one before it. L is needed from part 3 on.
`l` is her instance's Linux user.

**1. Strict mode on her instance.**
- `sudo mkdir -p /etc/systemd/system/marlow-server@l.service.d`, then write
  `[Service]` / `Environment=MARLOW_ACCOUNT_CONNECTORS=0` to `20-local.conf`
  there (`deploy/README.md` §12 has the exact lines) and
  `sudo systemctl daemon-reload`.
- `sudo rm /opt/marlow/instances/l/policy-deny.json` (left from the deny
  list that strict mode replaced).
- Deploy: `sudo MARLOW_USER=l ~l/marlow-server/deploy/update.sh` (add
  `--branch instance-strict-mcp` if that PR isn't merged yet).
- Check `systemctl show marlow-server@l -p Environment` lists the setting,
  and the ToolSearch check in §12 says NONE.
- Try weather and a to-do from her web client.
- If the watchdog was moved aside to keep her server stopped, put
  `/etc/cron.d/marlow-watchdog-l` back.

**1b. The Google project (once, from a computer; not needed for mail).**
- console.cloud.google.com: a new project; APIs & Services, enable the
  Google Calendar API.
- OAuth consent screen: External; an app name ("Marlow") and your email;
  add the scope `https://www.googleapis.com/auth/calendar`. Then **Publish
  app** so its status is "In production" (unverified is fine; Testing would
  expire her sign-in every 7 days).
- Credentials: Create OAuth client ID, type **Desktop app**. Download its
  JSON and copy it to the box.
- As `l`: `... -m server.gcal client /path/to/client_secret_....json`, then
  delete the downloaded copy.

**2. Mail, chats and calendar code.** Once both PRs are on main, deploy main to her
instance (the command above, no `--branch`). Nothing new appears until 3 and
4 set it up.

**3. Mail, with L.** For each account:
- 2-Step Verification on, then an app password (Google Account, Security,
  App passwords). She types it; it is shown once.
- `sudo -iu l bash -c 'cd ~/marlow-server && ~/.venvs/marlow-server/bin/python -m server.mail add'`,
  which signs in before saving. `... -m server.mail check` tests them all.
- Try: "what's come in today?", then "draft a reply to that": the draft
  should appear in that account's Gmail Drafts, with an approval card first.

**3b. Calendar, with L.** For each Google account:
- `sudo -iu l bash -c 'cd ~/marlow-server && ~/.venvs/marlow-server/bin/python -m server.gcal add'`
  prints a link. Send it to L; she signs in, allows access (Google warns
  it's unverified: Advanced, then go to it), and the page fails to load.
  She sends back that page's address; paste it in.
- Try: "what's on this week?", then "put a haircut in on Monday at 10":
  the card should show it, and it should appear in her Google Calendar.

**4. Beeper, with L.**
- A system user for it: `sudo useradd -r -m -s /usr/sbin/nologin beeper`.
- Install `beeper-cli` for that user, and check first that npm has an
  x86_64 build (the trial only saw arm64).
- As `beeper`: `beeper setup --server --install --email`, with an email of
  L's for the Beeper account and its emailed code.
- The CLI writes a systemd *user* unit. Copy its `ExecStart` (from
  `systemctl --user cat`) into a system unit with `User=beeper`, enable that,
  and disable the user one, so it starts at boot without linger.
- `beeper accounts add local-whatsapp`: L scans the QR from WhatsApp, Linked
  devices.
- `beeper accounts add local-facebook`, Messenger Android: **L types her
  password** (the CLI echoes it), then the SMS code; `clear` the terminal
  after.
- The access token: **unverified how to get one headless.** Try `beeper
  auth status` and the CLI's config dir for the token it uses; Beeper's docs
  only describe creating one in the desktop app's settings.
- As `l`: `... -m server.messaging setup`, paste the token. It prints the uid
  and user it found on the port: **that must say `beeper`**. Then
  `... -m server.messaging check`.
- Tell L plainly that root on the box can read her messages.

**5. Try chats in her web client.**
- "Anything unread on WhatsApp?" (should answer with no approval).
- "What did <someone> say?" (should ask first, card titled "read a WhatsApp
  or Messenger chat").
- Tap an `open:` link from a one-to-one WhatsApp chat on a phone.

**6. Bring back for the next round.** Paste me `check`'s output and one
`chats_list` reply (shape only; no names or messages in the repo):
- the `network` strings Beeper uses,
- whether one-to-one WhatsApp chats got a link (the participant's
  `phoneNumber`),
- how many messages `chats_read` returns for a busy chat (Beeper's default
  page),
- after a week: did Messenger hit a security checkpoint?


1. Instance on the box, Taylor's login, her connectors denied; web client
   paired. Tool listing checked.
2. IMAP MCP and iCal calendar; morning brief over her three accounts.
3. Beeper Server as its own user on the box; L links WhatsApp, then
   Messenger. Watch the Facebook session for a week.
4. Read-only messaging MCP (built, not yet on the box).
5. The switch-to chip, both clients.
6. Push-state visibility; then iOS.
