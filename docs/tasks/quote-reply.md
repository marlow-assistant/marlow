# Task: answer one part of a reply

**Status (2027-01-02): built on iOS and web, on a branch, in trial on Mike's box
and iPhone.** Selecting, quoting and Marlow seeing the quoted words all work there.
Also seen in the iOS simulator (dark mode, large text) and in Chrome on the Android
emulator. Desktop Chromium doesn't select on a long touch, so the phone e2e test
sets the selection itself. **Never observed:** a real Android phone, the web app
installed to a home screen, and an iPad.

## Why

Marlow's replies run long, and the answer is often to one sentence of them.
Mike asked to select that sentence and reply to it, the way other chat apps do
(2027-01-02).

## What it is

- **Hold a word** in a finished reply, stretch the handles, **Quote**. The words
  sit above the message box as a chip until the message goes or the x is
  pressed. With a mouse: drag over the words, and a Quote button appears by them.
- **The item says Quote**, not Reply: it puts the words in a message, and
  nothing is sent (Mike, 2027-01-02).
- **One quote per message** (Mike). A second replaces the first, and quoting and
  "Talk about it" on a to-do replace each other.
- **The selection happens in the chat**, not in a sheet opened from a menu.
  Mike's pattern is to select a little of a long reply and then decide.
- **The hold used to open a menu** with Copy and Read aloud. Both act on the whole
  message, so they moved into the popup and their names say so. Reading only the
  selected words aloud isn't offered: "kind of pointless" (Mike).

## How

**Wire.** `POST /v1/message` takes `quoted_text`. A malformed one is logged and
dropped, because losing the quote is better than losing the message. The
transcript row's `quote` holds `{"text": ...}`, so a reload or another device
shows it.

**Prompt** (`server/quoted_text.py`). A `[Quote: ...]` line, then the words, then
the message. Every quoted line starts with `>`. Replies repeat mail and web pages,
so quoted words can hold text made to look like one of the server's own
`[Context: ...]` lines; the prefix stops it passing for one. Cut at 4,000
characters.

**iOS** (`ReplyText`, `ReplyTextView`). SwiftUI's own text selection on iOS only
takes the whole string, so a finished reply is drawn by `UITextView`. Prose and
lists run together in one view so a selection can cross paragraphs. Two things
cost time:
- SwiftUI leaves the font's leading off a text's last line and `UITextView`
  doesn't, so a reply grew as it settled. Making the text view that
  much shorter silently dropped the last line of every reply while the height
  test passed, so it sits at full height in a shorter container (`Box`).
- A tap anywhere else clears the selection, and the expanded popup must not
  count as anywhere else: clearing it closed the popup before its item ran.
- Setting the text drops the selection, and every poll tick redraws the chat. The
  pieces are cached and compared by identity.

**Web** (`SelectionBar`). The browser does the selecting. Android shows its own
toolbar at the words, so on a touch screen ours sits over the header, where it
covers neither that nor the words. It sat over the message box first, until
Chrome on the Android emulator slid its search panel over it: holding a word in
a tab opens one.

## Limits

- A selection stops at a code block, table, quote or rule on iOS.
- Table cells aren't selectable on iOS. Holding a table opens the whole-message
  menu.
- A reply that is still arriving can't be quoted.
