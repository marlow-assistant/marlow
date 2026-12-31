# Tap a sent photo to see it full screen

**Status:** shipped on both clients 2026-11-15, tried on a box and a phone
before merging, announced in What's new (`changes.json` 29). Rewritten
2026-12-22 to say what was built; git has the original spec.

Asked for by Mike, 2026-10-24: a photo in a bubble is a thumbnail, square-cropped
in a multi-image message, and nothing showed it any larger.

## How it works

- **Tap a photo in a message**, old ones included, to see it whole on a full
  screen, and swipe between that message's photos. A grey square still
  downloading opens nothing. In a window wide enough to dock panels it opens
  beside the chat, with full screen one tap away (`ipad.md`, part 4).
- **iOS** uses the system Quick Look viewer, not the custom `ImageViewer` the
  spec asked for: swiping, zoom and sharing come with it.
  `ChatMessage.photoSlots` gives the order and `ChatStore.photoURL(filename:)`
  the file; it refuses path separators and missing files.
- **Web** has its own overlay, `web/src/app/PhotoViewer.tsx`: swipe, arrow
  keys, an "N of M" counter, and close by tap, ✕, Escape or Back. The comment
  at its top says why it pushes one history entry and why it holds a key
  rather than an index.
- **It shows the copy that was sent**, downscaled to 1568px on the long edge.
  There is no larger one to show.

Tests: `PhotoViewerTests` (iOS) and the photo tests in `web/e2e/files.spec.ts`.

## In the spec, not built

- A download button on the web. Saving there relies on the browser's own
  long-press menu, and no check of that on a real Android phone is recorded.
- A rule in `docs/chat-ux-contract.md`. The number the spec reserved, CMP-10,
  went to file staging.
