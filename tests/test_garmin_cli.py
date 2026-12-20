"""`python -m server.garmin`, run on the box as the instance's user
(docs/tasks/garmin-sync.md, "The key"). The key is typed at a hidden prompt,
never on the command line."""
from __future__ import annotations

import pytest

from server import garmin, garmin_store, garmin_sync


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setattr(garmin, "key_path", lambda: tmp_path / "garmin_key.json")
    store = garmin_store.Store(tmp_path / "garmin.json")
    monkeypatch.setattr(garmin_store, "store", store)
    checked = []

    class Client:
        def __init__(self, key):
            self.key = key

        def get_json(self, path, params=None):
            checked.append((self.key, path))
            if self.key == "bad-key":
                raise garmin.KeyRejected("no")
            return [] if path.startswith("/activitylist") else {"calendarDate": "2026-12-18", "a": 1, "b": None}

        probe_json = get_json

    monkeypatch.setattr(garmin, "Client", Client)
    return store, checked


def test_add_asks_at_a_hidden_prompt_checks_the_key_and_saves_it(box, monkeypatch, capsys) -> None:
    _, checked = box
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "good-key")
    assert garmin._main(["add"]) == 0
    assert garmin.load_key() == "good-key"
    assert checked and checked[0][0] == "good-key"
    assert "good-key" not in capsys.readouterr().out


def test_a_key_garmin_rejects_is_not_saved(box, monkeypatch, capsys) -> None:
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "bad-key")
    assert garmin._main(["add"]) == 1
    assert garmin.load_key() is None
    assert "rejected" in capsys.readouterr().err.lower()


def test_a_key_on_the_command_line_is_refused(box) -> None:
    assert garmin._main(["add", "good-key"]) == 2
    assert garmin.load_key() is None


def test_remove_deletes_the_key(box) -> None:
    garmin.save_key("k")
    assert garmin._main(["remove"]) == 0
    assert garmin.load_key() is None


def test_check_without_a_key_says_so(box, capsys) -> None:
    assert garmin._main(["check"]) == 1
    assert "no key" in capsys.readouterr().err.lower()


def test_shapes_prints_keys_never_values(box, capsys) -> None:
    garmin.save_key("k")
    assert garmin._main(["shapes"]) == 0
    out = capsys.readouterr().out
    assert "calendarDate" in out and "2026-12-18" not in out


def test_shapes_opens_the_records_inside_a_wrapped_list() -> None:
    # Garmin wraps daily summaries as {data: [ {...} ]}: the record's field
    # names are the point, so a list must not use up a level.
    shape = garmin._shape({"data": [{"totalSteps": 9000, "calendarDate": "2026-12-18"}]})
    assert "totalSteps: int" in shape and "9000" not in shape


def test_shapes_opens_the_groups_inside_a_daily_summary() -> None:
    # The Personal API groups a day's fields (stress, bodyBattery, movement):
    # the names inside those groups are what the store reads.
    shape = garmin._shape({"data": [{"stress": {"avgStressLevel": 31}}]})
    assert "avgStressLevel: int" in shape and "31" not in shape


def test_backfill_runs_one_paced_pass_over_the_history(box, monkeypatch) -> None:
    garmin.save_key("k")
    seen = []

    def run_pass(client, store, now, zone, **kw):
        seen.append(kw)
        if len(seen) == 4:  # wellness 90 days in 28-day chunks
            store.update_state(wellness_through="9999-12-31")

    monkeypatch.setattr(garmin_sync, "run_pass", run_pass)
    assert garmin._main(["backfill", "2025-03-30"]) == 0
    first = seen[0]
    assert first["activities_since"] == "2025-03-30" and first["wellness_since"] is not None
    assert all(kw["activities_since"] is None for kw in seen[1:])
    assert all(kw["pace"] >= 1.0 and kw["budget"] > garmin_sync.MAX_CALLS_PER_PASS for kw in seen)
    assert len(seen) == 4


def test_a_backfill_that_never_finishes_says_so(box, monkeypatch, capsys) -> None:
    garmin.save_key("k")
    monkeypatch.setattr(garmin_sync, "run_pass", lambda client, store, now, zone, **kw: None)
    assert garmin._main(["backfill", "2025-03-30"]) == 1
    assert "run the same command again" in capsys.readouterr().err


def test_backfill_needs_a_date(box) -> None:
    garmin.save_key("k")
    assert garmin._main(["backfill", "last year"]) == 2


def test_backfill_without_a_date_refills_wellness_and_skips_the_activity_history(box, monkeypatch) -> None:
    """The small refill (2026-12-20): after a fix to how a day is read, the
    last 90 days' range calls again, not the activity list back to the start."""
    garmin.save_key("k")
    seen = []

    def run_pass(client, store, now, zone, **kw):
        seen.append(kw)
        store.update_state(wellness_through="9999-12-31")

    monkeypatch.setattr(garmin_sync, "run_pass", run_pass)
    assert garmin._main(["backfill"]) == 0
    assert seen[0]["activities_since"] is None and seen[0]["wellness_since"] is not None
    assert len(seen) == 1


def test_shapes_opens_the_values_inside_a_group() -> None:
    # movement.steps holds the count one level further down.
    shape = garmin._shape({"data": [{"movement": {"steps": {"value": 9100}}}]})
    assert "value: int" in shape and "9100" not in shape


def test_shapes_asks_for_vo2_max_over_the_whole_kept_window(box) -> None:
    # VO2 max only has a date when Garmin updated it: a week can be empty.
    _, checked = box
    garmin.save_key("k")
    garmin._main(["shapes"])
    path = next(p for _, p in checked if "maxmet" in p)
    start, end = path.split("/")[-2:]
    from datetime import date
    assert (date.fromisoformat(end) - date.fromisoformat(start)).days >= garmin_store.KEEP_DAYS - 1


def test_a_backfill_marks_itself_running_for_the_apps_and_clears_it(box, monkeypatch) -> None:
    store, _ = box
    garmin.save_key("k")
    during = []

    def run_pass(client, store, now, zone, **kw):
        during.append(store.state().get("backfilling"))
        store.update_state(wellness_through="9999-12-31")

    monkeypatch.setattr(garmin_sync, "run_pass", run_pass)
    assert garmin._main(["backfill"]) == 0
    assert during[0] and "backfilling" not in store.state()


def test_a_backfill_cut_short_still_clears_its_mark(box, monkeypatch) -> None:
    store, _ = box
    garmin.save_key("k")

    def run_pass(client, store, now, zone, **kw):
        raise KeyboardInterrupt

    monkeypatch.setattr(garmin_sync, "run_pass", run_pass)
    with pytest.raises(KeyboardInterrupt):
        garmin._main(["backfill"])
    assert "backfilling" not in store.state()


def test_the_backfill_goes_gently() -> None:
    # One call every 2 s drew no 429 over ~200 calls (2026-12-20), but Garmin
    # publishes no limit: Mike asked for half as slow again.
    assert garmin_sync.BACKFILL_PACE_SECONDS >= 3


def test_probe_prints_field_names_never_values_and_stores_nothing(box, capsys) -> None:
    store, checked = box
    garmin.save_key("k")
    assert garmin._main(["probe"]) == 0
    out = capsys.readouterr().out
    assert "spo2" in out.lower() and "readiness" in out.lower() and "2026-12-18" not in out
    assert store.counts() == {"days": 0, "activities": 0, "months": 0}


def test_probe_says_which_endpoint_garmin_doesnt_offer_and_carries_on(box, monkeypatch, capsys) -> None:
    garmin.save_key("k")

    class Client:
        def __init__(self, key):
            pass

        def get_json(self, path, params=None):
            return [{"activityId": 7, "calories": 300}]

        def probe_json(self, path, params=None):
            if "readiness" in path:
                raise garmin.GarminError("Garmin answered 404")
            return {"x": 1}

        def download(self, activity_id):
            return b""

    monkeypatch.setattr(garmin, "Client", Client)
    assert garmin._main(["probe"]) == 0
    out = capsys.readouterr().out
    assert "training readiness: not offered (Garmin answered 404)" in out
    assert "SpO2: {x: int}" in out
    assert "message 140: file unreadable" in out


def test_probe_stops_at_a_rate_limit(box, monkeypatch, capsys) -> None:
    garmin.save_key("k")

    class Client:
        def __init__(self, key):
            pass

        def get_json(self, path, params=None):
            return []

        def probe_json(self, path, params=None):
            raise garmin.RateLimited("429")

    monkeypatch.setattr(garmin, "Client", Client)
    assert garmin._main(["probe"]) == 1
    # A 429 by hand pauses the server's sync too: no call again until midnight.
    store, _ = box
    assert store.state()["error"] == "rate_limited" and store.state()["paused_until"]


def test_probe_lists_message_140_beside_the_listed_values_to_match(box, monkeypatch, capsys) -> None:
    """Message 140 has no published layout: its fields print by number next
    to what the list says (VO2 max, training effect, load), the only values
    `probe` prints, so recovery time can be told apart (2026-12-20)."""
    from tests.fitbuilder import U16, U32, U8, FitBuilder

    garmin.save_key("k")
    b = FitBuilder()
    b.define(0, 0, [(0, U8)]).data(0, 4)
    b.define(1, 140, [(4, U16), (7, U32)]).data(1, 1440, 3_145_728)

    class Client:
        def __init__(self, key):
            pass

        def get_json(self, path, params=None):
            return [{"activityId": 7, "vO2MaxValue": 48.0, "aerobicTrainingEffect": 3.1,
                     "anaerobicTrainingEffect": 0.8, "activityTrainingLoad": 112.4}]

        def probe_json(self, path, params=None):
            return {}

        def download(self, activity_id):
            assert activity_id == 7
            return b.build()

    monkeypatch.setattr(garmin, "Client", Client)
    assert garmin._main(["probe"]) == 0
    out = capsys.readouterr().out
    assert "VO2 max 48.0" in out and "aerobic 3.1" in out and "load 112.4" in out
    assert "message 140: {4: 1440, 7: 3145728}" in out
