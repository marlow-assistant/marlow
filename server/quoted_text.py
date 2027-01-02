"""Words the user selected in one of Marlow's replies, to answer just those
(docs/tasks/quote-reply.md). The client sends the words, not a message id and
a range: what is on screen is rendered markdown, which no offset into the
stored text describes."""
from __future__ import annotations

from typing import Any

# Well past a long paragraph. A selection of the whole of a very long reply is
# cut rather than refused: the message itself must always go.
MAX_CHARS = 4000


def clean(raw: Any) -> str | None:
    """The words to quote, or None for absent, blank or malformed. Never raises."""
    if not isinstance(raw, str):
        return None
    # splitlines, not "\n": it knows every character a reader could take for a
    # line break, and `context` marks each line.
    text = "\n".join(line.rstrip() for line in raw.strip().splitlines())
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS].rstrip() + "…"
    return text or None


def context(text: str) -> str:
    """What precedes the user's message in the prompt. The words were Marlow's
    but may have come from mail or a page, so every line is marked as quoted:
    none can pass for a context line of the server's own."""
    quoted = "\n".join(f"> {line}".rstrip() for line in text.splitlines())
    return f"[Quote: they selected these words in one of your messages, and their message answers them]\n{quoted}"
