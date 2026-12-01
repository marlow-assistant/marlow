"""Which address the public listener binds, and what happens when tailscale
has no address yet (the boot race, 2026-12-01: after a reboot tailscaled was
"started" two seconds before the server, `tailscale ip -4` came back empty,
and both instances bound loopback and stayed there, healthy to systemd and
the watchdog but unreachable from every phone)."""
from __future__ import annotations

from dataclasses import replace

import pytest

import server.config as config_module
from server import app as app_module
from server.config import Settings


class _FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _resolve(configured, detect, clock, **kw):
    return app_module.resolve_public_bind_host(
        configured, detect=detect, sleep=clock.sleep, clock=clock.monotonic, **kw
    )


def test_no_tailscale_ip_leaves_the_bind_host_unset(monkeypatch) -> None:
    # Not loopback: a loopback default is what hid the boot race.
    monkeypatch.delenv("MARLOW_PUBLIC_BIND_HOST", raising=False)
    monkeypatch.delenv("MARLOW_FUNNEL", raising=False)
    monkeypatch.setattr(config_module, "_detect_tailscale_ip", lambda: None)
    assert Settings().public_bind_host is None


def test_funnel_still_binds_loopback_without_asking_tailscale(monkeypatch) -> None:
    monkeypatch.delenv("MARLOW_PUBLIC_BIND_HOST", raising=False)
    monkeypatch.setenv("MARLOW_FUNNEL", "1")
    monkeypatch.setattr(config_module, "_detect_tailscale_ip", lambda: pytest.fail("asked tailscale"))
    assert Settings().public_bind_host == "127.0.0.1"


def test_a_configured_host_is_used_without_waiting() -> None:
    clock = _FakeClock()
    host = _resolve("127.0.0.1", lambda: pytest.fail("asked tailscale"), clock)
    assert host == "127.0.0.1"
    assert clock.sleeps == []


def test_waits_for_tailscale_to_get_its_address() -> None:
    clock = _FakeClock()
    answers = iter([None, None, "100.64.0.7"])
    assert _resolve(None, lambda: next(answers), clock) == "100.64.0.7"
    assert len(clock.sleeps) == 2


def test_gives_up_and_refuses_to_start_rather_than_binding_loopback() -> None:
    # A failed start is what makes systemd (Restart=always) try again; a
    # loopback bind looks healthy and never gets retried.
    clock = _FakeClock()
    with pytest.raises(RuntimeError, match="tailscale"):
        _resolve(None, lambda: None, clock, wait_s=60, poll_s=2)
    assert 58 <= clock.now <= 62


def test_public_config_never_passes_uvicorn_a_missing_host(monkeypatch) -> None:
    # uvicorn hands host=None to loop.create_server, which binds every
    # interface: the one bind no-public-ingress forbids outright.
    monkeypatch.setattr(
        app_module, "settings", replace(app_module.settings, allow_plaintext=True, public_bind_host=None)
    )
    with pytest.raises(RuntimeError, match="bind host"):
        app_module.build_public_uvicorn_config()


def test_public_config_binds_the_resolved_host(monkeypatch) -> None:
    monkeypatch.setattr(app_module, "settings", replace(app_module.settings, allow_plaintext=True))
    cfg = app_module.build_public_uvicorn_config(host="100.64.0.7")
    assert cfg.host == "100.64.0.7"
