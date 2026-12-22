"""The Garmin tools for Marlow: a stdio MCP server that relays every call to
the server's internal API (docs/tasks/garmin-sync.md, "The MCP server").

THIS PROCESS HOLDS NO KEY AND READS NO FILE. It runs inside the turn's
sandbox, where the data dir holding the key and the store is an empty tmpfs.
It offers the tool schemas, POSTs each call to `/internal/garmin/tool` over
the instance's Unix socket, and hands back the answer; server/garmin_tools.py,
outside the sandbox, reads the store a sync pass wrote. Nothing here or there
reaches Garmin: the sync does that, on its own schedule. Same shape as
server/todos_mcp.py, run the same way (`python -I <this file> --socket <path>`).

Only on an instance with a Garmin key added (invoke.py checks for the file).
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server import mcp_relay  # noqa: E402
from server.mcp_relay import tool  # noqa: E402

SERVER_INFO = {"name": "garmin", "version": "1"}
ENDPOINT = "/internal/garmin/tool"
TIMEOUT_SECONDS = 30.0

_FRESHNESS = (
    "Every answer starts with `sync`: when the box last checked Garmin, the newest activity it has, and "
    "whether the key works. A run reaches Garmin only after the watch syncs to the phone's Garmin Connect "
    "app, so a missing run may just not have synced yet."
)

# Three read tools. Nothing here can change anything on Garmin or on the box.
TOOLS: list[dict] = [
    tool(
        "garmin_days",
        "The user's daily health from their Garmin watch, one entry per local date: sleep (bed and wake "
        "as local date and time, minutes asleep and per stage, Garmin's score; a night is filed under "
        "the date the user woke, the morning it ended), resting heart rate, hourly heart rate "
        "[min, avg, max] (an hour that is missing had no reading: usually the watch was off), HRV "
        "with Garmin's own normal range for the user, breathing rate, steps, floors, calories, "
        "intensity minutes, stress, Body Battery and VO2 max, where Garmin has them. `trends`, as of "
        "the last date asked for: 28-day medians of resting heart rate, HRV, sleep and breathing (the "
        "user's normal, to compare a day against), the VO2 max change over 30 and 90 days, and "
        "Garmin's training load summed over the last 7 and 28 days (7 days well above the 28-day "
        "weekly average is a fast build-up; no average until 28 days of workouts are stored), "
        "`recovery` (the watch's whole-body recovery time from the latest workout that has one, and "
        "left_h, the hours still to go, 0 when recovered) and days_since_workout (any kind, but only "
        "workouts Garmin has: one logged in Fitbod without the watch is missing, so where Fitbod is "
        "connected check its latest strength workout before relying on this). "
        "Default: the last 7 days. At most 92 days back in "
        "detail; older is in garmin_months. " + _FRESHNESS,
        {
            "from": {"type": "string", "description": "first date, YYYY-MM-DD"},
            "to": {"type": "string", "description": "last date, YYYY-MM-DD; default today"},
        },
        [],
    ),
    tool(
        "garmin_activities",
        "The user's workouts from Garmin: type, local start, town and a rough position, duration, "
        "distance, heart rate, cadence (steps per minute), average step length (m), pace (m/s), "
        "elevation, power and time in power zones, time in HR zones, training effect with Garmin's "
        "message, Garmin's training load, VO2 max, hill-adjusted pace (gap_speed_mps), fastest 1 km, "
        "mile and 5 km within the workout, whether it set a record, per-lap splits for runs, and "
        "recovery_h, the watch's recovery time counted from when the workout ended. A workout logged "
        "in another app can show up here too, through Apple Health, sometimes beside the watch's own "
        "record of it. Where Fitbod is connected, its runs and walks are copies of these, sometimes twice "
        "or hours off: take cardio from here only. A strength session in both is one workout. "
        "Default: the last 14 days. " + _FRESHNESS,
        {
            "from": {"type": "string", "description": "first date, YYYY-MM-DD"},
            "to": {"type": "string", "description": "last date, YYYY-MM-DD; default today"},
            "type": {"type": "string", "description": "Garmin's type, like running or walking"},
        },
        [],
    ),
    tool(
        "garmin_months",
        "Monthly summaries of the user's Garmin data older than 90 days: average sleep, resting heart "
        "rate, HRV, steps, stress, Body Battery high and VO2 max, and per workout type the count, distance, time, "
        "pace (s per km), cadence and step length.",
        {
            "from": {"type": "string", "description": "first month, YYYY-MM"},
            "to": {"type": "string", "description": "last month, YYYY-MM"},
        },
        [],
    ),
]


def handle(message: Any, post: mcp_relay.Post) -> dict | None:
    return mcp_relay.handle(message, post, tools=TOOLS, endpoint=ENDPOINT, server_info=SERVER_INFO, label="Garmin")


if __name__ == "__main__":
    mcp_relay.serve(handle, TIMEOUT_SECONDS)
