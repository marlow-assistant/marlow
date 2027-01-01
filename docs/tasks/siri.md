# "Hey Siri, ask Marlow"

**Status:** a test build for Mike's phone (2027-01-01), not shipped. iPhone and
iPad only: a web app can't offer Siri an action.

Mike wants to call out "Hey Siri…" across the room and get an answer from Marlow.

## How it works

`AskMarlowIntent` is an App Shortcut. "Hey Siri, ask Marlow" makes Siri ask what
to say; the words go to the box as an ordinary message marked `spoken`, and Siri
reads the reply. It waits 24 seconds (`SiriAsk`), because iOS stops a background
action at about 30. A later answer comes as the usual notification.

- **Two steps, not one breath.** A shortcut's phrase can't hold free wording. iOS
  27.3 adds a kind of action that reportedly can (`@AppIntent(.tool)`), but it needs
  Apple Intelligence, which Mike's iPhone 14 Pro can't run; his iPad can. Adding
  one is also reported to hide every App Shortcut from Siri, so it isn't in this
  build.
- **Works while locked** (Mike, 2027-01-01). Siri's voice recognition keeps most
  other people out but isn't a lock: a similar voice, or the side button, gets
  through. An approval still has to be answered in the app.
- **Siri hears the question**, so Apple handles those words, unlike our own
  dictation.
- **No location is sent**, and the box reads that as "no location now", so it
  forgets this device's until the next message from the app. Fix before shipping.

## What the phone has to answer

1. Does Siri recognise "ask Marlow", and hear the name right?
2. Does it work locked, over Tailscale?
3. How long does Siri wait before it gives up?

`SiriTrace` keeps times and outcomes, no words, in the app's
`Library/Application Support/siri-trace.log`. Remove it before shipping.
