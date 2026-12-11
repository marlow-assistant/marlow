"""The stdio MCP relay shared by Marlow's own tool servers that answer on the
server side: server/mail_mcp.py and server/chats_mcp.py.

A relay runs inside the turn's sandbox, holds no secret and decides nothing.
It offers its tool schemas, POSTs each call to its `/internal/.../tool`
endpoint over the instance's Unix socket, and hands back the answer. The
server, outside the sandbox, holds the credentials and does the work.
(server/todos_mcp.py predates this module and keeps its own copy.)

Each relay runs as `python -I <file> --socket <path>`: the CLI spawns it with
cwd = the agent-writable working dir, and isolated mode keeps that directory
off sys.path. The one import of ours, the socket client, comes from this
checkout, which is the server's own code.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server.internal_client import post_json  # noqa: E402

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")

Post = Callable[[str, dict], Any]


def tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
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


def handle(message: Any, post: Post, *, tools: list[dict], endpoint: str, server_info: dict,
           label: str) -> dict | None:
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
            "serverInfo": server_info,
        })
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": tools})
    if method == "tools/call":
        name = params.get("name")
        if name not in {t["name"] for t in tools}:
            return {"jsonrpc": "2.0", "id": msg_id,
                    "error": {"code": -32602, "message": f"unknown tool {name!r}"}}
        try:
            answer = post(endpoint, {"name": name, "arguments": params.get("arguments", {})})
            text, is_error = answer["text"], answer["is_error"]
            if not isinstance(text, str) or not isinstance(is_error, bool):
                raise ValueError("malformed answer")
        except OSError as e:
            return tool_result(f"{label} error: couldn't reach the Marlow server ({e}).", True)
        except Exception as e:
            return tool_result(f"{label} error: bad answer from the server ({type(e).__name__}).", True)
        return tool_result(text, is_error)
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"unknown method {method!r}"}}


def serve(handler: Callable[[Any, Post], dict | None], timeout: float) -> None:
    """Read JSON-RPC lines from stdin until EOF, answering each on stdout."""
    argv = sys.argv[1:]
    socket_path = Path(argv[argv.index("--socket") + 1]) if "--socket" in argv[:-1] else None

    def post(path: str, body: dict) -> Any:
        if socket_path is None:
            raise OSError("no --socket given")
        return post_json(socket_path, path, body, timeout=timeout)

    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            response = handler(message, post)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()
