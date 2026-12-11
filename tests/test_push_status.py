"""Push status (docs/tasks/push-status.md): each client reports whether it
may notify and whether it registered, the server records how its last push
to each device went, and the admin listing shows both, so a silent failure
on a phone far away can be told apart from the box."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from server import app as app_module
from server.app import admin_app, public_app
from server.pairing import pairing_store


@pytest.fixture
def isolated_pairing_state():
    snapshot = {token: dict(entry) for token, entry in pairing_store._tokens.items()}
    yield
    pairing_store._tokens.clear()
    pairing_store._tokens.update(snapshot)


def _pair(client, name: str) -> tuple[dict[str, str], str]:
    invite = app_module.pairing_store.issue_invite(name)
    token = client.post("/v1/pair", json={"device_name": name, "invite": invite}).json()["device_token"]
    return {"Authorization": f"Bearer {token}"}, token


def _listed(admin_client, name: str) -> dict:
    return next(d for d in admin_client.get("/internal/admin/devices").json()["devices"] if d["device_name"] == name)


def test_a_reported_push_state_shows_in_the_device_list(isolated_pairing_state) -> None:
    with TestClient(public_app) as client, TestClient(admin_app) as admin_client:
        headers, _ = _pair(client, "status-phone")
        resp = client.post("/v1/device/push-state", headers=headers,
                           json={"client": "web", "permission": "denied", "subscribed": False, "error": None})
        assert resp.status_code == 200
        state = _listed(admin_client, "status-phone").get("push_state") or {}
        assert (state.get("client"), state.get("permission"), state.get("subscribed")) == ("web", "denied", False)
        assert isinstance(state.get("at"), float)


@pytest.mark.parametrize("body", [
    {"client": "web", "permission": "maybe", "subscribed": False},
    {"client": "fridge", "permission": "granted", "subscribed": True},
])
def test_a_report_outside_the_known_values_is_refused_and_not_stored(isolated_pairing_state, body) -> None:
    with TestClient(public_app) as client:
        headers, token = _pair(client, "status-bad")
        assert client.post("/v1/device/push-state", headers=headers, json=body).status_code == 400
        assert "push_state" not in pairing_store._tokens[token]


def test_an_error_is_kept_to_one_short_line(isolated_pairing_state) -> None:
    with TestClient(public_app) as client:
        headers, token = _pair(client, "status-err")
        client.post("/v1/device/push-state", headers=headers, json={
            "client": "web", "permission": "granted", "subscribed": False,
            "error": "AbortError: Registration failed\n - push service error " + "x" * 500})
        error = pairing_store._tokens[token]["push_state"]["error"]
        assert "\n" not in error and len(error) <= 200
        assert error.startswith("AbortError: Registration failed - push service error")


def test_the_list_names_each_devices_channels_but_never_their_secrets(isolated_pairing_state) -> None:
    with TestClient(public_app) as client, TestClient(admin_app) as admin_client:
        _, both = _pair(client, "status-both")
        _pair(client, "status-none")
        pairing_store.set_apns_token(both, "apns-secret-token")
        pairing_store.set_webpush_subscription(
            both, {"endpoint": "https://web.push.apple.com/secret-endpoint", "keys": {"p256dh": "k", "auth": "a"}})
        assert _listed(admin_client, "status-both").get("channels") == ["apns", "web"]
        assert _listed(admin_client, "status-none").get("channels") == []
        listing = str(admin_client.get("/internal/admin/devices").json())
        assert "apns-secret-token" not in listing and "secret-endpoint" not in listing


def test_the_last_push_shows_in_the_device_list(isolated_pairing_state) -> None:
    with TestClient(public_app) as client, TestClient(admin_app) as admin_client:
        _, token = _pair(client, "status-last")
        pairing_store.record_push(token, "web", False, "refused (403)")
        last = _listed(admin_client, "status-last").get("last_push") or {}
        assert (last.get("channel"), last.get("ok"), last.get("detail")) == ("web", False, "refused (403)")


def test_a_save_that_fails_part_way_leaves_the_old_file_whole(isolated_pairing_state, monkeypatch) -> None:
    """Every push now rewrites the token file, so a crash mid-write must not
    leave it half written: that unpairs every device at the next start."""
    import os

    from server.config import settings

    with TestClient(public_app) as client:
        _, token = _pair(client, "status-atomic")
    before = settings.device_tokens_path.read_text()

    real_write = type(settings.device_tokens_path).write_text

    def half_then_crash(self, data, *a, **k):
        real_write(self, data[: len(data) // 2])
        raise OSError("power cut")

    monkeypatch.setattr(type(settings.device_tokens_path), "write_text", half_then_crash)

    def crash_before_rename(*a, **k):
        raise OSError("power cut")

    # Either way of writing it: in place (half, then the crash) or beside it
    # and renamed (the crash before the rename).
    monkeypatch.setattr(os, "replace", crash_before_rename)
    with pytest.raises(OSError):
        pairing_store.record_push(token, "web", True, "delivered")
    assert settings.device_tokens_path.read_text() == before


def test_control_characters_in_an_error_never_reach_the_terminal(isolated_pairing_state) -> None:
    with TestClient(public_app) as client:
        headers, token = _pair(client, "status-ctl")
        client.post("/v1/device/push-state", headers=headers, json={
            "client": "web", "permission": "granted", "subscribed": False,
            "error": "AbortError\x1b[2J\x1b]0;x\x07 failed\x7f"})
        error = pairing_store._tokens[token]["push_state"]["error"]
        assert not any(ord(c) < 0x20 or ord(c) == 0x7F for c in error)
        assert error.startswith("AbortError") and error.endswith("failed")
