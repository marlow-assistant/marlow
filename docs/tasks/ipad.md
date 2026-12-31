# Marlow on iPad

**Status:** in progress (2026-12-30). Part 1, the basics, shipped on iOS and
runs on Mike's iPad; the web client already had its equivalents. The standard
toolbar is next, not started. Part 2 is direction only.

Mike bought an 11-inch iPad Air (2026-12-30). The app was iPhone-only, so an
iPad ran it as a scaled-up phone. With only the device family changed it
already worked, but a reply ran as one line across the whole landscape
screen and Return on a keyboard didn't send.

## Part 1: the basics

- **Built for iPad:** `TARGETED_DEVICE_FAMILY` is `"1,2"` on the app and both
  extensions. A test reads the built bundles.
- **A readable column** (`ReadableColumn.swift`): messages, the composer and
  the cards above it stop at 720pt and centre. The web client caps its at
  820px, but an 11-inch iPad Air is exactly 820pt wide in portrait, so 720
  shortens lines there too. The scroll
  view itself stays full width, so a drag in the margin scrolls. The header's
  buttons stay in the screen's corners.
- **Return sends** on a hardware keyboard, and the field keeps focus for the
  next message. It hangs off the text field's `onSubmit`, which iPadOS calls
  for a hardware Return only: the on-screen keyboard's Return is still a new
  line, as on the phone (both seen on the iPad simulator, 2026-12-30).
  `onKeyPress` was tried first and doesn't work: iPadOS submits and drops the
  focus even when the app says it handled the key. The web client already
  sends on Return.
- **The on-screen keyboard pushes the last message up** instead of covering it,
  and lets it back down on leaving, for someone already at the bottom; older
  messages being read stay put. **Starting
  dictation leaves the keyboard as it was**: the text field is hidden under the
  level bars rather than removed, which is what dropped it. Stopping keeps it up, to
  type more; tapping send puts it away, as for typed text. Keys pressed while the
  field is hidden are undone. Both came from Mike's first try (2026-12-30) and
  apply to the phone too.
- **Rotating or resizing keeps the end of the chat in view** (`BottomPin.swift`,
  which also does the keyboard): a new width re-wraps every row, and rotating
  there and back left Mike halfway up. It also corrects a launch into a small
  window, which rested past the end.
- **The header keeps clear of the window controls** (`WindowControls.swift`):
  side by side with another app, the red/yellow/green dots sat on the lightbulb
  (Mike, 2026-12-30). In the narrowest window the avatar moves right to make
  room for the buttons. The app also declares all four iPad orientations, or a
  freeform window can shrink it like a picture.
- **Panel shortcuts** (`PanelCommands.swift`): ⌘1 Ideas, ⌘2 To-dos, ⌘3 Marlow,
  ⌘, Settings, and Escape closes a panel. They are menu commands, so iPadOS
  lists them in the menu bar and when ⌘ is held. Off while an approval, voice
  mode, the What's new card, the camera or a picker is up. Return does nothing
  under an approval either. iOS only: on the web a browser owns ⌘1
  to ⌘3.
- Text that said "this iPhone" or "this phone" says "this device".

An iPad is one more paired device. The box pushes to every paired device, so
both ring, and opening one doesn't clear the badge on the other.

**Seen working on Mike's iPad (2026-12-30):** our dictation with the keyboard
up, the camera, rotating, and resizing beside another app. The keyboard and
dictation changes are fine on his phone too. Starting our mic while Apple's is
still listening keeps the words from both.

**Not yet tried on a real iPad** (no hardware keyboard to hand, so What's new
doesn't promise Shift-Return): Shift-Return adding a line and Escape closing
a panel (the simulator's test keys never delivered either one), fast typing
straight after Return, voice mode and its download, a push, and sharing into
Marlow. Also Return on a hardware keyboard while *Apple's* dictation is still
listening: `submitDraft`'s focus drop and hop exist because that text lands
late, and Return skips both, so the last words might be lost or reappear.

## Next: Apple's standard toolbar

Its own PR (Mike, 2026-12-30), on iPad and iPhone. `PresenceHeader` is drawn
by hand, so it also has to dodge the window controls by hand. A standard
toolbar does that itself and gives glass buttons, with the messages running
full height behind it under a soft edge instead of fading out at the name.
The avatar gets smaller with "Marlow" beside it, or goes.

Start with a quick version for Mike to look at on both devices. The careful
part comes after: `BottomPin` and the scrolling count the header's height.

## Part 2: panels beside the chat

After Mike has used part 1 for a few days. To-dos, Ideas or Activity docked
beside the conversation when the window is wide, so Talk about it can put a
to-do in the composer with the list still showing; today's sheets when it is
narrow. Drag a file or photo into the chat.

- **An approval must still cover everything**, a docked panel included. Today
  that holds because `activeSheet` is nil while a request is pending
  (`ChatView`), which a docked panel wouldn't go through.
- Both clients: a desktop browser has the same empty width.
- Not planned: several windows (there is one conversation) and Pencil.
