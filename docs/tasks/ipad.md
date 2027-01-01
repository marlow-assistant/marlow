# Marlow on iPad

**Status:** shipped (2026-12-31). Part 1, the basics, shipped on iOS and
runs on Mike's iPad; the web client already had its equivalents. The standard
toolbar shipped on iOS the same day. Part 2, panels beside the chat, shipped on
iOS and the web client (2026-12-31). Part 3, dragging things into
the chat, and part 4, reading beside the chat, shipped on both the same day; Mike
has used both on his iPad and they work (2027-01-01).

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
  (Mike, 2026-12-30). The toolbar does this by
  itself now; voice mode's X still needs it. The app also declares all four iPad orientations, or a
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

## Apple's standard toolbar

On iPad and iPhone (`ChatToolbar.swift`, 2026-12-30). It replaced a header
drawn by hand, which had to dodge the window controls itself and faded the
messages out at the name. From Mike trying it on both devices:

- **Messages run clear to the top**, with only the buttons over them. The
  system's own edge effect draws a dimmed band with a visible lower edge, so it
  is off. A short fade stays behind the clock, where text ran through it.
- **The face is as tall as the glass buttons**, sharing a capsule with the name.
  On a phone or in a narrow window the name is left out: it crowded Ideas and
  To-dos (Mike, 2026-12-31).
  The whole capsule glows while Marlow is working.
- **The to-do count is blue**, drawn by us: the system's badge is always red,
  and this is rarely urgent.

A toolbar is drawn above everything inside its `NavigationStack`, so its
buttons stayed lit and tappable over the approval card. The stack is therefore
inside `ChatView`, with the card and voice mode outside it. Part 2 must keep
that order.

iOS only: the web client has its own header, which a browser window doesn't
crowd.

## Part 2: panels beside the chat

In a window at least 900pt wide, Ideas, To-dos, the Marlow panel and Settings
open beside the chat in a 380pt column, and you can keep typing. Narrower, they
are the sheets they were. The same on both clients (`PanelPlacement.swift`,
`web/src/app/Dock.tsx`). A phone on its side is wide enough but too short for a
list, so it keeps the sheets.

- **Each opens on its button's side** (Mike, 2026-12-30): Ideas and To-dos on
  the left, Settings on the right. Marlow's button is in the middle, and he chose
  the right. SwiftUI's `inspector` only goes on the right, so the column is ours.
- **One at a time.** Its own button closes it, as does its X.
- **Talk about it and Do it leave the list open.**
- **An approval covers everything**, the panel included, and so does voice mode:
  both are applied outside the chat and the panel. A sheet used to be dismissed
  by a request, taking its dialogs along; a docked panel isn't, so each dialog a
  panel puts up must close when `PanelDock.isCovered` goes true (Unpair, Turn off
  Garmin, the snooze picker). **A new one in any panel needs the same.**
- **A docked panel stays open while things change**, which a sheet never did. It
  fetches again when a reply ends, in an error too, and when the app comes back.
  Activity keeps the older pages already loaded.
- **Voice samples in Settings** and the chat's own sound stop each other, and no
  sample plays while the mic is on.
- **Too narrow to dock, a panel is a sheet about 80% of the height** of an iPad
  held upright (`PanelSheetSizing`). The standard form sheet used 60%, and these
  lists always scroll (Mike, 2026-12-31). The web sheet is full height already.
- **Rotating** swaps the panel for its sheet and back. On iOS those are separate
  view trees: the Marlow panel keeps its tab, but a pane opened inside Settings, a
  file opened in Memory, and a half-typed reason in Ideas are lost. The web
  client keeps them.

## Part 3: drag things into the chat

Hold a photo, file, link or selected text in another app and drop it on the chat.
On iPad that is two windows side by side; in a browser, a drag from the desktop.
Files and photos are staged like any others (same caps, same notices); a link or
text goes in the message field, under what is typed. Nothing is sent.

- **iOS** (`ChatDrop.swift`) reads a drop with the share sheet's loader
  (`ShareItemLoader`), so both give the same result. A share is loaded one item
  at a time for the extension's memory limit; **a drop must start every load
  before it waits for any**, or iPadOS lets the later items go.
- **Web** (`useChatDrop.ts`) listens on the window. A browser opens a file
  dropped anywhere on a page in that tab, which would lose the chat, so a drop on
  a panel is refused rather than ignored. A drag that starts in the page is left
  alone.
- **Refused** under an approval card, voice mode or a sheet, where it would land
  out of sight, and during a dictation, which owns the message field.

Seen on the iPad simulator (2026-12-31): Safari's address, and a photo from
Photos dropped on the message field itself. Not seen on an iPad: Mail and Files,
or several items in one drag.

## Part 4: read beside the chat

Where panels dock, a photo or file tapped in a message opens beside the chat
instead of over it, so Mike can ask about a page while looking at it. A finished
reply opens there too, from its long-press menu, to keep a table or a plan in
view while the chat moves on.

- **On the right**, in a panel's place: one at a time with the panels, so opening
  one closes the other. It gets half the window, as long as the chat keeps
  520pt: a page of text needs more than a list does.
- **Full screen** is one tap from the pane. On iPad that viewer also has Share
  and Markup.
- **iOS** (`ReadingPane.swift`) puts the system's Quick Look viewer in the pane, so
  it shows whatever a tapped file showed before: PDF, Office, text, photos.
- **Web** (`ReadingPane.tsx`) shows photos and text files. PDFs and Office files
  still download: the page's security policy blocks the browser's own PDF viewer
  (`openAttachment.ts`). Text goes in as plain text, never as a page.
- **Narrower windows and phones** are unchanged. Narrowing the window with
  something open turns the pane into a sheet.
- **Left out:** web links, which would open without Mike's Safari sign-ins, and
  Marlow's memory files, which already open in the Marlow panel.

Not planned: several windows (there is one conversation) and Pencil.
