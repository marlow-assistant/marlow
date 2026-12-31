# The Today widget

**Status:** built on iOS (2026-12-31), waiting for Mike to try it. iPhone and
iPad only: a web app can't put a widget on the Home Screen, so the web client
has no equivalent (Mike, 2026-12-31).

Mike asked for it as part of making Marlow at home on an iPad (`ipad.md`): what's
next, without opening the app.

## What it shows

- **Home Screen, small, medium and large:** open to-dos, whatever is due today or
  overdue first, then the rest. Both parts keep the order Mike put the list in.
  Snoozed, suggested and done ones are left out. Medium and large add Marlow's top
  idea: the spotlight one, else the first in the panel.
- **Lock Screen, one round one:** how many to-dos are due today or overdue. No
  titles, because anyone can read a Lock Screen.
- **Marlow's face** in the top right corner, the one chosen in Settings: an iPad
  doesn't print the app's name under a widget (Mike, 2026-12-31). No name beside
  it, because an iPhone does. The app saves a small copy for the widget.
- **Marlow can explain it**: `identity/APP.md` says how to add it and what it shows.
- **A tap** opens the To-dos or Ideas panel. It can't tick anything off yet.

## How it works

- **It fetches for itself** (`TodayFeed.swift`), like the share sheet: a separate
  process with the shared copy of the token and the App Group's server address.
  The app doesn't hand it data; it only asks iOS to refresh it when Marlow leaves
  the screen (iOS throttles requests made while it is in front). In a smaller iPad window that
  moment never comes: Home slides Marlow aside and it still counts as in front, so
  a to-do ticked there can stay on the widget until its next refresh. Otherwise iOS refreshes it about every half hour, or less often if
  it is rationing, and only when the box can be reached, so Tailscale has to be on.
- **The last answer is kept** in the App Group for when the box can't be reached.
  To-dos and ideas are kept separately, so one failing doesn't cost the other.
  Unpairing deletes it, and so does the box refusing the token, so a phone that has
  been shut out stops showing the list at its next refresh.
- **It redraws without fetching** at midnight and when a timed to-do falls due or a
  snooze ends, so "Tomorrow" and "Overdue" stay right in between.
- **The words are the panel's**: `TodoFormat` and `IdeaFormat` are compiled into
  both.
- **Links** use a scheme that is not registered. iOS hands a widget's link to its own
  app, so no web page or other app can use it.

Seen on the iPad simulator against the dev server (2026-12-31): fetching, both taps,
a cold launch from a tap, a tick showing after leaving a full-screen Marlow, the kept
list with the server off, a to-do turning overdue, medium and large at two text
sizes and in dark mode.
Not seen: a real device, the small one with real data, the Lock Screen one, StandBy.

StandBy, on a charging iPhone, can show the small one with its titles while locked,
if someone adds it there. iOS hides the titles when widgets are turned off for a
locked phone.
