# Marlow for L: go-live runbook

**Status:** written 2026-12-11 for a supervised go-live with L present (a
weekend visit), with a builder session stepping Mike through. The design and
the reasons are in `marlow-for-l.md`; this is the order, the commands, what
each should print, and what to do when it doesn't. Delete this file once L
is live and its findings are folded back.

## For the session guiding this

- **Mike runs every command on the box; you read and interpret.** Mike has
  had no time to try any of it: mail, chats and calendar have never run
  against a real account. Expect fixes.
- **Never ask for a secret in chat**: app passwords, the Beeper token, the
  Google client secret, the pasted-back Google address (it carries a code).
  Each command reads its secret without echo, or from a file. If one lands
  in chat anyway, say so and have it rotated.
- **Nothing real goes into the repo**: no names, addresses, chat titles,
  message text, event titles. When a fix needs a real shape, describe it.
  L's first name is on the box only; in the repo she is L.
- **Logs.** `ssh marlow` is Mike's admin user (`mgm`, in `adm`), so from his
  Mac this session can read the journal itself:
  `ssh marlow journalctl -u marlow-server@l -n 200 --no-pager`. Tool inputs
  aren't logged; tool names, permission requests and errors are.
- **Fix loop.** A bug: branch from `origin/main` in a worktree, test first,
  push, and Mike deploys the branch to L's instance only:
  `sudo MARLOW_USER=l ~l/marlow-server/deploy/update.sh --branch <branch>`.
  Mike's and Taylor's instances are untouched by that. Merge after it works
  (ask first).
- **Order matters less than presence.** Only parts 4 and 5 need L's phone
  in hand. If time is short, do those and leave the rest for remote.

## 0. Where things stand (check first)

- Merged on main: mail (IMAP), chats (Beeper), calendar (Google), the
  approval-card fix, per-instance strict mode, and push status on both
  clients. One deploy of main carries everything. Strict mode had not run
  on a box when it merged: step 1 is its first.
- L's instance was last deployed from the deny-list branch (closed unmerged),
  and may have a `policy-deny.json`. Its server may be stopped, with the
  watchdog moved aside. Check:

  ```sh
  systemctl status marlow-server@l --no-pager | head -5
  ls /etc/cron.d/marlow-watchdog-l /root/marlow-watchdog-l 2>&1
  sudo -u l git -C ~l/marlow-server log --oneline -1
  ls /opt/marlow/instances/l/
  ```

## 1. Strict mode and deploy (Mike alone; before L arrives if possible)

```sh
sudo mkdir -p /etc/systemd/system/marlow-server@l.service.d
printf '[Service]\nEnvironment=MARLOW_ACCOUNT_CONNECTORS=0\n' \
    | sudo tee /etc/systemd/system/marlow-server@l.service.d/20-local.conf
sudo systemctl daemon-reload
sudo rm -f /opt/marlow/instances/l/policy-deny.json
sudo MARLOW_USER=l ~l/marlow-server/deploy/update.sh
```

Then, if the watchdog was moved: `sudo mv /root/marlow-watchdog-l /etc/cron.d/`.

Check strict mode took (expect `NONE`; anything listed means the
connectors on Taylor's login still reach L's agent, so stop and look):

```sh
systemctl show marlow-server@l -p Environment
sudo -iu l bash -c 'cd ~ && ~/.local/bin/claude -p --strict-mcp-config "Use ToolSearch to find every tool whose name starts with mcp__claude_ai. Reply with only the exact names, or NONE." </dev/null'
```

That runs the CLI by hand with the flag; it proves the flag hides the
connectors, not that the server passes it. For that, pair Mike's browser to
L's instance (`sudo -u l ~l/marlow-server/deploy/pair-device.sh "Mike"`)
and ask Marlow: "Do you have any tools whose names start with
mcp__claude_ai?" Expect none. Then ask the weather and add a to-do: both
should work, since Marlow's own tools still load.

**Push contact address.** Apple's push service refuses every web push from a
box without a real `mailto:` (Mike's box, 2026-10-25), and L's iPhone uses
it. Check the unit has one:

```sh
systemctl show marlow-server@l -p Environment | tr ' ' '\n' | grep WEBPUSH_SUBJECT
```

Missing, or `mailto:marlow@localhost`: the installer writes it to
`15-push-contact.conf` when given `--email`; by hand, add
`Environment=MARLOW_WEBPUSH_SUBJECT=mailto:<Mike's address>` to the
`20-local.conf` drop-in above, then `daemon-reload` and restart.

## 2. Her phone reaches the box

L's instance is on Mike's box, reachable only over Tailscale (Funnel is
never on Mike's box: CLAUDE.md). So:

- L installs Tailscale on her phone and signs in with an account of her own.
- Mike shares the box with her (Tailscale admin console, Machines, the box,
  Share), and she accepts. Sharing gives her that one machine, not his
  tailnet.
- Check from her phone, with Tailscale on: the instance's address (the
  installer printed it: the box's tailnet name, port 8445) loads.

**Undecided**, raise with Mike if it bites: her phone must keep Tailscale
on to reach Marlow, and push only arrives through the browser's push
service, which doesn't need the tunnel.

## 3. Pair her phone and onboard (L present)

**First, a clean start.** Mike's test pairing in step 1 went through the
start of her onboarding, and the conversation still holds turns from before
strict mode. Just before she pairs, reset her instance (it clears the
conversation, every pairing and the onboarding record, puts her identity
back to its seed, then runs `update.sh` to reinstall the software's own
rules):

```sh
sudo MARLOW_USER=l ~l/marlow-server/scripts/reset-onboarding.sh "$(hostname)"
```

The reset puts `cron/morning.md` and `cron/week-ahead.md` back to the copies
from her install, and `update.sh` never replaces them (they are hers to
change). Her install predates the versions that use her own mail, calendar
and chats tools, so copy the current ones in once, after the reset:

```sh
sudo -u l cp ~l/marlow-server/identity/cron/morning.md ~l/marlow-server/identity/cron/week-ahead.md ~l/marlow-identity/cron/
```

Then:

```sh
sudo -u l ~l/marlow-server/deploy/pair-device.sh "L's phone"
```

It prints two QR codes and a one-use link, valid 10 minutes. The order
matters on an iPhone: the home-screen app keeps its own storage, apart from
Safari's, so pairing in Safari leaves the installed app unpaired with the
invite spent. Push on an iPhone only works from the home-screen app.

1. She scans the first code (the plain address) with the camera, opens it
   in Safari, then Share, Add to Home Screen.
2. She opens Marlow from the home screen, taps **Scan QR code**, and scans
   the second. Remotely: message her the link and she pastes it into the
   app's pairing field.
3. She allows notifications when asked.

Check push from the box, then send her a message that needs a reply and
lock her phone:

```sh
sudo -u l ~l/marlow-server/deploy/devices.sh
```

Under her phone: `notifications allowed, registered (web, ...)`, and after
a reply `last push: delivered`. Anything else names the cause
(`docs/tasks/push-status.md`). The same command answers "why didn't I get
a notification?" from anywhere later.

Onboarding starts on its own. **At the step about connecting Gmail and
Calendar in her Claude account, say "skip that"**: her mail and calendar are
our tools (parked fix: `marlow-for-l.md`, "Onboarding"). Tell her plainly:

- Marlow runs on Mike's computer; Mike (root) can read what it stores.
- It's on a borrowed Claude login for now.

## 4. WhatsApp and Messenger (L present, her phone in hand)

Beeper Server runs as its own user, so the agent can't reach its files or
token. That user is `beeper-l`, not `beeper`: each instance on this box
will want its own Beeper Server, user and port (`beeper targets add server
--port`), and L's keeps the default port. From the `beeper-cli` 0.6.2 package README (read 2026-12-11; nothing
here has run on a box):
- It ships a `linux-x64` build.
- `setup --server --install` installs and starts the server on
  127.0.0.1:23373, then signs the CLI in. That sign-in opens a browser, which
  this box lacks. `--email` signs in by emailed code instead; if that flag
  doesn't take, use `beeper auth email start --email ...`, then
  `beeper auth email response --setup-request-id <id> --code <code>`.
- `targets enable` starts the server "at login", hence the linger below.
- The CLI keeps its login under `beeper config path`; `BEEPER_ACCESS_TOKEN`
  overrides it.

```sh
sudo useradd -r -m -d /var/lib/beeper-l -s /usr/sbin/nologin beeper-l
sudo npm install -g beeper-cli
sudo loginctl enable-linger beeper-l
sudo -u beeper-l -H bash -l
```

Then, in that shell (as `beeper-l`):

```sh
beeper setup --server --install --email   # a Beeper account: L's email, then the code sent to it
beeper targets enable                     # start at boot (a user unit; linger covers boot)
beeper accounts add local-whatsapp        # QR: WhatsApp, Settings, Linked devices, Link a device
beeper accounts add local-facebook        # Messenger Android: L TYPES her password, then the SMS code
clear                                     # the CLI echoes the password
beeper chats list --json | head -c 600    # sanity: chats appear
beeper config path                        # where the CLI keeps its login
beeper auth status
```

Known from the VM trial: name the bridge (`local-whatsapp`; plain
`whatsapp` is ambiguous). Messenger from the box's IP, far from her usual
one, may hit a security checkpoint; she clears it in the Facebook app.

**The token.** The CLI's login is stored under `beeper config path`. Find
the access token in that file (Mike reads it; don't paste it in chat), then
as L's user:

```sh
sudo -iu l bash -c 'cd ~/marlow-server && ~/.venvs/marlow-server/bin/python -m server.messaging setup'
```

It asks for the token without echo, checks it, and prints the uid and user
listening on port 23373. **That must say `beeper-l`.** Then
`... -m server.messaging check`.

Unverified: whether that stored token is long-lived or an OAuth token the
CLI refreshes. If `check` fails a day later with "refused the token", that's
the answer, and the fix is to mint a long-lived one (the Desktop API's
"approved connections") or have setup read the CLI's file each time.

Try in her web client:
- "Anything unread on WhatsApp?" (no approval; previews only).
- "What did <someone> say?" (asks first: "read a WhatsApp or Messenger chat").
- A one-to-one WhatsApp chat should come with an `open:` link.

Record (shape only): the `network` strings, whether one-to-one chats got a
link (participant `phoneNumber`), and how many messages a busy chat returns.

## 5. Mail (her phone; can be remote)

For each Google account: 2-Step Verification on, then Google Account,
Security, App passwords (or myaccount.google.com/apppasswords). She makes
one named "Marlow"; it shows once.

```sh
sudo -iu l bash -c 'cd ~/marlow-server && ~/.venvs/marlow-server/bin/python -m server.mail add'
```

It asks for the address and the app password (she can type it), signs in
before saving. `... -m server.mail check` tests all.

Try: "what's come in today?" (no approval), "read the one from X" (asks),
"draft a reply" (asks; the card shows to, subject, body; the draft appears
in her Gmail Drafts, threaded, not sent).

## 6. Calendar (Mike at a computer, then her phone)

**The Google project, once** (works for every instance):
- console.cloud.google.com: new project; APIs & Services, Library, enable
  **Google Calendar API**.
- OAuth consent screen: External; app name "Marlow", Mike's email; Data
  access: add `https://www.googleapis.com/auth/calendar`. Audience:
  **Publish app** (In production). Unverified is fine; Testing would expire
  her sign-in every 7 days.
- Clients: Create client, type **Desktop app**. Download the JSON.

```sh
scp client_secret_*.json marlow:gclient.json
ssh -t marlow 'sudo install -o l -m 600 gclient.json ~l/gclient.json && rm gclient.json'
sudo -iu l bash -c 'cd ~/marlow-server && ~/.venvs/marlow-server/bin/python -m server.gcal client ~/gclient.json && rm ~/gclient.json'
```

**Each of her Google accounts:**

```sh
sudo -iu l bash -c 'cd ~/marlow-server && ~/.venvs/marlow-server/bin/python -m server.gcal add'
```

It prints a long link. Get it to her phone (message it to her). She signs
in, sees "Google hasn't verified this app": Advanced, then Go to Marlow,
then Allow. The page then fails to load (`127.0.0.1`), which is expected.
She copies that page's address and sends it back; paste it at the prompt.
It prints `Saved c1: <address>`. The code in it expires in minutes, so do
this live.

Try: "what's on this week?" (no approval), "put a haircut in on Monday at
10" (asks; the card shows title, start, account; it appears in her Google
Calendar), then move it, then delete it.

## 7. Before leaving

- Voice on her iPhone: try one dictated message (the box transcribes) and
  one voice-mode exchange from the home-screen app; note how fast and how
  accurate on her phone (`docs/tasks/voice-mode-android.md`).
- Ask Marlow for a morning brief now and check it covers her mail and
  calendar and doesn't mention Gmail connectors.
- Check her schedules in Settings: Your day (when she wakes and sleeps, in
  her UK zone) and Check-ins.
- `ssh marlow journalctl -u marlow-server@l --since today | grep -i -E "error|denied|traceback"`.
- Write down what was unverified and what broke; fold it into
  `marlow-for-l.md`, and delete this runbook once she's live.
