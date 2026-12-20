"""Marlow's Garmin tools and the clients' status (docs/tasks/garmin-sync.md,
"The MCP server" and "Both clients").

The tools only read the store a sync pass wrote; nothing here reaches Garmin.
server/garmin_mcp.py relays them from inside the turn's sandbox over the
internal socket, where the store is hidden.

FRESHNESS IN EVERY ANSWER. Each one says when the box last checked Garmin,
the newest activity it has, and whether the key works, so a 6pm "did you run
yet?" can tell "nothing since the 5pm check" from "you haven't run". A missing
run is a question, not a verdict (Mike, 2026-12-19).
"""
from __future__ import annotations

import json
import statistics
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Any, Callable

from server import garmin, garmin_store, garmin_sync

DEFAULT_DAYS = 7
DEFAULT_ACTIVITY_DAYS = 14
MAX_RANGE_DAYS = 92


class ToolError(Exception):
    pass


def _store() -> garmin_store.Store:
    return garmin_store.store


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _zone() -> tzinfo:
    from server.todos import user_zone

    return user_zone()


def _local(stamp: Any, zone: tzinfo) -> str | None:
    try:
        return datetime.fromisoformat(stamp).astimezone(zone).isoformat(timespec="seconds")
    except (TypeError, ValueError):
        return None


def _key_status(state: dict) -> str:
    if garmin.load_key() is None:
        return "missing"
    return "rejected" if state.get("error") == "key_rejected" else "ok"


def _sync(state: dict, zone: tzinfo) -> dict:
    out: dict = {"key": _key_status(state)}
    for key in ("last_check", "paused_until"):
        if state.get(key):
            out[key] = _local(state[key], zone)
    if state.get("newest_activity"):
        out["newest_activity"] = state["newest_activity"]
    if state.get("error") and state["error"] != "key_rejected":
        out["error"] = state["error"]
    out["now"] = _now().astimezone(zone).isoformat(timespec="seconds")
    return out


def _day(value: Any, name: str) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ToolError(f"{name} must be a date like 2026-12-18") from None


def _range(args: dict, default_days: int, today: date) -> tuple[str, str]:
    end = _day(args["to"], "to") if args.get("to") else today
    start = _day(args["from"], "from") if args.get("from") else end - timedelta(days=default_days)
    if start > end:
        raise ToolError("from is after to")
    if (end - start).days > MAX_RANGE_DAYS:
        raise ToolError(f"at most {MAX_RANGE_DAYS} days at a time; older months are in garmin_months")
    return start.isoformat(), end.isoformat()


def _dated(day: str, sleep: dict) -> dict:
    """A night stored with bare clock times (before 2026-12-20), dated: wake
    on the date it is filed under, bed that day if earlier, else the day
    before. Those nights age out of the detail by 2027-03-20."""
    bed, wake = sleep.get("bed"), sleep.get("wake")
    if not (isinstance(bed, str) and isinstance(wake, str) and len(bed) == 5 and len(wake) == 5):
        return sleep
    bed_day = day if bed <= wake else (date.fromisoformat(day) - timedelta(days=1)).isoformat()
    return {**sleep, "bed": f"{bed_day}T{bed}", "wake": f"{day}T{wake}"}


# A median needs at least this many days in its 28 to mean anything.
MIN_BASELINE_DAYS = 7


def _median(values: list[float]) -> float | None:
    return statistics.median(values) if len(values) >= MIN_BASELINE_DAYS else None


def _trends(store: garmin_store.Store, end: date) -> dict:
    """As of `end`: 28-day medians, Garmin's own HRV range, the VO2 max trend
    and Garmin's training load summed over 7 and 28 days. Worked out here
    from what is stored, so Marlow compares against the person's normal
    rather than eyeballing a week (Mike, 2026-12-20)."""
    out: dict = {"as_of": end.isoformat()}
    window = store.days((end - timedelta(days=27)).isoformat(), end.isoformat())
    medians: dict = {}
    for key, path, digits in (("resting_hr", ("resting_hr",), 0), ("hrv", ("hrv", "last_night_avg"), 0),
                              ("sleep_min", ("sleep", "asleep_min"), 0),
                              ("breathing", ("sleep", "breathing", "avg"), 1)):
        values = [v for v in (garmin_store._dig(d, path) for d in window) if v is not None]
        median = _median(values)
        if median is not None:
            medians[key] = round(median, 1) if digits else int(round(median))
    if medians:
        out["median_28d"] = medians
    for d in reversed(window):
        hrv = d.get("hrv")
        if isinstance(hrv, dict) and isinstance(hrv.get("baseline"), dict):
            out["hrv_garmin_range"] = hrv["baseline"]
            break
    vo2 = {d["date"]: d["vo2max"] for d in store.days((end - timedelta(days=104)).isoformat(), end.isoformat())
           if isinstance(d.get("vo2max"), (int, float))}

    def vo2_near(target: date) -> float | None:
        # The reading nearest `target` within a fortnight either side: VO2
        # max only has a date when Garmin updated it, and 90 days back the
        # days before `target` are already folded into months (review,
        # 2026-12-20).
        for offset in range(14):
            for day in (target - timedelta(days=offset), target + timedelta(days=offset)):
                value = vo2.get(day.isoformat())
                if value is not None and day.isoformat() <= latest_day:
                    return value
        return None

    latest_day = max((d for d in vo2 if d <= end.isoformat()), default=None)
    if latest_day is not None:
        latest = vo2[latest_day]
        trend: dict = {"latest": latest, "on": latest_day}
        for key, days_back in (("change_30d", 30), ("change_90d", 90)):
            before = vo2_near(end - timedelta(days=days_back))
            if before is not None:
                trend[key] = round(latest - before, 1)
        out["vo2max"] = trend

    def load(days: int) -> float:
        chosen = store.activities((end - timedelta(days=days - 1)).isoformat(), end.isoformat())
        return round(sum(a["training_load"] for a in chosen if isinstance(a.get("training_load"), (int, float))), 1)

    # Recovery: the watch's whole-body figure from the latest workout that
    # carries one (one logged in another app carries none), counted down
    # from when it ended, in the user's wall clock like `start` (Mike,
    # 2026-12-20).
    now_local = _now().astimezone(_zone()).replace(tzinfo=None)
    recent = store.activities((now_local.date() - timedelta(days=30)).isoformat(), now_local.date().isoformat())
    ended_at = []
    for a in recent:
        try:
            start = datetime.fromisoformat(a["start"])
        except (KeyError, TypeError, ValueError):
            continue
        duration = a.get("duration_s") if isinstance(a.get("duration_s"), (int, float)) else 0
        ended_at.append((start + timedelta(seconds=duration), a))
    with_recovery = [(t, a) for t, a in ended_at if isinstance(a.get("recovery_h"), (int, float))]
    if with_recovery:
        ended, latest = max(with_recovery, key=lambda pair: pair[0])
        since_h = (now_local - ended).total_seconds() / 3600
        out["recovery"] = {"after": latest.get("type", "unknown"), "ended": ended.isoformat(timespec="seconds"),
                           "recovery_h": latest["recovery_h"],
                           "left_h": round(max(0.0, latest["recovery_h"] - since_h), 1)}
    if ended_at:
        newest = max(t for t, _ in ended_at)
        out["days_since_workout"] = (now_local.date() - newest.date()).days

    last_28 = load(28)
    out["training_load"] = {"last_7d": load(7), "last_28d": last_28}
    # Only once workouts are stored from 28 days back: a first week's sync
    # divided by four reads as a fourfold build-up (review, 2026-12-20).
    oldest = store.oldest_activity()
    if oldest is not None and oldest <= (end - timedelta(days=27)).isoformat():
        out["training_load"]["weekly_avg_28d"] = round(last_28 / 4, 1)
    return out


def _tool_days(args: dict, store: garmin_store.Store, today: date) -> dict:
    start, end = _range(args, DEFAULT_DAYS, today)
    days = store.days(start, end)
    for d in days:
        if isinstance(d.get("sleep"), dict):
            d["sleep"] = _dated(d["date"], d["sleep"])
    return {"days": days, "trends": _trends(store, date.fromisoformat(end))}


def _tool_activities(args: dict, store: garmin_store.Store, today: date) -> dict:
    start, end = _range(args, DEFAULT_ACTIVITY_DAYS, today)
    chosen = store.activities(start, end)
    kind = args.get("type")
    if isinstance(kind, str) and kind:
        chosen = [a for a in chosen if a.get("type") == kind]
    return {"activities": chosen}


def _month(value: Any, name: str) -> str:
    if not (isinstance(value, str) and len(value) == 7):
        raise ToolError(f"{name} must be a month like 2026-08")
    _day(value + "-01", name)
    return value


def _tool_months(args: dict, store: garmin_store.Store, today: date) -> dict:
    start = _month(args["from"], "from") if args.get("from") else "0000-00"
    end = _month(args["to"], "to") if args.get("to") else "9999-99"
    return {"months": store.months(start, end)}


_TOOLS: dict[str, Callable[[dict, garmin_store.Store, date], dict]] = {
    "garmin_days": _tool_days,
    "garmin_activities": _tool_activities,
    "garmin_months": _tool_months,
}


def call(name: Any, arguments: Any) -> tuple[str, bool]:
    """One tool call -> (text for the model, is_error). Never raises."""
    if name not in _TOOLS:
        return f"Garmin error: no tool {name!r}.", True
    store, zone = _store(), _zone()
    today = _now().astimezone(zone).date()
    try:
        answer = _TOOLS[name](arguments if isinstance(arguments, dict) else {}, store, today)
    except ToolError as e:
        return f"Garmin error: {e}.", True
    return json.dumps({"sync": _sync(store.state(), zone), **answer}, separators=(",", ":")), False


# --- the clients ---------------------------------------------------------------

def status() -> dict:
    """Facts for the Settings section on both clients; they do the wording."""
    store = _store()
    state = store.state()
    return {
        "key": _key_status(state),
        "last_check": state.get("last_check"),
        "last_ok": state.get("last_ok"),
        "newest_activity": state.get("newest_activity"),
        "error": state.get("error") if state.get("error") != "key_rejected" else None,
        "paused_until": state.get("paused_until"),
        # Set by `python -m server.garmin backfill` while it runs.
        "backfilling": garmin_sync.backfilling(state, _now()) is not None,
        "backfill_started": garmin_sync.backfilling(state, _now()),
        "stored": store.counts(),
    }


def turn_off() -> None:
    """"Turn off and delete": the stored data and the key. Adding a key again
    is done on the box (`python -m server.garmin add`)."""
    # Under the store's lock, so a pass in flight writes nothing back.
    _store().wipe(also=garmin.remove_key)
