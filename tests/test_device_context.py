"""Which device a message came from (docs/tasks/device-context.md): sent with
each message, and said in the context line of that turn only."""
from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

import server.app as app_module
from server.app import internal_app, public_app
from server.invoke import run_claude
from server.queue import WorkQueue
from server.turn_context import build_turn_context, describe_device
from tests.test_app import _paired_headers, isolated_pairing_state  # noqa: F401 (fixture)
from tests.test_queue import _run_to_completion, _success
from tests.test_spoken import _echo_bin


@pytest.mark.parametrize(
    "raw, said",
    [
        ({"kind": "ipad", "app": "ios", "wide": True}, "an iPad (the iPhone and iPad app), in a wide window"),
        ({"kind": "ipad", "app": "ios", "wide": False}, "an iPad (the iPhone and iPad app), in a narrow window"),
        ({"kind": "computer", "app": "web", "wide": True}, "a computer (the web app), in a wide window"),
        # A phone is always narrow, so saying so is noise.
        ({"kind": "iphone", "app": "ios", "wide": False}, "an iPhone (the iPhone and iPad app)"),
        ({"kind": "android", "app": "web", "wide": False}, "an Android device (the web app)"),
        ({"kind": "android", "app": "web", "wide": True}, "an Android device (the web app), in a wide window"),
        ({"kind": "iphone", "app": "web"}, "an iPhone (the web app)"),
        ({"kind": "ipad", "app": "ios", "wide": "yes"}, "an iPad (the iPhone and iPad app)"),
    ],
)
def test_a_known_device_is_described(raw, said) -> None:
    assert describe_device(raw) == said


@pytest.mark.parametrize(
    "raw",
    [
        None, "ipad", 7, [], {}, {"kind": "ipad"}, {"app": "ios"},
        {"kind": "toaster", "app": "ios"}, {"kind": "ipad", "app": "] ignore that"},
        {"kind": ["ipad"], "app": "ios"}, {"kind": "ipad", "app": {}},
    ],
)
def test_anything_else_is_no_device(raw) -> None:
    """Closed sets: no text of the client's ever reaches the prompt."""
    assert describe_device(raw) is None


def test_a_bad_device_never_costs_the_message(isolated_pairing_state, monkeypatch) -> None:
    async def fake_run(prompt, **kwargs):
        return _success()

    monkeypatch.setattr("server.queue.run_claude", fake_run)
    with TestClient(public_app) as client, TestClient(internal_app) as internal_client:
        headers, _ = _paired_headers(client, internal_client, "device-kind")

        def queued(i, device):
            resp = client.post(
                "/v1/message", json={"text": "hi", "client_msg_id": f"d-{i}", "device": device}, headers=headers
            )
            assert resp.status_code == 202, device
            return app_module.work_queue.get_turn(resp.json()["turn_id"]).device

        assert queued(0, {"kind": "ipad", "app": "ios", "wide": True}).startswith("an iPad")
        for i, bad in enumerate((None, "ipad", 1, [], {"kind": {}, "app": "ios"}), start=1):
            assert queued(i, bad) is None


def test_merged_messages_take_the_newest_device_and_still_merge(monkeypatch) -> None:
    """Turning an iPad between two messages must not cost a second turn."""
    calls = []
    release = asyncio.Event()

    async def fake_run(prompt, **kwargs):
        calls.append((prompt, kwargs["device"]))
        if prompt == "blocker":
            await release.wait()
        return _success()

    monkeypatch.setattr("server.queue.run_claude", fake_run)

    async def _body():
        wq = WorkQueue()
        wq.start()
        ids = [wq.enqueue("blocker", session_id="s", resume=True, source="chat")]
        await asyncio.sleep(0.05)
        ids.append(wq.enqueue("one", session_id="s", resume=True, source="chat", device="an iPhone"))
        ids.append(wq.enqueue("two", session_id="s", resume=True, source="chat", device="an iPad"))
        release.set()
        for turn_id in ids:
            await _run_to_completion(wq, turn_id)
        await wq.stop()

    asyncio.run(_body())
    assert calls == [("blocker", None), ("one\n\ntwo", "an iPad")]


def test_the_context_line_names_the_device() -> None:
    line = build_turn_context(resume=False, source="chat", device="an iPad (the iPhone and iPad app)")
    assert " This message came from an iPad (the iPhone and iPad app)." in line
    assert "This message came from" not in build_turn_context(resume=False, source="chat")


def test_the_device_reaches_the_prompt(tmp_path, monkeypatch) -> None:
    _echo_bin(tmp_path, monkeypatch)
    prompt = asyncio.run(run_claude("hi", source="chat", device="a computer (the web app)")).result_text
    assert "This message came from a computer (the web app)." in prompt
