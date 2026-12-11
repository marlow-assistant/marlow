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

import json
import sys
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server.internal_client import post_json  # noqa: E402

SERVER_INFO = {"name": "mail", "version": "1"}
PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
ENDPOINT = "/internal/mail/tool"
# A search signs in to every account in turn; three slow IMAP servers at the
# server's 20 s connect timeout each is the worst case worth waiting for.
TIMEOUT_SECONDS = 90.0


def _tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
    }


# Three read tools and one that saves a draft. There is no tool to send,
# move, label or delete, and server/mail.py opens every mailbox read-only.
TOOLS: list[dict] = [
    _tool(
        "mail_accounts",
        "The user's mail accounts: an id (like a1) and the address for each.",
        {},
        [],
    ),
    _tool(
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
    _tool(
        "mail_read",
        "Read one message in full: headers and text. Takes an id from mail_search, like a1-1234. "
        "Doesn't mark it read.",
        {"id": {"type": "string"}},
        ["id"],
    ),
    _tool(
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
_NAMES = frozenset(t["name"] for t in TOOLS)

Post = Callable[[str, dict], Any]


def handle(message: Any, post: Post) -> dict | None:
    """One JSON-RPC message in, one response out (None for a notification)."""
    if not isinstance(message, dict) or "id" not in message:
        return None
    msg_id, method = message["id"], message.get("method")
    params = message.get("params") if isinstance(message.get("params"), dict) else {}

    def ok(result: dict) -> dict:
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def tool_result(text: str, is_error: bool) -> dict:
        return ok({"content": [{"type": "text", "text": text}], "isError": is_error})

    if method == "initialize":
        asked = params.get("protocolVersion")
        return ok({
            "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        })
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        if name not in _NAMES:
            return {"jsonrpc": "2.0", "id": msg_id,
                    "error": {"code": -32602, "message": f"unknown tool {name!r}"}}
        try:
            answer = post(ENDPOINT, {"name": name, "arguments": params.get("arguments", {})})
            text, is_error = answer["text"], answer["is_error"]
            if not isinstance(text, str) or not isinstance(is_error, bool):
                raise ValueError("malformed answer")
        except OSError as e:
            return tool_result(f"Mail error: couldn't reach the Marlow server ({e}).", True)
        except Exception as e:
            return tool_result(f"Mail error: bad answer from the server ({type(e).__name__}).", True)
        return tool_result(text, is_error)
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"unknown method {method!r}"}}


def _socket_path(argv: list[str]) -> Path | None:
    if "--socket" in argv and argv.index("--socket") + 1 < len(argv):
        return Path(argv[argv.index("--socket") + 1])
    return None


def main() -> None:
    socket_path = _socket_path(sys.argv[1:])

    def post(path: str, body: dict) -> Any:
        if socket_path is None:
            raise OSError("no --socket given")
        return post_json(socket_path, path, body, timeout=TIMEOUT_SECONDS)

    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            response = handle(message, post)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
