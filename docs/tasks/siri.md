# "Hey Siri, ask Marlow"

**Status:** a test build for Mike's phone (2027-01-01), not shipped. iPhone and
iPad only: a web app can't offer Siri an action.

Mike wants to call out "Hey Siri…" across the room and get an answer from Marlow.

## How it works

`AskMarlowIntent` is an App Shortcut. "Hey Siri, ask Marlow" makes Siri ask what
to say; the words go to the box as an ordinary message marked `spoken: "siri"`,
and Siri reads the reply. It waits 24 seconds (`SiriAsk`), because iOS stops a background
action at about 30. A later answer comes as the usual notification.

- **One breath needs Apple Intelligence.** A shortcut's phrase can't hold free
  wording. `AskMarlowTool` (`@AppIntent(.tool)`, iOS 27.3) can: Siri AI fills in the
  message from the sentence. Mike's iPad can run it; his iPhone 14 Pro can't on any
  iOS, and keeps the two-step shortcut.
- **One build for both, no detection** (being tested). An intent can't be switched on
  at run time: the compiler writes the list. Apple says adding a tool makes an app's
  shortcuts unavailable to Siri, and also that the system ignores the tool where the
  Siri AI Developer Preview isn't available. It says that of TestFlight and App Store
  installs; for a device that can't run Apple Intelligence it is our reading.
- **The tool is a developer preview.** It works in builds installed from Xcode or
  internal TestFlight, not external TestFlight or the App Store.
- **Its own instruction, not voice mode's** (`SIRI_TURN_NOTE`).
  Voice mode has Marlow open with "Checking your calendar." to fill a silence;
  Siri reads one finished reply, so that only delayed the answer (Mike, 2027-01-01).
- **Think time goes by model** (`invoke.siri_effort`, Mike 2027-01-01): Quick on Opus,
  Balanced on Sonnet, whatever Settings says. They take about the same time. If chat
  is set to another level, switching between them may rewrite part of the prompt
  cache, which costs quota.
- **Works while locked** (Mike, 2027-01-01). Siri's voice recognition keeps most
  other people out but isn't a lock: a similar voice, or the side button, gets
  through. An approval still has to be answered in the app.
- **Siri hears the question**, so Apple handles those words, unlike our own
  dictation.
- **No location is sent** (Mike, 2027-01-01): Marlow has it from the conversation. A
  message without one normally makes the box forget the device's last location; a Siri
  question doesn't, or an evening one would cost the morning brief its forecast.
- **Which device answers is Apple's choice**, by which heard best or was last raised
  or used, and a HomePod takes most requests. Nothing says a device that can do one
  breath is preferred.
- **An answer Siri read isn't also a notification** (Mike, 2027-01-01). The push for a
  Siri turn waits 5 seconds and is dropped if the reply has been fetched. So a slow
  answer, which Siri gave up on, arrives 5 seconds later than it could.

## Mike's first try (2027-01-01, iPhone 14 Pro, iOS 27.2.1)

Siri heard "ask Marlow" and showed both replies on a card, but **read neither aloud**.
Cause not known yet: first check the phone's Siri Responses setting and silent mode. iOS asked once to confirm the
shortcut. A simple question took 3.8 seconds from start to reply, a calendar one
11.4, and Siri waited for both. One breath didn't work, as expected.

With its own instruction, a broad question about a month took 5.5 seconds, with no
opening line, but it was also notified: the reason for the 5-second wait above.

**Locked, from across the room, it works and Siri reads the reply aloud.** Unlocked it
only shows the card: Siri's Automatic setting decides, and Mike is keeping it.

**One breath works on the iPad** (M4, iPadOS 27.3.1, unlocked): the log shows the tool
ran, with the reply in 4.4 seconds. No notification followed, as intended.

**Not seen:** an answer slower than 24 seconds; one breath on a locked iPad; whether the
phone keeps its shortcut with the tool in the build, now and on iOS 27.3.

`SiriTrace` keeps times and outcomes, no words, in the app's
`Library/Application Support/siri-trace.log`. Remove it before shipping.

## Parked: "Hey Marlow"

Mike asked (2027-01-01). Apple gives other apps no wake word, but iOS's own Vocal
Shortcuts (Settings > Accessibility) can run Ask Marlow on a taught phrase, with
nothing for us to build. It would be two steps, and it keeps the microphone listening,
so he parked it over battery; it may suit an iPad on a charger. Not tried. Apple
doesn't say whether it works on a locked device.
