# Marlow for L: go-live runbook

**Status:** written 2026-12-11 for a supervised go-live with L present.
On 2026-12-12 her phone was paired and onboarded, and WhatsApp was set up.
On 2026-12-16 the Beeper token and push were both still working. On
2026-12-17 Mike set up the Google project, then in person with L added mail
for two Google accounts and calendar for one. **What remains needs no
shared room** ("Later, over FaceTime"); the box is on Tailscale. The design
and the reasons are in `marlow-for-l.md`. Delete this file once L is live
and its findings are folded back.

## For the session guiding this

- **Mike runs every command on the box; you read and interpret.** Mail and
  calendar have never run against a real account. Expect fixes.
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
- **The box's clock is America/Edmonton (UTC−6)**, 6 hours behind L in
  winter. `devices.sh` and the journal show box time: a push at 01:00 is
  07:00 for her.
- **Fix loop.** A bug: branch from `origin/main` in a worktree, test first,
  push, and Mike deploys the branch to L's instance only:
  `sudo MARLOW_USER=l ~l/marlow-server/deploy/update.sh --branch <branch>`.
  Mike's and Taylor's instances are untouched by that. Merge after it works
  (ask first).

Box commands below run on the box (`ssh marlow` first) unless marked
**Mac**.

## Done, 2026-12-12

- Strict mode (`MARLOW_ACCOUNT_CONNECTORS=0` in
  `/etc/systemd/system/marlow-server@l.service.d/20-local.conf`) and a
  deploy of main. The unit needs a real push contact
  (`MARLOW_WEBPUSH_SUBJECT=mailto:...`): Apple refuses web push without one.
- Tailscale on her phone, with the box shared to her account. Her phone
  must keep Tailscale on to reach Marlow; push doesn't need it.
- Reset, the new `morning.md` and `week-ahead.md` copied in, paired,
  onboarded (she skipped connecting Gmail and Calendar in Claude).
- Push checked 2026-12-16: `registered`, `last push: delivered`.

**If she ever needs pairing again** (a new phone, the app deleted):

```sh
sudo -u l ~l/marlow-server/deploy/pair-device.sh "L's phone"
```

Order matters on an iPhone. The home-screen app keeps its own storage, so
pairing in Safari spends the invite and leaves the app unpaired. She scans
the first code and opens it in Safari, then Share, Add to Home Screen. Then
she opens Marlow from the home screen and taps **Scan QR code** for the
second (remotely, message her the link and she pastes it into the pairing
field). She allows notifications. Push works only from the home-screen app.
`sudo -u l ~l/marlow-server/deploy/devices.sh` shows the push state of each
device (`docs/tasks/push-status.md`).

## Done: WhatsApp through Beeper (as it actually went)

Beeper Server runs as its own user, `beeper-l`, so the agent can't reach its
files or token. Each instance on this box would get its own user and port.
**Messenger was skipped** (Mike, 2026-12-12); WhatsApp only.

```sh
sudo useradd -r -m -d /var/lib/beeper-l -s /usr/sbin/nologin beeper-l
sudo npm install -g beeper-cli          # 0.6.2 on 2026-12-12
sudo loginctl enable-linger beeper-l
sudo -u beeper-l -H bash -l
```

In that shell, as `beeper-l`:

```sh
cd ~      # setup unpacks with tar in the current directory; from mgm's home it fails EACCES
export XDG_RUNTIME_DIR=/run/user/$(id -u) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus
beeper setup --server --install --email <her Beeper address>   # the address is the flag's argument; a code is emailed
beeper targets enable                  # without the exports above: "Failed to connect to bus"
```

`setup` ends with "setup paused: initializing", which is harmless. Its
`targets enable` writes the user unit `beeper-profile-server.service`, but
the server that `setup` launched still holds the port, so the unit fails
(`EADDRINUSE`). Kill that copy, then start the unit:

```sh
pgrep -u beeper-l -af beeper-server    # the one not started by systemd
kill <pid>
systemctl --user reset-failed beeper-profile-server
systemctl --user start beeper-profile-server
beeper accounts add local-whatsapp     # QR: WhatsApp, Settings, Linked devices, Link a device
beeper chats list --json | head -c 600
beeper auth status                     # the endpoint: its port is the one to use below
```

- **Port.** The server came up on **23374**, not the documented 23373.
- **Logs** are in `~/.beeper/logs/profiles/server.log` and
  `server.err.log`, not the journal.
- **The token** is in `~/.beeper/targets/server.json`, inside `auth`, not
  in the CLI's `config.json`. Mike extracts it on his own screen and never
  puts it in chat. Then, as L's user, with the port from `auth status`:

```sh
sudo -iu l bash -c 'cd ~/marlow-server && ~/.venvs/marlow-server/bin/python -m server.messaging setup http://127.0.0.1:23374'
```

It asks for the token without echo and prints the user listening on that
port, which must be `beeper-l`. `... -m server.messaging check` lists a
chat. The token still worked after 4 days (2026-12-16); whether it ever
expires is unknown. If `check` starts failing with "refused the token",
that's the answer. The fix is then a long-lived token (the Desktop API's
"approved connections") or having setup read the CLI's file each time.

Worked in her app: "anything unread on WhatsApp?" (no approval) and "what
did <someone> say?" (asked first). One-to-one chats come with an `open:`
link that opens the chat in WhatsApp (2026-12-17).

## Done, 2026-12-17: the Google project (Mike alone)

One project serves every instance's calendar. As it went:

- console.cloud.google.com: new project; APIs & Services, Library, enable
  **Google Calendar API**.
- Google Auth Platform, Branding: app name (the consent screen shows it: "Go
  to <app name>"), Mike's email as support and developer contact. **Publish
  stays greyed out until Branding also has a home page and a privacy policy
  link**; the repo's GitHub page serves for both. No authorised domain was
  needed.
- Data access: `https://www.googleapis.com/auth/calendar`, listed as
  sensitive.
- Audience: External, then **Publish app** (In production). Testing would
  expire her sign-in every 7 days. Once published, a banner says the app
  requires verification. Ignore it and don't submit: unverified only means
  the "Google hasn't verified this app" warning and a 100-user cap.
- Clients: Create client, type **Desktop app**. Leave "Use this client for
  an AI-powered agent" unticked: that is for clients using Google's own MCP
  tools, and ours calls the Calendar API directly (`server/gcal.py`).
  Download the JSON.

**Mac:**

```sh
scp ~/Downloads/client_secret_*.json marlow:gclient.json
ssh -t marlow 'sudo install -o l -m 600 gclient.json ~l/gclient.json && rm gclient.json'
```

Box:

```sh
sudo -iu l bash -c 'cd ~/marlow-server && ~/.venvs/marlow-server/bin/python -m server.gcal client ~/gclient.json && rm ~/gclient.json'
```

It printed `Saved the Google sign-in client.` The JSON was then deleted from
Downloads, so no copy is left anywhere but the box's store.

## Done, 2026-12-17: mail and calendar, in person

How it went, for the next instance. Two terminals on the Mac, each
`ssh marlow`, started before sitting down: `mail add` waiting at the
password prompt, and `gcal add` waiting at `Address:` with its link already
texted to her (the link keeps until it's used).

```sh
sudo -iu l bash -c 'cd ~/marlow-server && ~/.venvs/marlow-server/bin/python -m server.mail add'
sudo -iu l bash -c 'cd ~/marlow-server && ~/.venvs/marlow-server/bin/python -m server.gcal add'
```

**2-Step Verification** was already on. Quickest check on an iPhone:
myaccount.google.com/signinoptions/two-step-verification in Safari.

**Mail.** She has two Google accounts: a gmail.com one and one on a Google
Workspace domain. Both took. What went wrong first, and the lessons:

- **An app password works only for the account that made it.** Safari
  falls back to the account last used, so the first app password was made
  on the gmail.com account while `mail add` was signing in as the other.
  Before tapping Create, tap the profile picture and check the address.
- **The address must be the one Google signs in with.** The Workspace one
  failed until it was spelt the way the account is (a near-miss spelling,
  or an alias, is refused the same way). The admin console, Directory,
  Users shows the primary address.
- **A Workspace address isn't @gmail.com**, so `mail add` asks for an IMAP
  host: `imap.gmail.com`. The domain's admin settings (Apps, Google
  Workspace, Gmail, End user access, POP and IMAP access) were already on.
- **Spaces in the app password don't matter**; it's 16 lower-case letters,
  no digits. Nothing echoes.
- `mail add` reported every refusal as "may have been revoked", hiding
  Google's reason. This shows it, on any machine, with nothing saved:

  ```sh
  python3 -c "import imaplib,getpass; m=imaplib.IMAP4_SSL('imap.gmail.com'); print(m.login(input('Address: '), ''.join(getpass.getpass('App password: ').split())))"
  ```

  `Invalid credentials` means the address and password don't match (wrong
  account, wrong spelling, typo); a message about IMAP means it's off for
  that mailbox (on Workspace, the user's own Gmail setting, Forwarding and
  POP/IMAP, as well as the admin's).

**Calendar.** The gmail.com account only, by choice: she doesn't use a
calendar yet. Invitations sent to the Workspace address won't show; adding
it later is one more `gcal add`. The sign-in went as written: Advanced, "Go
to <app name>", Allow, then the page that fails to load, its address copied
from Safari and pasted at `Address:`.

**Tried in her app:** "what's come in today?" (both accounts, no approval)
and "what's on this week?" (no approval). Asked about things it already
knew of, Marlow proposed seven events: seven approval cards, each tapped,
each in her Google Calendar. WhatsApp `open:` links: 124 of 125 one-to-one
chats get one, and tapping it opens the right chat.

## Later, over FaceTime

- **The Workspace calendar**, if she starts using it: run `gcal add`, text
  her the link, she picks that account and allows access, then copies the
  address of the page that fails to load and messages it back. Paste it
  while you're both on the call: the code expires in minutes.
- **A further mail account**: she creates the app password as above and
  reads it out; Mike types it at `mail add`. Mike has root on the box and
  can read the stored password anyway, so this widens nothing. She can
  revoke it at the same page any time. `... -m server.mail check` tests
  every account.
- **The rest of the tries:**
  - Mail: "read the one from X" (asks); "draft a reply" (asks; the card
    shows to, subject, body; the draft appears in her Gmail Drafts,
    threaded, not sent).
  - Calendar: move one of the new events, then delete it (each asks).
- **Voice on her iPhone.** One dictated message (the box transcribes it)
  and one voice-mode exchange from the home-screen app. Note how fast and
  how accurate it is on her phone (`docs/tasks/voice-mode-android.md`).
- **The next morning brief** should cover her mail and calendar and not
  mention Gmail connectors.
- **Her schedules** in Settings: Your day (when she wakes and sleeps, in her
  UK zone) and Check-ins. The 07:00 UK brief on 2026-12-16 suggests these
  are right.
- `ssh marlow journalctl -u marlow-server@l --since today | grep -i -E "error|denied|traceback"`.
- Write down what was unverified and what broke, fold it into
  `marlow-for-l.md`, and delete this runbook once she's live.
