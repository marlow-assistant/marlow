"""Marlow's Garmin tools and the clients' status facts (server/garmin_tools.py,
docs/tasks/garmin-sync.md, "The MCP server" and "Both clients")."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from server import garmin, garmin_mcp, garmin_store, garmin_tools

ZONE = ZoneInfo("America/Phoenix")  # UTC-7 all year: the expected strings depend on it
NOW = datetime(2026, 12, 19, 18, 0, tzinfo=timezone.utc)  # 11:00 local


@pytest.fixture
def store(tmp_path, monkeypatch) -> garmin_store.Store:
    s = garmin_store.Store(tmp_path / "garmin.json")
    monkeypatch.setattr(garmin_tools, "_store", lambda: s)
    monkeypatch.setattr(garmin_tools, "_now", lambda: NOW)
    monkeypatch.setattr(garmin_tools, "_zone", lambda: ZONE)
    monkeypatch.setattr(garmin, "key_path", lambda: tmp_path / "garmin_key.json")
    garmin.save_key("k")
    s.update_state(last_check="2026-12-19T17:00:00+00:00", last_ok="2026-12-19T17:00:00+00:00",
                   newest_activity="2026-12-18T07:05:00", key_id="abc")
    s.put_day("2026-12-18", {"steps": 9000, "_hr": True, "sleep": {"asleep_min": 420}})
    s.put_day("2026-12-12", {"steps": 100})
    s.put_activity({"id": 1, "type": "running", "start": "2026-12-18T07:05:00", "distance_m": 5000.0,
                    "laps": [{"lap": 1, "avg_cadence_spm": 171.0}]})
    s.put_activity({"id": 2, "type": "walking", "start": "2026-12-01T12:00:00"})
    return s


def answer(name: str, **arguments) -> dict:
    text, is_error = garmin_tools.call(name, arguments)
    assert not is_error, text
    return json.loads(text)


def test_days_default_to_the_last_week_and_hide_bookkeeping(store) -> None:
    out = answer("garmin_days")
    assert [d["date"] for d in out["days"]] == ["2026-12-12", "2026-12-18"]
    assert out["days"][1] == {"date": "2026-12-18", "steps": 9000, "sleep": {"asleep_min": 420}}


def test_every_answer_says_how_fresh_it_is_in_local_time(store) -> None:
    sync = answer("garmin_days")["sync"]
    assert sync == {"key": "ok", "last_check": "2026-12-19T10:00:00-07:00",
                    "newest_activity": "2026-12-18T07:05:00", "now": "2026-12-19T11:00:00-07:00"}


def test_a_dead_key_or_a_pause_is_in_the_freshness(store) -> None:
    store.update_state(error="key_rejected")
    assert answer("garmin_days")["sync"]["key"] == "rejected"
    store.update_state(error="rate_limited", paused_until="2026-12-20T07:00:00+00:00")
    sync = answer("garmin_days")["sync"]
    assert sync["key"] == "ok" and sync["paused_until"] == "2026-12-20T00:00:00-07:00"


def test_no_key_at_all_says_garmin_is_not_set_up(store, tmp_path) -> None:
    garmin.remove_key()
    assert answer("garmin_days")["sync"]["key"] == "missing"


def test_activities_default_to_two_weeks_with_laps(store) -> None:
    out = answer("garmin_activities")
    assert [a["id"] for a in out["activities"]] == [1]
    assert out["activities"][0]["laps"] == [{"lap": 1, "avg_cadence_spm": 171.0}]
    assert [a["id"] for a in answer("garmin_activities", **{"from": "2026-11-30"})["activities"]] == [2, 1]


def test_activities_can_be_one_type(store) -> None:
    assert answer("garmin_activities", **{"from": "2026-11-30", "type": "walking"})["activities"][0]["id"] == 2


def test_months_list_the_folded_summaries(store) -> None:
    store.put_day("2026-08-01", {"steps": 4000})
    store.fold(datetime(2026, 12, 19).date())
    out = answer("garmin_months", **{"from": "2026-08", "to": "2026-08"})
    assert out["months"][0]["avg"] == {"steps": 4000}


@pytest.mark.parametrize("arguments", [
    {"from": "yesterday"}, {"from": "2026-12-18", "to": "2026-12-01"}, {"from": "2025-01-01", "to": "2026-12-18"},
])
def test_bad_ranges_are_refused_with_a_reason(store, arguments) -> None:
    text, is_error = garmin_tools.call("garmin_days", arguments)
    assert is_error and text.startswith("Garmin error:")


def test_an_unknown_tool_is_refused(store) -> None:
    assert garmin_tools.call("garmin_delete", {})[1] is True


# --- the clients' status ---

def test_status_is_facts_for_the_apps_to_word(store) -> None:
    assert garmin_tools.status() == {
        "key": "ok", "last_check": "2026-12-19T17:00:00+00:00", "last_ok": "2026-12-19T17:00:00+00:00",
        "newest_activity": "2026-12-18T07:05:00", "error": None, "paused_until": None,
        "backfilling": False, "backfill_started": None, "stored": {"days": 2, "activities": 2, "months": 0},
    }


def test_status_without_a_key_or_data(store, tmp_path) -> None:
    garmin.remove_key()
    store.wipe()
    assert garmin_tools.status() == {"key": "missing", "last_check": None, "last_ok": None,
                                     "newest_activity": None, "error": None, "paused_until": None,
                                     "backfilling": False, "backfill_started": None, "stored": {"days": 0, "activities": 0, "months": 0}}


def test_turning_off_deletes_the_data_and_the_key(store) -> None:
    garmin_tools.turn_off()
    assert garmin.load_key() is None
    assert garmin_tools.status()["stored"] == {"days": 0, "activities": 0, "months": 0}


def test_status_says_while_a_backfill_is_running(store) -> None:
    store.update_state(backfilling="2026-12-20T06:50:00+00:00")
    assert garmin_tools.status()["backfilling"] is True
    # When it started, so the apps can show how long it has been running.
    assert garmin_tools.status()["backfill_started"] == "2026-12-20T06:50:00+00:00"


def test_a_backfill_mark_older_than_any_backfill_is_not_running(store) -> None:
    """A backfill killed outright (a reboot) can't clear its mark."""
    store.update_state(backfilling="2026-12-18T06:50:00+00:00")
    status = garmin_tools.status()
    assert status["backfilling"] is False and status["backfill_started"] is None


def test_a_night_stored_with_bare_clock_times_comes_back_dated(store) -> None:
    """Nights stored before bed and wake carried a date: wake is on the date the
    night is filed under, bed the same day if earlier, else the day before."""
    store.put_day("2026-12-17", {"sleep": {"bed": "23:10", "wake": "07:00"}})
    store.put_day("2026-12-16", {"sleep": {"bed": "01:40", "wake": "05:50"}})
    store.put_day("2026-12-15", {"sleep": {"bed": "2026-12-14T22:00", "wake": "2026-12-15T06:00"}})
    days = {d["date"]: d["sleep"] for d in answer("garmin_days")["days"] if "sleep" in d}
    assert days["2026-12-17"] == {"bed": "2026-12-16T23:10", "wake": "2026-12-17T07:00"}
    assert days["2026-12-16"] == {"bed": "2026-12-16T01:40", "wake": "2026-12-16T05:50"}
    assert days["2026-12-15"] == {"bed": "2026-12-14T22:00", "wake": "2026-12-15T06:00"}


def test_the_days_tool_says_a_night_is_filed_under_the_morning_it_ended() -> None:
    days = next(t for t in garmin_mcp.TOOLS if t["name"] == "garmin_days")
    assert "the date you woke" in days["description"] or "the morning" in days["description"]


def test_the_days_answer_carries_trends_as_of_its_last_day(store) -> None:
    """Baselines, Garmin's own HRV range, the VO2 max trend and training load,
    worked out on the box from what is stored (Mike, 2026-12-20)."""
    from datetime import date, timedelta

    end = date(2026, 12, 18)
    for i in range(28):
        day = (end - timedelta(days=i)).isoformat()
        store.put_day(day, {"resting_hr": 50 + i % 5, "hrv": {"last_night_avg": 40},
                            "sleep": {"asleep_min": 420, "breathing": {"avg": 14.0}}})
    store.put_day("2026-12-18", {"hrv": {"last_night_avg": 30, "baseline": {"low": 42, "high": 55}},
                                 "vo2max": 49.0})
    store.put_day("2026-11-17", {"vo2max": 48.0})
    # 84 days back: day 90 itself is the edge of the detail, and the days
    # before it are folded into months, so the reading nearest after it counts.
    store.put_day("2026-09-25", {"vo2max": 47.0})
    for n, (day, load) in enumerate((("2026-12-15", 100.0), ("2026-12-01", 80.0), ("2026-11-25", 60.0),
                                     ("2026-11-01", 999.0))):
        store.put_activity({"id": 100 + n, "type": "running", "start": f"{day}T07:00:00", "training_load": load})
    trends = answer("garmin_days", **{"from": "2026-12-12", "to": "2026-12-18"})["trends"]
    assert trends == {
        "as_of": "2026-12-18",
        "median_28d": {"resting_hr": 52, "hrv": 40, "sleep_min": 420, "breathing": 14.0},
        "hrv_garmin_range": {"low": 42, "high": 55},
        "vo2max": {"latest": 49.0, "on": "2026-12-18", "change_30d": 1.0, "change_90d": 2.0},
        "training_load": {"last_7d": 100.0, "last_28d": 240.0, "weekly_avg_28d": 60.0},
        "days_since_workout": 1,
    }


def test_trends_leave_out_what_there_is_too_little_of(store) -> None:
    trends = answer("garmin_days")["trends"]
    assert "median_28d" not in trends and "vo2max" not in trends
    # Workouts stored back only to 1 Dec: no 28-day average to compare with.
    assert trends["training_load"] == {"last_7d": 0.0, "last_28d": 0.0}


def test_trends_say_how_much_recovery_is_left_from_the_latest_workout(store) -> None:
    """NOW is 2026-12-19 11:00 local. The latest workout with a recovery time
    sets it, whatever its kind: the watch's figure is whole-body."""
    store.put_activity({"id": 400, "type": "running", "start": "2026-12-17T07:00:00",
                        "duration_s": 3600.0, "recovery_h": 30.0})
    store.put_activity({"id": 401, "type": "strength_training", "start": "2026-12-18T18:00:00",
                        "duration_s": 3600.0, "recovery_h": 20.0})
    # Logged in another app and seen through Apple Health: no recovery time.
    store.put_activity({"id": 402, "type": "walking", "start": "2026-12-19T08:00:00", "duration_s": 1800.0})
    trends = answer("garmin_days")["trends"]
    assert trends["recovery"] == {"after": "strength_training", "ended": "2026-12-18T19:00:00",
                                  "recovery_h": 20.0, "left_h": 4.0}
    assert trends["days_since_workout"] == 0


def test_recovery_left_never_goes_below_zero(store) -> None:
    store.put_activity({"id": 410, "type": "running", "start": "2026-12-12T07:00:00",
                        "duration_s": 1800.0, "recovery_h": 30.0})
    trends = answer("garmin_days")["trends"]
    assert trends["recovery"]["left_h"] == 0.0
    assert trends["days_since_workout"] == 1  # the fixture's run on 18 Dec


def test_a_first_week_of_workouts_is_no_build_up(store) -> None:
    """A new user's first sync stores a week: a 28-day "average" of a quarter
    of that week would read as a fourfold jump."""
    store.wipe()
    for n, day in enumerate(("2026-12-14", "2026-12-16", "2026-12-18")):
        store.put_activity({"id": 200 + n, "type": "running", "start": f"{day}T07:00:00", "training_load": 100.0})
    load = answer("garmin_days")["trends"]["training_load"]
    assert load == {"last_7d": 300.0, "last_28d": 300.0}


def test_a_folded_month_counts_as_history_for_the_average(store) -> None:
    store.put_activity({"id": 300, "type": "running", "start": "2026-08-01T07:00:00", "training_load": 50.0})
    store.fold(datetime(2026, 12, 19).date())
    assert "weekly_avg_28d" in answer("garmin_days")["trends"]["training_load"]
