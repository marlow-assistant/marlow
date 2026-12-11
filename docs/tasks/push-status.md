# Push status: why aren't notifications arriving?

**Status:** server and web client built 2026-12-11 (Mike: "server and web
now"). The iOS half is not started: it waits until an iOS user is far away
enough to need it (L is on the web app; `marlow-for-l.md`).

## Why

A push that never arrives fails silently, and the cause can sit in three
places, each visible somewhere different or nowhere:

- the device never allowed notifications, or turned them off later: only
  the device knows;
- the device never registered (subscribe failed, or the box refused the
  subscription): the server sees only a missing entry;
- the box sent it and the push service refused it: a journal line at best.

Taylor's push looked broken on 2026-12-10 until the pairing file showed
otherwise. With L's phone in another country, nobody can pick it up and look.

## What it does

- **The client reports** `POST /v1/device/push-state` on every launch and
  after the user turns notifications on or refuses them:
  `{client, permission, subscribed, error}`. Permission is the browser's
  value (`granted`, `denied`, `default`), iOS's (`not_determined`,
  `provisional`) or `unsupported`. The error is the exception's kind and
  message, flattened to one line of at most 200 characters by the server;
  it names the cause, never the endpoint.
- **The box records** how its last push to each device went
  (`last_push`: channel, ok, a few words of detail, when): delivered;
  refused with the status (and, for Apple's 403 under the placeholder
  contact, the fix); gone (the device must register again); timed out;
  failed with the exception's kind; or skipped because the web app was on
  screen.
- **`deploy/devices.sh`** shows both under each device, plus which
  channels it has registered (never the token or endpoint).

Both live on the device's pairing entry and go when it's revoked.

## Not done

- **iOS:** report `UNAuthorizationStatus`, whether
  `registerForRemoteNotifications` succeeded, and its error. The server
  already accepts `client: "ios"`. An app from before this shows "never
  reported its push state".
- A device that is never opened never reports: its state is as old as the
  "said" date shows.
