"""The Personal API client (server/garmin.py, docs/tasks/garmin-sync.md): the
key file, the token, the endpoint allowlist and what each failure means. A
fake transport records every request; nothing here reaches Garmin."""
from __future__ import annotations

import base64
import json
import stat

import pytest

from server import garmin

HOST = "https://personal.connectapi.garmin.com"
TOKEN_URL = HOST + "/personalapitoken-service/personal-api/personal-api-key/token"


def jwt(exp: float) -> str:
    claims = base64.urlsafe_b64encode(json.dumps({"exp": exp}).encode()).rstrip(b"=").decode()
    return f"hdr.{claims}.sig"


class FakeTransport:
    def __init__(self) -> None:
        self.requests: list[tuple[str, str, dict]] = []
        self.token_status = 200
        self.token = jwt(4_000_000_000)
        self.answers: dict[str, tuple[int, bytes]] = {}

    def __call__(self, method: str, url: str, headers: dict, timeout: float) -> tuple[int, bytes]:
        self.requests.append((method, url, headers))
        if url == TOKEN_URL:
            return self.token_status, self.token.encode() if self.token_status == 200 else b""
        path = url.removeprefix(HOST).split("?")[0]
        return self.answers.get(path, (200, b"[]"))


@pytest.fixture
def fake(monkeypatch, tmp_path) -> FakeTransport:
    transport = FakeTransport()
    monkeypatch.setattr(garmin, "TRANSPORT", transport)
    monkeypatch.setattr(garmin, "key_path", lambda: tmp_path / "data" / "garmin_key.json")
    return transport


# --- the key file ---

def test_the_key_is_saved_private_and_read_back(fake) -> None:
    garmin.save_key("  my-key-123\n")
    path = garmin.key_path()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert garmin.load_key() == "my-key-123"
    garmin.remove_key()
    assert garmin.load_key() is None and not path.exists()


def test_the_key_lives_in_the_hidden_data_dir() -> None:
    from server.boundaries import SECRET_PATHS
    from server.config import settings

    assert garmin.key_path().parent == settings.data_dir
    assert str(settings.data_dir) in SECRET_PATHS


# --- the token ---

def test_the_key_is_traded_for_a_token_once_and_only_in_a_header(fake) -> None:
    client = garmin.Client("my-key-123")
    client.get_json("/sleep-service/sleep/dailySleep", {"date": "2026-12-18"})
    client.get_json("/sleep-service/sleep/dailySleep", {"date": "2026-12-17"})
    token_calls = [r for r in fake.requests if r[1] == TOKEN_URL]
    assert len(token_calls) == 1
    method, url, headers = token_calls[0]
    assert method == "POST" and headers["Authorization"] == "ApiKey my-key-123"
    assert all("my-key-123" not in r[1] for r in fake.requests)


def test_data_calls_carry_the_bearer_token_to_garmins_host(fake) -> None:
    garmin.Client("k").get_json("/sleep-service/sleep/dailySleep", {"date": "2026-12-18"})
    method, url, headers = fake.requests[-1]
    assert (method, url) == ("GET", HOST + "/sleep-service/sleep/dailySleep?date=2026-12-18")
    assert headers["Authorization"] == "Bearer " + fake.token


def test_a_token_within_an_hour_of_expiry_is_replaced(fake, monkeypatch) -> None:
    monkeypatch.setattr(garmin, "_now", lambda: 1_000_000.0)
    fake.token = jwt(1_000_000 + 1800)
    client = garmin.Client("k")
    client.get_json("/sleep-service/sleep/dailySleep", {"date": "2026-12-18"})
    client.get_json("/sleep-service/sleep/dailySleep", {"date": "2026-12-18"})
    assert sum(1 for r in fake.requests if r[1] == TOKEN_URL) == 2


# --- the allowlist ---

@pytest.mark.parametrize("path", [
    "/periodichealth-service/menstrualcycle/summary/2026-12-18",
    "/nutrition-service/food/logs/2026-12-18",
    "/weight-service/weight/range/2026-12-01/2026-12-18",
    "/userprofile-service/userprofile/settings",
    "/download-service/files/activity/123/../../userprofile-service",
    "/sleep-service/sleep/dailySleep/../../periodichealth-service",
])
def test_an_endpoint_off_the_safe_list_is_refused_before_any_request(fake, path) -> None:
    with pytest.raises(garmin.NotAllowed):
        garmin.Client("k").get_json(path)
    assert fake.requests == []


@pytest.mark.parametrize("path", [
    "/activitylist-service/activities/search/activities",
    "/usersummary-service/v2/dailysummaries",
    "/sleep-service/sleep/dailySleep",
    "/hrv-service/hrv/daily/2026-12-01/2026-12-18",
    "/wellness-service/wellness/dailyHeartRate",
    "/metrics-service/metrics/maxmet/daily/2026-12-01/2026-12-18",
])
def test_the_safe_list_itself_is_allowed(fake, path) -> None:
    garmin.Client("k").get_json(path)
    assert fake.requests[-1][1].removeprefix(HOST).split("?")[0] == path


def test_the_safe_list_is_exactly_these_endpoints() -> None:
    # Widening it is a decision with its own changes.json entry
    # (docs/tasks/garmin-sync.md, "Scope"), never a quiet addition.
    assert sorted(p.pattern for p in garmin.ALLOWED) == sorted([
        r"/activitylist-service/activities/search/activities",
        r"/download-service/files/activity/[0-9]{1,20}",
        r"/usersummary-service/v2/dailysummaries",
        r"/sleep-service/sleep/dailySleep",
        r"/hrv-service/hrv/daily/[0-9]{4}-[0-9]{2}-[0-9]{2}/[0-9]{4}-[0-9]{2}-[0-9]{2}",
        r"/wellness-service/wellness/dailyHeartRate",
        r"/metrics-service/metrics/maxmet/daily/[0-9]{4}-[0-9]{2}-[0-9]{2}/[0-9]{4}-[0-9]{2}-[0-9]{2}",
    ])


def test_download_fetches_one_activitys_original_file(fake) -> None:
    fake.answers["/download-service/files/activity/42"] = (200, b"PKzip")
    assert garmin.Client("k").download(42) == b"PKzip"


# --- failures ---

def test_a_rejected_key_says_so_and_is_never_retried(fake) -> None:
    fake.token_status = 401
    with pytest.raises(garmin.KeyRejected):
        garmin.Client("k").get_json("/sleep-service/sleep/dailySleep")
    assert len(fake.requests) == 1


@pytest.mark.parametrize("status", [401, 403])
def test_a_refused_data_call_is_not_a_dead_key(fake, status) -> None:
    """Only the token exchange says whether the key works. A data call refused
    (a stale token, or an endpoint this watch has no data for) fails that call
    and drops the token, so the next pass asks again rather than stopping the
    sync for good. Not retried here."""
    fake.answers["/sleep-service/sleep/dailySleep"] = (status, b"")
    client = garmin.Client("k")
    with pytest.raises(garmin.GarminError) as caught:
        client.get_json("/sleep-service/sleep/dailySleep")
    assert not isinstance(caught.value, garmin.KeyRejected)
    assert len(fake.requests) == 2  # the token, then the one call: no retry
    fake.answers.clear()
    client.get_json("/sleep-service/sleep/dailySleep")
    assert [url for _, url, _ in fake.requests].count(TOKEN_URL) == 2


def test_a_429_is_rate_limited_and_not_retried(fake) -> None:
    fake.answers["/sleep-service/sleep/dailySleep"] = (429, b"")
    with pytest.raises(garmin.RateLimited):
        garmin.Client("k").get_json("/sleep-service/sleep/dailySleep")
    assert len(fake.requests) == 2


def test_another_status_is_a_plain_garmin_error(fake) -> None:
    fake.answers["/sleep-service/sleep/dailySleep"] = (503, b"")
    with pytest.raises(garmin.GarminError) as caught:
        garmin.Client("k").get_json("/sleep-service/sleep/dailySleep")
    assert type(caught.value) is garmin.GarminError and "503" in str(caught.value)


def test_an_empty_answer_is_none(fake) -> None:
    fake.answers["/sleep-service/sleep/dailySleep"] = (204, b"")
    assert garmin.Client("k").get_json("/sleep-service/sleep/dailySleep") is None


# --- the real transport ---

def test_the_real_transport_requires_tls_1_3_and_follows_no_redirects() -> None:
    import ssl

    assert garmin._TLS.minimum_version == ssl.TLSVersion.TLSv1_3
    assert garmin._TLS.verify_mode == ssl.CERT_REQUIRED and garmin._TLS.check_hostname
    handler = next(h for h in garmin._OPENER.handlers if isinstance(h, garmin._NoRedirects))
    assert handler.redirect_request() is None


# --- the command line, through the real client ---

def test_add_and_check_go_through_the_real_client(fake, monkeypatch) -> None:
    """The CLI tests swap the client out; this one doesn't, so the CLI and
    the client are known to work together."""
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "my-key")
    assert garmin._main(["add"]) == 0
    assert garmin._main(["check"]) == 0
    token_calls = [r for r in fake.requests if r[1] == TOKEN_URL]
    assert token_calls and token_calls[0][2]["Authorization"] == "ApiKey my-key"
    assert all("my-key" not in url for _, url, _ in fake.requests)


def test_add_refuses_a_key_garmin_rejects_through_the_real_client(fake, monkeypatch) -> None:
    fake.token_status = 401
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "my-key")
    assert garmin._main(["add"]) == 1
    assert garmin.load_key() is None


def test_a_key_garmin_accepts_again_lifts_a_rejection_but_not_a_pause(fake, monkeypatch, tmp_path) -> None:
    """The same key, re-added or checked after a rejection that was not the
    key's fault, starts the sync again. A rate-limit pause is Garmin's to lift."""
    from server import garmin_store

    store = garmin_store.Store(tmp_path / "garmin.json")
    monkeypatch.setattr(garmin_store, "store", store)
    garmin.save_key("my-key")
    store.update_state(error="key_rejected")
    assert garmin._main(["check"]) == 0
    assert "error" not in store.state()
    store.update_state(error="rate_limited", paused_until="2026-12-20T07:00:00+00:00")
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "my-key")
    assert garmin._main(["add"]) == 0
    assert store.state()["error"] == "rate_limited" and "paused_until" in store.state()


# --- the by-hand probe (2026-12-20) ---

def test_the_probe_list_is_exactly_these_and_the_sync_cant_use_it(fake) -> None:
    """`python -m server.garmin probe` may ask these for their field names;
    the sync's get_json still refuses them."""
    assert sorted(p.pattern for p in garmin.PROBE_ONLY) == sorted([
        r"/activity-service/activity/[0-9]{1,20}",
        r"/metrics-service/metrics/trainingreadiness/[0-9]{4}-[0-9]{2}-[0-9]{2}",
        r"/metrics-service/metrics/trainingstatus/aggregated/[0-9]{4}-[0-9]{2}-[0-9]{2}",
        r"/wellness-service/wellness/daily/spo2/[0-9]{4}-[0-9]{2}-[0-9]{2}",
    ])
    client = garmin.Client("k")
    with pytest.raises(garmin.NotAllowed):
        client.get_json("/wellness-service/wellness/daily/spo2/2026-12-19")
    fake.answers["/wellness-service/wellness/daily/spo2/2026-12-19"] = (200, b'{"averageSpO2": 95}')
    assert client.probe_json("/wellness-service/wellness/daily/spo2/2026-12-19") == {"averageSpO2": 95}


def test_the_probe_cant_reach_beyond_its_list(fake) -> None:
    with pytest.raises(garmin.NotAllowed):
        garmin.Client("k").probe_json("/userprofile-service/userprofile")
