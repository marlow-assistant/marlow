"""The mail tools for Marlow: a stdio MCP server that relays every call to the
server's internal API (docs/tasks/marlow-for-l.md, "Mail").

THIS PROCESS HOLDS NO PASSWORD AND OPENS NO MAILBOX. It runs inside the turn's
sandbox, where the data dir holding the app passwords is an empty tmpfs. It
offers the tool schemas, POSTs each call to `/internal/mail/tool` over the
instance's Unix socket, and hands back the answer; server/mail.py, outside the
sandbox, does the IMAP. Same shape as server/todos_mcp.py, and run the same
way (`python -I <this file> --socket <path>`, for the same reasons).

Only on an instance with mail accounts set up (invoke.py checks for the file).
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server import mcp_relay  # noqa: E402
from server.mcp_relay import tool  # noqa: E402

SERVER_INFO = {"name": "mail", "version": "1"}
ENDPOINT = "/internal/mail/tool"
# A search signs in to every account in turn; three slow IMAP servers at the
# server's 20 s connect timeout each is the worst case worth waiting for.
TIMEOUT_SECONDS = 90.0

# Three read tools and one that saves a draft. There is no tool to send,
# move, label or delete, and server/mail.py opens every mailbox read-only.
TOOLS: list[dict] = [
    tool(
        "mail_accounts",
        "The user's mail accounts: an id (like a1) and the address for each.",
        {},
        [],
    ),
    tool(
        "mail_search",
        "Search the user's mail, across all their accounts unless one is named. Lists the newest "
        "first: id, date, sender, subject, unread, and a snippet. With no query: what came in over "
        "the last two days. Gmail accounts take Gmail search syntax (from:, subject:, newer_than:7d, "
        "is:unread); other accounts match the query as plain text over the last year.",
        {
            "query": {"type": "string", "description": "search terms, plain ASCII"},
            "account": {"type": "string", "description": "an id from mail_accounts, or leave out for all"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50,
                      "description": "most messages per account, default 20"},
        },
        [],
    ),
    tool(
        "mail_read",
        "Read one message in full: headers and text. Takes an id from mail_search, like a1-1234. "
        "Doesn't mark it read.",
        {"id": {"type": "string"}},
        ["id"],
    ),
    tool(
        "mail_draft",
        "Save an email as a draft in the user's Drafts; it is NOT sent, and you can't send it. They "
        "review and send it from their mail app. Always give to (the user sees it when asked). For a "
        "reply, also give reply_to_id (from mail_search): it is threaded under the original, with a "
        "Re: subject unless you give one; reply to the sender mail_search showed. For a new email, "
        "give account and subject too. Asks the user each time.",
        {
            "body": {"type": "string", "description": "the text of the email, plain text"},
            "reply_to_id": {"type": "string", "description": "the message being replied to, like a1-1234"},
            "account": {"type": "string", "description": "which account it's from, for a new email"},
            "to": {"type": "string", "description": "addresses, comma-separated"},
            "cc": {"type": "string"},
            "subject": {"type": "string"},
        },
        ["body", "to"],
    ),
]


def handle(message: Any, post: mcp_relay.Post) -> dict | None:
    return mcp_relay.handle(message, post, tools=TOOLS, endpoint=ENDPOINT, server_info=SERVER_INFO, label="Mail")


if __name__ == "__main__":
    mcp_relay.serve(handle, TIMEOUT_SECONDS)
