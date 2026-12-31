# Which device a message came from

**Status:** shipped on the server, iOS and web (2026-12-31). Mike tried it from his
iPad against his box. Not seen: the web app, or an Android tablet.

Marlow got a guide to its own app (`identity/APP.md`) but wasn't told whether it was
talking to an iPhone, an iPad or a browser, so it had to give every version of the
steps. Mike asked for the device as context (2026-12-31).

## What is sent

Each message carries `device: {"kind", "app", "wide"}`, read when the request goes
out, like the timezone and location:

- `kind`: `iphone`, `ipad`, `android` or `computer`.
- `app`: `ios` or `web`.
- `wide`: whether panels open beside the chat, the rule each client already has.

`turn_context.describe_device` turns that into a sentence in the `[Context: ...]`
line: "This message came from an iPad (the iPhone and iPad app), in a wide window."

## Decisions

- **Closed sets.** The words come from the server, never the client, because they
  go into the prompt. Anything else is dropped with a warning and the message still
  sends. An older app sends nothing, and the line then says nothing.
- **Never the device's name or model.** A name often holds a person's.
- **Per message, not remembered.** People change devices through the day. A scheduled
  job has no device, because nobody knows where its reply will be read.
- **Messages merged into one turn take the newest one's device.** It doesn't split
  them, as `spoken` does: turning an iPad shouldn't cost a second turn.
- **The share sheet sends none.** What it sends is written in another app, not in a
  Marlow window.
- **What is open on screen is not sent.** It would let "what does this mean?" work
  with a file open beside the chat, but it tells Marlow more about what someone is
  doing. Wait and see whether it is missed.
