# Marlow for L: go-live runbook

**Status:** written 2026-12-11 for a supervised go-live with L present.
On 2026-12-12 her phone was paired and onboarded, and WhatsApp was set up.
On 2026-12-16 the Beeper token and push were both still working. On
2026-12-17 Mike set up the Google project and saved its client on the box.
**Mail and calendar remain.** Next comes a short session in person on her
main Google account: Google's security settings are done with Mike beside
her, not by text. Everything after that is over FaceTime from Canada; the
box is on Tailscale, so nothing else needs the same room. The design and the
reasons are in `marlow-for-l.md`. Delete this file once L is live and its
findings are folded back.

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
did <someone> say?" (asked first). Not yet seen: whether a one-to-one chat
comes with an `open:` link.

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

## Before the session

- **She brings the sticky note** with her new Gmail password. Google asks
  for it again before 2-Step Verification and app passwords, and on the
  calendar sign-in if Safari isn't signed in.
- **Just before you sit down**, open two terminals on the Mac, each
  `ssh marlow`:
  - Terminal 1: start `mail add` and type her address, leaving it waiting
    at `App password (not shown):`.

    ```sh
    sudo -iu l bash -c 'cd ~/marlow-server && ~/.venvs/marlow-server/bin/python -m server.mail add'
    ```

  - Terminal 2: start `gcal add`. It prints a long link and waits at
    `Address:`. Text her the link now; it doesn't expire until she uses it.

    ```sh
    sudo -iu l bash -c 'cd ~/marlow-server && ~/.venvs/marlow-server/bin/python -m server.gcal add'
    ```

## The session with L (5 to 10 minutes)

In this order. If time runs out, calendar is the one to leave for FaceTime:
it needs no security change, only a link and a copied address.

**2-Step Verification, 0 to 3 minutes.** On her phone:
myaccount.google.com/security, "How you sign in to Google". If 2-Step
Verification is on, skip ahead. If off, turn it on together: the password
from the sticky note, then her phone number and the code texted to it. App
passwords need it.

**Mail, about 2 minutes.** On her phone: myaccount.google.com/apppasswords.
She enters the password if asked, names it "Marlow", and taps Create. It
shows 16 letters once. At terminal 1 **she types them herself**; spaces
don't matter. Expect `added a1: <address> (signed in fine)`.

**Calendar, about 2 minutes.** She taps the link you texted. It should open
in Safari, not the Marlow app. She picks her main account, sees "Google
hasn't verified this app", taps Advanced, then "Go to <app name>", then
Allow. If there's a checkbox for calendar access, she ticks it. The page
then fails to load (`127.0.0.1:8765`); that's expected. Easiest in person:
she hands you the phone. Copy the whole address from Safari's address bar
and AirDrop or message it to yourself, then paste it at terminal 2 within a
few minutes. Expect `Saved c1: <address>.`

**One try each, about 1 minute**, in her app: "what's come in today?" and
"what's on this week?". Neither should ask for approval.

Anything left over goes to FaceTime.

## Later, over FaceTime

- **More Google accounts, mail.** She creates the app password as above and
  reads it out; Mike types it at `mail add`. Mike has root on the box and
  can read the stored password anyway, so this widens nothing. She can
  revoke it at the same page any time. `... -m server.mail check` tests
  every account.
- **More Google accounts, calendar.** Run `gcal add` and text her the link.
  She allows access, then on the page that fails to load, taps the address
  bar, copies the address and messages it back. Paste it while both of you
  are on the call: the code expires in minutes.
- **The rest of the tries:**
  - Mail: "read the one from X" (asks); "draft a reply" (asks; the card
    shows to, subject, body; the draft appears in her Gmail Drafts,
    threaded, not sent).
  - Calendar: "put a haircut in on Monday at 10" (asks; the card shows
    title, start, account; it appears in her Google Calendar), then move it,
    then delete it.
  - WhatsApp: does a one-to-one chat come with an `open:` link?
- **Voice on her iPhone.** One dictated message (the box transcribes it)
  and one voice-mode exchange from the home-screen app. Note how fast and
  how accurate it is on her phone (`docs/tasks/voice-mode-android.md`).
- **The next morning brief** should cover her mail and calendar and not
  mention Gmail connectors. Until mail is set up, check it doesn't complain
  about missing mail.
- **Her schedules** in Settings: Your day (when she wakes and sleeps, in her
  UK zone) and Check-ins. The 07:00 UK brief on 2026-12-16 suggests these
  are right.
- `ssh marlow journalctl -u marlow-server@l --since today | grep -i -E "error|denied|traceback"`.
- Write down what was unverified and what broke, fold it into
  `marlow-for-l.md`, and delete this runbook once she's live.
