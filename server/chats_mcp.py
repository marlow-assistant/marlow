"""Read-only WhatsApp and Messenger for Marlow: the relay inside the sandbox
(docs/tasks/marlow-for-l.md, "Messaging").

Spawned per turn by `claude -p` from invoke.py's inline --mcp-config, only on
an instance with a Beeper Server set up. It holds no token: each call goes
over the instance's Unix socket to `/internal/chats/tool`, and server/
messaging.py, outside the sandbox, asks the Beeper Server. Three tools, all
reading. There is no tool to send, react, mark read or archive, and the
client in messaging.py can only issue GETs to its read endpoints; a reply
goes from the user's own phone.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server import mcp_relay  # noqa: E402
from server.mcp_relay import tool  # noqa: E402

SERVER_INFO = {"name": "chats", "version": "1"}
ENDPOINT = "/internal/chats/tool"
# One local HTTP call per tool. It may wait for Beeper twice (messaging.py's
# 20 s each) and for voice notes being transcribed (its VOICE_BUDGET_SECONDS).
TIMEOUT_SECONDS = 90.0

_LIMIT = {"type": "integer", "minimum": 1}

TOOLS: list[dict] = [
    tool(
        "chats_list",
        "Recent WhatsApp and Messenger chats, most recent first: network, "
        "title, unread count, the last message, and for a one-to-one WhatsApp "
        "chat a link that opens it in WhatsApp. Unread voice notes are listed "
        "as their words, transcribed on this box: whole in a one-to-one chat "
        "they write in, the start otherwise. Read-only: you cannot send; a "
        "reply goes from their own phone, so offer the link.",
        {
            "unread_only": {"type": "boolean", "description": "Only chats with unread messages."},
            "network": {"type": "string", "enum": ["whatsapp", "messenger"]},
            "limit": {**_LIMIT, "maximum": 200, "description": "How many chats (default 30)."},
        },
        [],
    ),
    tool(
        "chats_read",
        "The recent messages in one chat, oldest first; voice notes as their "
        "words, transcribed on this box.",
        {
            "chat": {"type": "string", "description": "A chat id from chats_list, like !abc:server."},
            "limit": {**_LIMIT, "maximum": 100, "description": "How many messages (default 30)."},
        },
        ["chat"],
    ),
    tool(
        "chats_search",
        "Search messages across every chat for words, newest first; each hit "
        "names its chat id.",
        {
            "query": {"type": "string", "description": "Words to find, in any order."},
            "limit": {**_LIMIT, "maximum": 100},
        },
        ["query"],
    ),
]


def handle(message: Any, post: mcp_relay.Post) -> dict | None:
    return mcp_relay.handle(message, post, tools=TOOLS, endpoint=ENDPOINT, server_info=SERVER_INFO, label="Chats")


if __name__ == "__main__":
    mcp_relay.serve(handle, TIMEOUT_SECONDS)
