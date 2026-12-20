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
        "backfilling": False, "stored": {"days": 2, "activities": 2, "months": 0},
    }


def test_status_without_a_key_or_data(store, tmp_path) -> None:
    garmin.remove_key()
    store.wipe()
    assert garmin_tools.status() == {"key": "missing", "last_check": None, "last_ok": None,
                                     "newest_activity": None, "error": None, "paused_until": None,
                                     "backfilling": False, "stored": {"days": 0, "activities": 0, "months": 0}}


def test_turning_off_deletes_the_data_and_the_key(store) -> None:
    garmin_tools.turn_off()
    assert garmin.load_key() is None
    assert garmin_tools.status()["stored"] == {"days": 0, "activities": 0, "months": 0}


def test_status_says_while_a_backfill_is_running(store) -> None:
    store.update_state(backfilling="2026-12-20T06:50:00+00:00")
    assert garmin_tools.status()["backfilling"] is True


def test_a_night_stored_with_bare_clock_times_comes_back_dated(store) -> None:
    """Nights stored before bed and wake carried a date: wake is on the date the
    night is filed under, bed the same day if earlier, else the day before."""
    store.put_day("2026-12-17", {"sleep": {"bed": "23:10", "wake": "07:00"}})
    store.put_day("2026-12-16", {"sleep": {"bed": "02:52", "wake": "06:56"}})
    store.put_day("2026-12-15", {"sleep": {"bed": "2026-12-14T22:00", "wake": "2026-12-15T06:00"}})
    days = {d["date"]: d["sleep"] for d in answer("garmin_days")["days"] if "sleep" in d}
    assert days["2026-12-17"] == {"bed": "2026-12-16T23:10", "wake": "2026-12-17T07:00"}
    assert days["2026-12-16"] == {"bed": "2026-12-16T02:52", "wake": "2026-12-16T06:56"}
    assert days["2026-12-15"] == {"bed": "2026-12-14T22:00", "wake": "2026-12-15T06:00"}


def test_the_days_tool_says_a_night_is_filed_under_the_morning_it_ended() -> None:
    days = next(t for t in garmin_mcp.TOOLS if t["name"] == "garmin_days")
    assert "the date you woke" in days["description"] or "the morning" in days["description"]
