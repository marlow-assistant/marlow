"""The later start on weekends and holidays (docs/tasks/later-start.md): which
days count, what waits, and that nothing is lost or sent twice."""
from __future__ import annotations

import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

import server.app as app_module
import server.schedules as schedules
from cron import entrypoint
from server import days_off
from server.app import internal_app, public_app
from server.preferences import PreferencesStore, preferences_store
from server.schedules import ScheduleEntry, Schedules, render
from server.transparency import next_fire_at
from server.turn_context import build_turn_context

from tests.test_app import _paired_headers, isolated_pairing_state  # noqa: F401 (fixture)

ZONE = "America/Denver"


@pytest.fixture
def clients(isolated_pairing_state):  # noqa: F811
    with TestClient(public_app) as client, TestClient(internal_app) as internal:
        headers, _ = _paired_headers(client, internal, name="later-device")
        yield client, internal, headers


# --- which days ----------------------------------------------------------------


@pytest.mark.parametrize(
    "day, region, optional, off",
    [
        (date(2026, 12, 26), None, False, True),  # a Saturday, no region needed
        (date(2026, 12, 27), None, False, True),
        (date(2026, 12, 25), None, False, False),  # a Friday: no region, no holidays
        (date(2026, 12, 25), "CA-AB", False, True),
        # Boxing Day: optional in Alberta, statutory in Ontario, a UK bank holiday.
        (date(2025, 12, 26), "CA-AB", False, False),
        (date(2025, 12, 26), "CA-AB", True, True),
        (date(2025, 12, 26), "CA-ON", False, True),
        (date(2025, 12, 26), "GB-ENG", False, True),
        # The day off moves to the Monday when the holiday lands on a weekend.
        (date(2026, 12, 28), "GB-ENG", False, True),
        (date(2026, 11, 30), "GB-SCT", False, True),  # St Andrew's Day
        (date(2026, 11, 30), "GB-ENG", False, False),
        # US: federal days the state keeps are the base, the rest is optional.
        (date(2026, 11, 26), "US-CA", False, True),  # Thanksgiving
        (date(2026, 11, 27), "US-CA", False, False),  # the day after: California's own
        (date(2026, 11, 27), "US-CA", True, True),
        (date(2026, 10, 12), "US-MA", False, True),  # Columbus Day, kept
        (date(2026, 10, 12), "US-CA", False, False),  # federal, not a state holiday
        (date(2026, 10, 12), "US-CA", True, True),
        (date(2027, 2, 2), "US-CA", True, False),  # Groundhog Day is nobody's day off
        (date(2026, 12, 23), "CA-AB", True, False),
        (date(2026, 12, 25), "XX-YY", True, False),  # a region that no longer exists
    ],
)
def test_which_days_are_off(day, region, optional, off):
    assert days_off.is_day_off(day, region, optional) is off


def test_without_the_library_weekends_still_count(monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "holidays", None)
    days_off._year.cache_clear()
    try:
        assert days_off.is_day_off(date(2026, 12, 26), "CA-AB", True)
        assert not days_off.is_day_off(date(2026, 12, 25), "CA-AB", True)
        assert days_off.countries(date(2026, 12, 26)) == []
    finally:
        days_off._year.cache_clear()


def test_the_region_list_names_what_optional_adds():
    by_code = {c["code"]: c for c in days_off.countries(date(2026, 12, 26))}
    assert list(by_code) == ["CA", "US", "GB"]
    regions = {r["code"]: r for c in by_code.values() for r in c["regions"]}
    assert regions["CA-AB"] == {
        "code": "CA-AB",
        "name": "Alberta",
        # In calendar order from today, each once, without "(observed)".
        "optional": ["Boxing Day", "Easter Monday", "Heritage Day", "National Day for Truth and Reconciliation"],
    }
    assert regions["GB-ENG"]["optional"] == []
    assert "Day After Thanksgiving" in regions["US-CA"]["optional"]
    assert len(by_code["CA"]["regions"]) == 13 and len(by_code["GB"]["regions"]) == 4
    assert all(c["about_url"].startswith("https://") for c in by_code.values())
    names = [r["name"] for r in by_code["US"]["regions"]]
    assert names == sorted(names) and "Texas" in names
    assert all(days_off.valid_region(code) for code in regions)
    assert not days_off.valid_region("CA") and not days_off.valid_region("CA-XX")


# --- the settings --------------------------------------------------------------


def test_off_until_set_and_each_field_is_its_own(tmp_path):
    store = PreferencesStore(tmp_path / "p.json")
    assert (store.late_start(), store.holiday_region(), store.optional_holidays()) == (None, None, False)
    store.update(late_start="09:00")
    store.update(holiday_region="CA-AB")
    store.update(optional_holidays=True)
    again = PreferencesStore(tmp_path / "p.json")
    assert (again.late_start(), again.holiday_region(), again.optional_holidays()) == ("09:00", "CA-AB", True)
    again.update(late_start="off", holiday_region="none")
    assert (again.late_start(), again.holiday_region(), again.optional_holidays()) == (None, None, True)


def test_odd_stored_values_read_as_unset(tmp_path):
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"late_start": "03:00", "holiday_region": ["x"], "optional_holidays": "yes"}))
    store = PreferencesStore(path)
    assert (store.late_start(), store.holiday_region(), store.optional_holidays()) == (None, None, False)


def test_the_endpoint_sets_them_and_re_renders(clients, monkeypatch):
    client, _, headers = clients
    synced = []
    monkeypatch.setattr(schedules, "sync_after_turn", lambda: synced.append(1))
    body = {"late_start": "09:30", "holiday_region": "GB-SCT", "optional_holidays": False}
    answer = client.post("/v1/preferences", json=body, headers=headers).json()
    assert {k: answer[k] for k in body} == body
    assert synced == [1]
    answer = client.post("/v1/preferences", json={"late_start": "off"}, headers=headers).json()
    assert answer["late_start"] == "off" and answer["holiday_region"] == "GB-SCT"
    assert synced == [1, 1]


@pytest.mark.parametrize(
    "body, code",
    [
        ({"late_start": "04:59"}, "late_start_range"),
        ({"late_start": "14:01"}, "late_start_range"),
        ({"late_start": "9:00"}, "bad_time"),
        ({"holiday_region": "CA-XX"}, "bad_region"),
        ({"holiday_region": "CA"}, "bad_region"),
    ],
)
def test_the_endpoint_refuses_by_code_and_keeps_what_was_there(clients, body, code):
    client, _, headers = clients
    client.post("/v1/preferences", json={"late_start": "09:00", "holiday_region": "CA-AB"}, headers=headers)
    refused = client.post("/v1/preferences", json=body, headers=headers)
    assert (refused.status_code, refused.json()["detail"]) == (422, code)
    now = client.get("/v1/preferences", headers=headers).json()
    assert (now["late_start"], now["holiday_region"]) == ("09:00", "CA-AB")


def test_the_region_list_is_served_to_a_device(clients):
    client, _, headers = clients
    assert client.get("/v1/holidays").status_code == 401
    answer = client.get("/v1/holidays", headers=headers).json()
    assert [c["code"] for c in answer["countries"]] == ["CA", "US", "GB"]


# --- the crontab ---------------------------------------------------------------


def _lines(entries, late="09:00", harness=(), zone=ZONE):
    text = render(Schedules(zone, tuple(entries)), harness, late)
    assert schedules.foreign_command_lines(text) == []
    cmd = schedules._command()
    return [line.replace(cmd + " ", "") for line in text.splitlines() if cmd in line]


@pytest.fixture(autouse=True)
def _box_zone(system_zone):
    system_zone(ZONE)


def test_an_early_job_gets_an_early_and_a_late_line():
    morning = ScheduleEntry(id="morning", cron="30 7 * * *", job="morning")
    assert _lines([morning], late=None) == ["30 7 * * *  morning"]
    assert _lines([morning]) == ["30 7 * * *  morning --early", "0 9 * * *  morning --late"]


def test_an_early_prompt_too_and_weekdays_carry_over():
    e = ScheduleEntry(id="scan", cron="0 8 * * 1-5", prompt="look")
    assert _lines([e]) == ["0 8 * * 1-5  --entry scan --early", "0 9 * * 1-5  --entry scan --late"]


@pytest.mark.parametrize(
    "entry",
    [
        ScheduleEntry(id="pill", cron="0 7 * * *", notify="Take it"),
        ScheduleEntry(id="market", cron="0 7 * * 6", job="market"),  # set for a Saturday
        ScheduleEntry(id="both", cron="0 7 * * 0,6", job="both"),
        ScheduleEntry(id="sun", cron="0 7 * * 7", job="sun"),
        ScheduleEntry(id="noon", cron="0 12 * * *", job="noon"),
        ScheduleEntry(id="edge", cron="0 9 * * *", job="edge"),
        ScheduleEntry(id="night", cron="0 3 * * *", job="night"),  # overnight work, not the morning
    ],
)
def test_what_does_not_wait(entry):
    assert _lines([entry]) == _lines([entry], late=None)


def test_waiting_jobs_keep_their_order():
    van = ScheduleEntry(id="van", cron="0 8 * * *", job="van")
    morning = ScheduleEntry(id="morning", cron="30 7 * * *", job="morning")
    late = [line for line in _lines([van, morning]) if line.endswith("--late")]
    assert sorted(late) == ["0 9 * * *  morning --late", "1 9 * * *  van --late"]


def test_only_the_early_times_of_an_entry_wait():
    e = ScheduleEntry(id="x", cron="0 7,17 * * *", job="x")
    assert sorted(_lines([e])) == ["0 17 * * *  x", "0 7 * * *  x --early", "0 9 * * *  x --late"]


def test_an_entry_about_to_fire_anyway_gets_no_catch_up():
    hourly = ScheduleEntry(id="x", cron="0 7-20 * * *", job="x")
    lines = _lines([hourly])
    assert [line for line in lines if "--early" in line] == ["0 7 * * *  x --early", "0 8 * * *  x --early"]
    assert not [line for line in lines if "--late" in line]


def test_an_early_check_in_is_skipped_and_overnight_work_is_untouched():
    harness = [("ideas", "30 4 * * *"), ("email-flash", "0 8,11 * * *")]
    assert sorted(_lines([], harness=harness)) == [
        "0 11 * * *  email-flash", "0 8 * * *  email-flash --early", "30 4 * * *  ideas",
    ]


def test_a_catch_up_time_cron_cannot_say_leaves_the_entry_alone(monkeypatch):
    """A monthly entry whose later start is another date on this box. It must
    keep its time, not fail the render, which would freeze every entry."""
    real = schedules._recurring_lines

    def crosses_at_nine(expression, store_zone):
        if expression.startswith("0 9 "):
            raise schedules.ScheduleValidationError("crosses")
        return real(expression, store_zone)

    monkeypatch.setattr(schedules, "_recurring_lines", crosses_at_nine)
    assert _lines([ScheduleEntry(id="rent", cron="0 6 1 * *", job="rent")]) == ["0 6 1 * *  rent"]


# --- firing --------------------------------------------------------------------


def _fire(internal, slot, job="morning"):
    body = {"job": job, "text": "brief", "client_msg_id": f"{job}-{slot}"}
    if slot:
        body["slot"] = slot
    return internal.post("/internal/cron/message", json=body).json()


@pytest.mark.parametrize("day_off, runs", [(True, "late"), (False, "early")])
def test_exactly_one_of_the_two_lines_runs(clients, monkeypatch, day_off, runs):
    _, internal, _ = clients
    preferences_store.update(late_start="09:00")
    monkeypatch.setattr(app_module.schedules, "late_today", lambda *a: day_off)
    monkeypatch.setattr(app_module.work_queue, "enqueue", lambda *a, **k: "turn-1")
    ran = [slot for slot in ("early", "late") if "turn_id" in _fire(internal, slot)]
    assert ran == [runs]
    assert "turn_id" in _fire(internal, None), "a line with no slot always runs"


def test_a_late_run_needs_its_early_run_held_today(clients, monkeypatch, tmp_path):
    """The setting can change between the two runs (/code-review, 2026-12-26):
    turned on after the briefing came, it must not come twice; turned off while
    one waits, it must still come."""
    _, internal, _ = clients
    monkeypatch.setattr(app_module.work_queue, "enqueue", lambda *a, **k: "turn-1")
    today = {"off": True, "date": date(2026, 12, 26)}
    monkeypatch.setattr(app_module.schedules, "late_today", lambda *a: today["off"])
    monkeypatch.setattr(app_module, "_schedule_date", lambda: today["date"])

    assert "turn_id" not in _fire(internal, "late"), "nothing was held: it already ran at its own time"
    assert "turn_id" not in _fire(internal, "early")
    today["off"] = False
    assert "turn_id" not in _fire(internal, "late", job="other"), "only the job that was held"
    assert "turn_id" in _fire(internal, "late")
    assert "turn_id" not in _fire(internal, "late"), "once"

    today["off"] = True
    _fire(internal, "early")
    today["date"] = date(2026, 12, 27)
    assert "turn_id" not in _fire(internal, "late"), "yesterday's is not today's"

    _fire(internal, "early")
    assert "turn_id" in _fire(internal, None)
    assert "turn_id" not in _fire(internal, "late"), "it has run since"


def test_a_job_that_cannot_be_held_runs_now(clients, monkeypatch):
    """The late run would never come for it."""
    _, internal, _ = clients
    monkeypatch.setattr(app_module.work_queue, "enqueue", lambda *a, **k: "turn-1")
    monkeypatch.setattr(app_module.schedules, "late_today", lambda *a: True)

    def full(*a):
        raise OSError("disk full")

    monkeypatch.setattr(app_module.held_jobs, "hold", full)
    assert "turn_id" in _fire(internal, "early")


def test_held_jobs_survive_a_restart_and_a_damaged_file(tmp_path):
    from server.held_jobs import HeldJobs

    path, day = tmp_path / "held_jobs.json", date(2026, 12, 26)
    HeldJobs(path).hold("job:morning", day)
    HeldJobs(path).hold("entry:morning", day)
    assert HeldJobs(path).release("job:morning", day)
    assert HeldJobs(path).release("entry:morning", day), "a job and an entry may share a name"
    path.write_text("not json")
    assert not HeldJobs(path).release("job:morning", day)
    HeldJobs(path).hold("job:morning", day)
    assert HeldJobs(path).release("job:morning", day)


def test_late_today_follows_the_setting(tmp_path):
    store = PreferencesStore(tmp_path / "preferences.json")
    saturday, christmas = date(2026, 12, 19), date(2026, 12, 25)
    assert not schedules.late_today(store, saturday), "off by default"
    store.update(late_start="09:00")
    assert schedules.late_today(store, saturday)
    assert not schedules.late_today(store, christmas)
    store.update(holiday_region="CA-AB")
    assert schedules.late_today(store, christmas)


def test_the_date_is_the_stores(monkeypatch):
    """Friday evening in Denver is already Saturday in UTC."""
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 19, 3, 0, tzinfo=ZoneInfo("UTC"))

    monkeypatch.setattr(app_module, "datetime", Clock)
    monkeypatch.setattr(app_module, "_schedule_zone", lambda: ZONE)
    assert app_module._schedule_date() == date(2026, 12, 18)


@pytest.mark.parametrize("flag, slot", [("--early", "early"), ("--late", "late")])
def test_the_entrypoint_passes_the_slot_on(tmp_path, monkeypatch, flag, slot):
    from dataclasses import replace

    from server.config import settings

    (tmp_path / "cron").mkdir()
    (tmp_path / "cron" / "morning.md").write_text("brief")
    (tmp_path / "cron" / "schedules.json").write_text(json.dumps(
        {"timezone": ZONE, "entries": [{"id": "scan", "cron": "0 8 * * *", "prompt": "look"}]}))
    monkeypatch.setattr(entrypoint, "settings", replace(settings, working_dir=tmp_path))
    sent = []
    monkeypatch.setattr(entrypoint, "_post", lambda path, body, label: sent.append(body) or {"status": "skipped"})
    assert entrypoint.main(["entrypoint.py", "morning", flag]) == 0
    assert entrypoint.main(["entrypoint.py", "--entry", "scan", flag]) == 0
    assert [b.get("slot") for b in sent] == [slot, slot]
    assert entrypoint.main(["entrypoint.py", "morning"]) == 0
    assert "slot" not in sent[-1]


# --- what the user and Marlow are told -----------------------------------------


def test_the_schedule_panel_shows_the_later_time():
    zone = ZoneInfo(ZONE)
    friday_noon = datetime(2026, 12, 18, 12, 0, tzinfo=zone)

    def nxt(entry):
        ts = next_fire_at(entry, ZONE, friday_noon, "09:00", lambda d: d.weekday() >= 5)
        return datetime.fromtimestamp(ts, zone)

    assert nxt(ScheduleEntry(id="m", cron="30 7 * * *", job="m")) == datetime(2026, 12, 19, 9, 0, tzinfo=zone)
    assert nxt(ScheduleEntry(id="p", cron="30 7 * * *", notify="p")) == datetime(2026, 12, 19, 7, 30, tzinfo=zone)
    assert nxt(ScheduleEntry(id="w", cron="30 7 * * 1-5", job="w")) == datetime(2026, 12, 21, 7, 30, tzinfo=zone)


def test_marlow_is_told_only_when_it_is_on(clients):
    assert "holidays" not in build_turn_context(resume=False)
    preferences_store.update(late_start="09:00")
    assert "later start on weekends 09:00" in build_turn_context(resume=False)
    preferences_store.update(holiday_region="CA-AB")
    assert "later start on weekends and holidays (CA-AB) 09:00" in build_turn_context(resume=False)
