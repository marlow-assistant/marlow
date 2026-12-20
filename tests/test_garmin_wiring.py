"""How the Garmin feature is wired in (docs/tasks/garmin-sync.md): the MCP
relay, the internal endpoint, the CLI flags, the tools' permissions, the
clients' API and the loop's start."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server import garmin, garmin_mcp, garmin_store, garmin_tools

TOOLS = {"garmin_days", "garmin_activities", "garmin_months"}


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    store = garmin_store.Store(tmp_path / "garmin.json")
    monkeypatch.setattr(garmin_store, "store", store)
    monkeypatch.setattr(garmin, "key_path", lambda: tmp_path / "garmin_key.json")
    return store


# --- the relay ---

def test_the_relay_offers_exactly_the_three_read_tools() -> None:
    reply = garmin_mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, lambda p, b: None)
    assert {t["name"] for t in reply["result"]["tools"]} == TOOLS


def test_the_relay_posts_each_call_to_the_internal_endpoint() -> None:
    seen = {}

    def post(path, body):
        seen.update(path=path, body=body)
        return {"text": "{}", "is_error": False}

    garmin_mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                       "params": {"name": "garmin_days", "arguments": {"from": "2026-12-01"}}}, post)
    assert seen == {"path": "/internal/garmin/tool",
                    "body": {"name": "garmin_days", "arguments": {"from": "2026-12-01"}}}


def test_the_internal_endpoint_answers_from_the_store(isolated) -> None:
    from server.app import internal_app

    isolated.put_day("2026-12-18", {"steps": 5})
    with TestClient(internal_app) as client:
        reply = client.post("/internal/garmin/tool",
                            json={"name": "garmin_days", "arguments": {"from": "2026-12-18", "to": "2026-12-18"}})
    assert reply.status_code == 200 and reply.json()["is_error"] is False
    assert json.loads(reply.json()["text"])["days"] == [{"date": "2026-12-18", "steps": 5}]


# --- the CLI's MCP config ---

def test_the_garmin_server_rides_along_only_where_a_key_is_set(tmp_path, monkeypatch) -> None:
    from server.config import settings
    from server.invoke import weather_mcp_config

    key = tmp_path / "garmin_key.json"
    monkeypatch.setattr(garmin, "key_path", lambda: key)
    assert "garmin" not in json.loads(weather_mcp_config())["mcpServers"]
    garmin.save_key("k")
    server = json.loads(weather_mcp_config())["mcpServers"]["garmin"]
    assert server["type"] == "stdio" and server["alwaysLoad"] is True
    assert server["args"][0] == "-I" and server["args"][1].endswith("garmin_mcp.py")
    assert server["args"][2:] == ["--socket", str(settings.internal_socket_path)]
    assert str(key) not in json.dumps(server)


# --- permissions ---

def test_the_read_tools_are_a_standing_grant_so_check_ins_can_use_them() -> None:
    from server.boundaries import VETTED_PATHLESS_TOOLS

    policy = json.loads((Path(__file__).resolve().parent.parent / "deploy" / "marlow-settings.json").read_text())
    allow = set(policy["permissions"]["allow"])
    for name in TOOLS:
        assert f"mcp__garmin__{name}" in allow and f"mcp__garmin__{name}" in VETTED_PATHLESS_TOOLS


# --- the clients' API ---

def test_status_and_turn_off_need_a_paired_device(isolated) -> None:
    from server.app import public_app

    with TestClient(public_app) as client:
        assert client.get("/v1/garmin").status_code == 401
        assert client.delete("/v1/garmin").status_code == 401


def test_status_is_the_facts_and_turn_off_deletes_data_and_key(isolated, paired_device_token) -> None:
    from server.app import public_app

    headers = {"Authorization": f"Bearer {paired_device_token}"}
    garmin.save_key("k")
    isolated.put_day("2026-12-18", {"steps": 5})
    with TestClient(public_app) as client:
        got = client.get("/v1/garmin", headers=headers)
        assert got.status_code == 200 and got.json() == garmin_tools.status()
        assert got.json()["key"] == "ok" and got.json()["stored"]["days"] == 1
        gone = client.delete("/v1/garmin", headers=headers)
        assert gone.status_code == 200 and gone.json()["key"] == "missing"
    assert garmin.load_key() is None and not isolated.path.exists()


# --- the loop ---

def test_the_server_starts_and_stops_the_sync_loop(monkeypatch) -> None:
    from server import garmin_sync
    from server.app import public_app

    started = []
    monkeypatch.setattr(garmin_sync.garmin_watcher, "start", lambda: started.append("start"))

    async def stop():
        started.append("stop")

    monkeypatch.setattr(garmin_sync.garmin_watcher, "stop", stop)
    with TestClient(public_app):
        pass
    assert started == ["start", "stop"]


def test_garmins_api_host_is_on_the_egress_allowlist() -> None:
    """The sync runs in the server process, as the instance's user, which the
    egress rules cover once enforcement lands (deploy/egress.nft)."""
    from urllib.parse import urlsplit

    from server.boundaries import EGRESS_ALLOWLIST

    assert urlsplit(garmin.HOST).hostname in EGRESS_ALLOWLIST


@pytest.mark.parametrize("job,checked", [("morning", True), ("week-ahead", True), ("ideas", False)])
def test_a_briefing_checks_garmin_before_its_turn(monkeypatch, job, checked) -> None:
    """So the morning brief has last night's sleep (Mike, 2026-12-20)."""
    from fastapi.testclient import TestClient

    from server import app as app_module

    order: list[str] = []
    monkeypatch.setattr(app_module.garmin_sync.garmin_watcher, "tick",
                        lambda now=None, briefing=False: order.append(f"garmin briefing={briefing}") or True)
    monkeypatch.setattr(app_module.work_queue, "enqueue", lambda prompt, **kw: order.append("turn") or "turn-1")
    monkeypatch.setattr(app_module.work_queue, "conversation_session_id", lambda: "s")
    with TestClient(app_module.internal_app) as client:
        assert client.post("/internal/cron/message", json={"job": job, "text": "Hi."}).status_code == 202
    assert order == (["garmin briefing=True", "turn"] if checked else ["turn"])


def test_a_user_entry_named_morning_does_not_check_garmin(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from server import app as app_module

    calls: list[str] = []
    monkeypatch.setattr(app_module.garmin_sync.garmin_watcher, "tick",
                        lambda now=None, briefing=False: calls.append("garmin") or True)
    monkeypatch.setattr(app_module.work_queue, "enqueue", lambda prompt, **kw: "turn-1")
    with TestClient(app_module.internal_app) as client:
        client.post("/internal/cron/message", json={"entry": "morning", "text": "hi"})
    assert calls == []
