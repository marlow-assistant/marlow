"""Google Calendar for Marlow: the relay inside the sandbox
(docs/tasks/marlow-for-l.md, "Calendar").

Spawned per turn by `claude -p` from invoke.py's inline --mcp-config, only on
an instance with calendar accounts signed in. It holds no token: each call
goes over the instance's Unix socket to `/internal/calendar/tool`, and
server/gcal.py, outside the sandbox, talks to Google. Reading is vetted;
adding, changing and deleting an event ask the user's phone each time.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server import mcp_relay  # noqa: E402
from server.mcp_relay import tool  # noqa: E402

SERVER_INFO = {"name": "calendar", "version": "1"}
ENDPOINT = "/internal/calendar/tool"
# A listing asks Google once per calendar of every account, each with the
# server's 20 s timeout; a handful of calendars is the expected case.
TIMEOUT_SECONDS = 90.0

_WHEN = ("a date like 2026-12-24 for all day, or a local time like 2026-12-24T09:30 in the "
         "user's timezone")
_ID = {"type": "string", "description": "An event id from cal_events, like c1:you@gmail.com:abc123."}
_TITLE = {"type": "string", "description": "The event's current title, exactly as cal_events showed it."}
_NOTIFY = {"type": "boolean", "description": "Email the guests about it (default false)."}
_ALL = {"type": "boolean", "description": "Needed when id is a whole repeating series rather than one "
        "occurrence: acts on every occurrence."}
_ATTENDEES = {"type": "array", "items": {"type": "string"},
              "description": "Plain email addresses. Each is sent an invitation."}

TOOLS: list[dict] = [
    tool("cal_accounts", "The user's calendar accounts (an id like c1 and the address) and each "
         "account's calendars.", {}, []),
    tool("cal_events", "Events across all the user's calendars, in time order: id, title, when, "
         "calendar, place and guests. Defaults to the next 7 days from today.",
         {"from": {"type": "string", "description": "First day, like 2026-12-24."},
          "to": {"type": "string", "description": "Last day, inclusive."},
          "query": {"type": "string", "description": "Words to find in titles, places, descriptions, guests."}},
         []),
    tool("cal_create", "Add an event to the user's calendar. Asks the user first. With attendees, "
         "Google emails each an invitation; without, nobody is told.",
         {"summary": {"type": "string"}, "start": {"type": "string", "description": _WHEN},
          "end": {"type": "string", "description": "Same form as start; default an hour later, or the "
                  "same day for all day. Inclusive for all-day."},
          "account": {"type": "string", "description": "c1 or its address; needed with several accounts."},
          "calendar": {"type": "string", "description": "A calendar id from cal_accounts; default the "
                       "account's main calendar."},
          "location": {"type": "string"}, "description": {"type": "string"}, "attendees": _ATTENDEES},
         ["summary", "start"]),
    tool("cal_update", "Change an event. Asks the user first. Give only what changes; a new start "
         "alone keeps the event's length.",
         {"id": _ID, "event_title": _TITLE, "summary": {"type": "string", "description": "A new title."},
          "start": {"type": "string", "description": _WHEN}, "end": {"type": "string"},
          "location": {"type": "string"}, "description": {"type": "string"},
          "attendees": {**_ATTENDEES, "description": "Replaces the guest list."}, "notify_guests": _NOTIFY,
          "all_occurrences": _ALL},
         ["id", "event_title"]),
    tool("cal_delete", "Delete an event. Asks the user first.",
         {"id": _ID, "event_title": _TITLE, "notify_guests": _NOTIFY, "all_occurrences": _ALL},
         ["id", "event_title"]),
]


def handle(message: Any, post: mcp_relay.Post) -> dict | None:
    return mcp_relay.handle(message, post, tools=TOOLS, endpoint=ENDPOINT, server_info=SERVER_INFO,
                            label="Calendar")


if __name__ == "__main__":
    mcp_relay.serve(handle, TIMEOUT_SECONDS)
