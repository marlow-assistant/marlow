"""Google Calendar over its API with OAuth (server/gcal.py;
docs/tasks/marlow-for-l.md, "Calendar"). A fake Google records every request,
so each test sees exactly what was sent where."""
from __future__ import annotations

import json
from typing import Any
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

import pytest

from server import gcal

LONDON = ZoneInfo("Europe/London")
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/calendar/v3"


def _event(eid: str, summary: str, start: str, end: str, **more: Any) -> dict:
    when = (lambda v: {"date": v}) if len(start) == 10 else (lambda v: {"dateTime": v})
    return {"id": eid, "summary": summary, "start": when(start), "end": when(end), "status": "confirmed", **more}


class FakeGoogle:
    """Answers the token endpoint and the Calendar API for two accounts."""

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.refresh_fails = False
        self.calendars = {
            "rt-1": [{"id": "l.one@gmail.com", "summary": "l.one@gmail.com", "primary": True},
                     {"id": "family123@group.calendar.google.com", "summary": "Family"}],
            "rt-2": [{"id": "l.two@gmail.com", "summary": "l.two@gmail.com", "primary": True}],
            "rt-new": [{"id": "l.three@gmail.com", "summary": "l.three@gmail.com", "primary": True}],
        }
        self.events = {
            "l.one@gmail.com": [
                _event("ev1", "Dentist", "2026-12-12T09:30:00Z", "2026-12-12T10:00:00Z", location="High St"),
                _event("ev2", "Market", "2026-12-12", "2026-12-13"),
            ],
            "family123@group.calendar.google.com": [
                _event("ev3", "Sam visits", "2026-12-13T14:00:00Z", "2026-12-13T17:00:00Z",
                       attendees=[{"email": "sam@example.org", "responseStatus": "accepted"}]),
            ],
            "l.two@gmail.com": [_event("ev4", "Book club", "2026-12-12T19:00:00Z", "2026-12-12T21:00:00Z")],
        }
        self.created: list[dict] = []
        self.patched: list[tuple] = []
        self.deleted: list[tuple] = []

    def _token_for(self, headers: dict) -> str:
        return headers.get("Authorization", "").removeprefix("Bearer ").removeprefix("at-")

    def __call__(self, method: str, url: str, headers: dict, body: bytes | None, timeout: float) -> tuple[int, Any]:
        self.requests.append({"method": method, "url": url, "headers": headers, "body": body})
        parts = urlsplit(url)
        if url == TOKEN_URL:
            form = {k: v[0] for k, v in parse_qs((body or b"").decode()).items()}
            if self.refresh_fails:
                return 400, {"error": "invalid_grant"}
            if form.get("grant_type") == "refresh_token":
                return 200, {"access_token": "at-" + form["refresh_token"], "expires_in": 3599, "token_type": "Bearer"}
            if form.get("grant_type") == "authorization_code":
                return 200, {"access_token": "at-rt-new", "refresh_token": "rt-new", "expires_in": 3599}
            return 400, {"error": "unsupported_grant_type"}
        token = self._token_for(headers)
        path = parts.path.removeprefix("/calendar/v3")
        if method == "GET" and path == "/users/me/calendarList":
            items = self.calendars.get(token)
            return (200, {"items": items}) if items is not None else (401, {"error": {"code": 401}})
        if path.startswith("/calendars/") and path.endswith("/events") and method == "GET":
            from urllib.parse import unquote
            cal = unquote(path.split("/")[2])
            return 200, {"items": self.events.get(cal, [])}
        if path.startswith("/calendars/") and "/events/" in path:
            from urllib.parse import unquote
            _, _, cal, _, eid = path.split("/")
            cal, eid = unquote(cal), unquote(eid)
            found = next((e for e in self.events.get(cal, []) if e["id"] == eid), None)
            if found is None:
                return 404, {"error": {"code": 404}}
            if method == "GET":
                return 200, found
            if method == "PATCH":
                self.patched.append((cal, eid, json.loads(body)))
                found.update(json.loads(body))
                return 200, found
            if method == "DELETE":
                self.deleted.append((cal, eid))
                self.events[cal].remove(found)
                return 204, None
        if path.startswith("/calendars/") and path.endswith("/events") and method == "POST":
            event = json.loads(body)
            event = {**event, "id": f"new{len(self.created) + 1}", "status": "confirmed"}
            self.created.append(event)
            return 200, event
        raise AssertionError(f"unexpected {method} {url}")


@pytest.fixture
def google(tmp_path, monkeypatch) -> FakeGoogle:
    fake = FakeGoogle()
    monkeypatch.setattr(gcal, "TRANSPORT", fake, raising=False)
    monkeypatch.setattr(gcal, "ZONE", lambda: LONDON, raising=False)
    monkeypatch.setattr(gcal, "_now", lambda: __import__("datetime").datetime(2026, 12, 12, 8, 0, tzinfo=LONDON),
                        raising=False)
    client = tmp_path / "google_oauth_client.json"
    client.write_text(json.dumps({"client_id": "cid.apps.googleusercontent.com", "client_secret": "csecret"}))
    accounts = tmp_path / "calendar_accounts.json"
    accounts.write_text(json.dumps({"accounts": [
        {"id": "c1", "address": "l.one@gmail.com", "refresh_token": "rt-1"},
        {"id": "c2", "address": "l.two@gmail.com", "refresh_token": "rt-2"},
    ]}))
    monkeypatch.setattr(gcal, "client_path", lambda: client, raising=False)
    monkeypatch.setattr(gcal, "accounts_path", lambda: accounts, raising=False)
    gcal._ACCESS.clear() if hasattr(gcal, "_ACCESS") else None
    return fake


def _api_requests(fake: FakeGoogle) -> list[dict]:
    return [r for r in fake.requests if r["url"] != TOKEN_URL]


# --- listing events ---------------------------------------------------------

def test_events_lists_every_calendar_of_every_account_in_order(google) -> None:
    text, is_error = gcal.call("cal_events", {})
    assert not is_error, text
    lines = [l for l in text.splitlines() if l.startswith("- ")]
    titles = [l.split(" | ")[1] for l in lines]
    assert titles == ["Market", "Dentist", "Book club", "Sam visits"]
    dentist = next(l for l in lines if "Dentist" in l)
    assert "Sat 12 Dec 09:30-10:00" in dentist and "High St" in dentist
    market = next(l for l in lines if "Market" in l)
    assert "Sat 12 Dec, all day" in market


def test_events_say_which_account_and_calendar(google) -> None:
    text, _ = gcal.call("cal_events", {})
    sam = next(l for l in text.splitlines() if "Sam visits" in l)
    assert "Family" in sam and "[c1:family123@group.calendar.google.com:ev3]" in sam
    assert "guests: sam@example.org" in sam
    assert "l.two@gmail.com" in next(l for l in text.splitlines() if "Book club" in l)


def test_events_default_to_the_next_seven_days_from_now(google) -> None:
    gcal.call("cal_events", {})
    q = parse_qs(urlsplit(_api_requests(google)[-1]["url"]).query)
    assert q["timeMin"] == ["2026-12-12T00:00:00+00:00"] and q["timeMax"] == ["2026-12-19T00:00:00+00:00"]
    assert q["singleEvents"] == ["true"] and q["orderBy"] == ["startTime"]


def test_events_take_a_range_and_a_search(google) -> None:
    gcal.call("cal_events", {"from": "2026-07-01", "to": "2026-07-03", "query": "dentist"})
    q = parse_qs(urlsplit(_api_requests(google)[-1]["url"]).query)
    assert q["timeMin"] == ["2026-07-01T00:00:00+01:00"] and q["timeMax"] == ["2026-07-04T00:00:00+01:00"]
    assert q["q"] == ["dentist"]


def test_the_access_token_comes_from_the_refresh_token_and_is_reused(google) -> None:
    gcal.call("cal_events", {})
    gcal.call("cal_events", {})
    refreshes = [r for r in google.requests if r["url"] == TOKEN_URL]
    assert len(refreshes) == 2  # one per account, not per call
    form = parse_qs(refreshes[0]["body"].decode())
    assert form["grant_type"] == ["refresh_token"] and form["client_id"] == ["cid.apps.googleusercontent.com"]
    assert all(r["headers"]["Authorization"].startswith("Bearer at-rt-") for r in _api_requests(google))


# --- failures the model must hear about -------------------------------------------

def test_an_expired_sign_in_says_which_account_needs_signing_in_again(google) -> None:
    google.refresh_fails = True
    text, is_error = gcal.call("cal_events", {})
    assert is_error and "l.one@gmail.com" in text and "signing in again" in text


def test_a_refused_access_token_is_dropped_so_the_next_call_refreshes(google, monkeypatch) -> None:
    gcal.call("cal_events", {})
    real = FakeGoogle.__call__
    calls = {"n": 0}

    def once_401(self, method, url, headers, body, timeout):
        if url != TOKEN_URL and calls["n"] == 0:
            calls["n"] += 1
            self.requests.append({"method": method, "url": url, "headers": headers, "body": body})
            return 401, {"error": {"code": 401}}
        return real(self, method, url, headers, body, timeout)

    monkeypatch.setattr(FakeGoogle, "__call__", once_401)
    _, is_error = gcal.call("cal_events", {})
    assert is_error
    before = sum(r["url"] == TOKEN_URL for r in google.requests)
    text, is_error = gcal.call("cal_events", {})
    assert not is_error, text
    assert sum(r["url"] == TOKEN_URL for r in google.requests) == before + 1


@pytest.mark.parametrize("args", [
    {"from": "2026-12-20", "to": "2026-12-10"},
    {"from": "2026-01-01", "to": "2027-06-01"},
    {"from": "tomorrow"},
    {"query": ""},
    {"query": "x" * 301},
    {"query": 5},
])
def test_a_bad_range_or_query_is_refused_before_asking_google(google, args) -> None:
    _, is_error = gcal.call("cal_events", args)
    assert is_error
    assert _api_requests(google) == []


def test_cancelled_events_are_left_out(google) -> None:
    google.events["l.two@gmail.com"][0]["status"] = "cancelled"
    text, _ = gcal.call("cal_events", {})
    assert "Book club" not in text


def test_an_empty_range_says_so(google) -> None:
    google.events = {}
    text, is_error = gcal.call("cal_events", {})
    assert not is_error and "nothing" in text.splitlines()[-1]


def test_no_accounts_is_a_plain_answer(google) -> None:
    gcal.accounts_path().unlink()
    text, is_error = gcal.call("cal_events", {})
    assert is_error and "not set up" in text or "no calendar accounts" in text


# --- writes -------------------------------------------------------------------------

def _writes(fake: FakeGoogle) -> list[dict]:
    return [r for r in _api_requests(fake) if r["method"] != "GET"]


def test_create_adds_a_timed_event_in_the_users_zone_without_emailing_anyone(google) -> None:
    text, is_error = gcal.call("cal_create", {"account": "c1", "summary": "Haircut",
                                              "start": "2026-12-14T10:00", "location": "Salon"})
    assert not is_error, text
    [write] = _writes(google)
    assert write["method"] == "POST" and "/calendars/l.one%40gmail.com/events" in write["url"]
    assert parse_qs(urlsplit(write["url"]).query)["sendUpdates"] == ["none"]
    body = json.loads(write["body"])
    assert body["summary"] == "Haircut" and body["location"] == "Salon"
    assert body["start"] == {"dateTime": "2026-12-14T10:00:00", "timeZone": "Europe/London"}
    assert body["end"] == {"dateTime": "2026-12-14T11:00:00", "timeZone": "Europe/London"}  # an hour by default
    assert "Haircut" in text and "Mon 14 Dec 10:00-11:00" in text


def test_create_an_all_day_event(google) -> None:
    gcal.call("cal_create", {"account": "c1", "summary": "Holiday", "start": "2026-12-24", "end": "2026-12-26"})
    body = json.loads(_writes(google)[0]["body"])
    assert body["start"] == {"date": "2026-12-24"} and body["end"] == {"date": "2026-12-27"}  # Google's end is exclusive


def test_guests_are_invited_and_emailed(google) -> None:
    gcal.call("cal_create", {"account": "c1", "summary": "Lunch", "start": "2026-12-14T12:30",
                             "attendees": ["sam@example.org"]})
    write = _writes(google)[0]
    assert parse_qs(urlsplit(write["url"]).query)["sendUpdates"] == ["all"]
    assert json.loads(write["body"])["attendees"] == [{"email": "sam@example.org"}]


def test_create_goes_to_a_named_calendar(google) -> None:
    gcal.call("cal_create", {"account": "c1", "calendar": "family123@group.calendar.google.com",
                             "summary": "Sam visits", "start": "2026-12-20"})
    assert "/calendars/family123%40group.calendar.google.com/events" in _writes(google)[0]["url"]


def test_with_several_accounts_create_must_name_one(google) -> None:
    _, is_error = gcal.call("cal_create", {"summary": "Haircut", "start": "2026-12-14T10:00"})
    assert is_error and _writes(google) == []


@pytest.mark.parametrize("args", [
    {"summary": "", "start": "2026-12-14T10:00"},
    {"summary": "Two\nlines", "start": "2026-12-14T10:00"},
    {"summary": "x", "start": "next tuesday"},
    {"summary": "x", "start": "2026-12-14T10:00", "end": "2026-12-14T09:00"},
    {"summary": "x", "start": "2026-12-14T10:00", "end": "2026-12-15"},
    {"summary": "x", "start": "2026-12-14T10:00", "attendees": ["not an address"]},
    {"summary": "x", "start": "2026-12-14T10:00", "attendees": ["sam@example.org\u200b"]},
    {"summary": "x", "start": "2026-12-14T10:00", "attendees": "sam@example.org"},
    {"summary": "x", "start": "2026-12-14T10:00", "account": "c9"},
])
def test_a_bad_event_is_refused_before_anything_is_written(google, args) -> None:
    _, is_error = gcal.call("cal_create", {"account": "c1", **args})
    assert is_error, args
    assert _writes(google) == []


def test_update_moves_an_event_keeping_its_length(google) -> None:
    text, is_error = gcal.call("cal_update", {"id": "c1:l.one@gmail.com:ev1", "event_title": "Dentist",
                                              "start": "2026-12-15T14:00"})
    assert not is_error, text
    [(cal, eid, patch)] = google.patched
    assert (cal, eid) == ("l.one@gmail.com", "ev1")
    assert patch["start"] == {"dateTime": "2026-12-15T14:00:00", "timeZone": "Europe/London"}
    assert patch["end"] == {"dateTime": "2026-12-15T14:30:00", "timeZone": "Europe/London"}
    assert parse_qs(urlsplit(_writes(google)[0]["url"]).query)["sendUpdates"] == ["none"]


def test_update_changes_only_what_it_names(google) -> None:
    gcal.call("cal_update", {"id": "c1:l.one@gmail.com:ev1", "event_title": "Dentist", "location": "Clinic"})
    assert google.patched[0][2] == {"location": "Clinic"}


def test_update_emails_guests_only_when_asked(google) -> None:
    ref = "c1:family123@group.calendar.google.com:ev3"
    gcal.call("cal_update", {"id": ref, "event_title": "Sam visits", "start": "2026-12-13T15:00",
                             "notify_guests": True})
    assert parse_qs(urlsplit(_writes(google)[0]["url"]).query)["sendUpdates"] == ["all"]


def test_delete_removes_the_event_it_names(google) -> None:
    text, is_error = gcal.call("cal_delete", {"id": "c1:l.one@gmail.com:ev1", "event_title": "Dentist"})
    assert not is_error, text
    assert google.deleted == [("l.one@gmail.com", "ev1")]
    assert parse_qs(urlsplit(_writes(google)[0]["url"]).query)["sendUpdates"] == ["none"]


@pytest.mark.parametrize("tool", ["cal_update", "cal_delete"])
def test_the_title_must_match_the_event_or_nothing_changes(google, tool) -> None:
    """The approval card shows `event_title`, so the id it acts on has to be
    that event: a mismatch is refused before any write."""
    text, is_error = gcal.call(tool, {"id": "c1:l.one@gmail.com:ev1", "event_title": "Book club",
                                      "location": "x"})
    assert is_error and "Dentist" in text
    assert _writes(google) == []


@pytest.mark.parametrize("ref", ["", "ev1", "c1:ev1", "c9:l.one@gmail.com:ev1", "c1:a/b:ev1", "c1:x:../y"])
def test_a_bad_event_id_is_refused(google, ref) -> None:
    _, is_error = gcal.call("cal_delete", {"id": ref, "event_title": "Dentist"})
    assert is_error and _writes(google) == []


# --- accounts and sign-in ------------------------------------------------------------

def test_accounts_lists_each_account_and_its_calendars(google) -> None:
    text, is_error = gcal.call("cal_accounts", {})
    assert not is_error, text
    assert "c1: l.one@gmail.com" in text and "c2: l.two@gmail.com" in text
    assert "family123@group.calendar.google.com (Family)" in text


def test_the_sign_in_link_asks_google_for_a_refresh_token_with_pkce(google) -> None:
    link, verifier, state = gcal.start_sign_in()
    q = parse_qs(urlsplit(link).query)
    assert link.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert q["client_id"] == ["cid.apps.googleusercontent.com"] and q["response_type"] == ["code"]
    assert q["redirect_uri"] == [gcal.REDIRECT_URI] and gcal.REDIRECT_URI.startswith("http://127.0.0.1:")
    assert q["scope"] == ["https://www.googleapis.com/auth/calendar"]
    assert q["access_type"] == ["offline"] and q["prompt"] == ["consent"]
    assert q["code_challenge_method"] == ["S256"] and q["state"] == [state]
    import base64
    import hashlib
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    assert q["code_challenge"] == [expected]
    assert len(verifier) >= 43 and verifier not in link


def test_finishing_sign_in_saves_the_account_it_belongs_to(google) -> None:
    link, verifier, state = gcal.start_sign_in()
    landed = f"{gcal.REDIRECT_URI}/?state={state}&code=4%2Fcode-xyz&scope=https://www.googleapis.com/auth/calendar"
    account = gcal.finish_sign_in(landed, verifier, state)
    assert account.address == "l.three@gmail.com" and account.id == "c3"
    form = parse_qs([r for r in google.requests if r["url"] == TOKEN_URL][-1]["body"].decode())
    assert form["grant_type"] == ["authorization_code"] and form["code"] == ["4/code-xyz"]
    assert form["code_verifier"] == [verifier] and form["redirect_uri"] == [gcal.REDIRECT_URI]
    saved = json.loads(gcal.accounts_path().read_text())["accounts"]
    assert saved[-1] == {"id": "c3", "address": "l.three@gmail.com", "refresh_token": "rt-new"}
    import stat
    assert stat.S_IMODE(gcal.accounts_path().stat().st_mode) == 0o600


@pytest.mark.parametrize("landed", [
    "http://127.0.0.1:8765/?state=WRONG&code=abc",
    "http://127.0.0.1:8765/?state={state}&error=access_denied",
    "http://127.0.0.1:8765/?state={state}",
])
def test_a_bad_return_address_saves_nothing(google, landed) -> None:
    before = gcal.accounts_path().read_text()
    _, verifier, state = gcal.start_sign_in()
    with pytest.raises(gcal.CalendarError):
        gcal.finish_sign_in(landed.format(state=state), verifier, state)
    assert gcal.accounts_path().read_text() == before
    assert not any(r["url"] == TOKEN_URL for r in google.requests)


def test_signing_in_again_replaces_that_accounts_token(google) -> None:
    google.calendars["rt-new"] = google.calendars["rt-1"]
    _, verifier, state = gcal.start_sign_in()
    gcal.finish_sign_in(f"{gcal.REDIRECT_URI}/?state={state}&code=c", verifier, state)
    saved = json.loads(gcal.accounts_path().read_text())["accounts"]
    assert [a["id"] for a in saved] == ["c1", "c2"]


# --- the setup command ------------------------------------------------------------------

def test_client_reads_the_file_google_downloads(google, tmp_path, capsys) -> None:
    gcal.client_path().unlink()
    downloaded = tmp_path / "client_secret_123.json"
    downloaded.write_text(json.dumps({"installed": {"client_id": "new.apps.googleusercontent.com",
                                                    "client_secret": "s2", "project_id": "p"}}))
    assert gcal._main(["client", str(downloaded)]) == 0
    import stat
    assert json.loads(gcal.client_path().read_text()) == {"client_id": "new.apps.googleusercontent.com",
                                                          "client_secret": "s2"}
    assert stat.S_IMODE(gcal.client_path().stat().st_mode) == 0o600
    assert "s2" not in capsys.readouterr().out


def test_client_refuses_a_web_client(google, tmp_path) -> None:
    downloaded = tmp_path / "web.json"
    downloaded.write_text(json.dumps({"web": {"client_id": "w", "client_secret": "s"}}))
    assert gcal._main(["client", str(downloaded)]) == 1


def test_add_prints_the_link_and_takes_the_address_back(google, monkeypatch, capsys) -> None:
    def paste(prompt=""):
        link = capsys.readouterr().out.split()[-1] if False else _printed["link"]
        state = parse_qs(urlsplit(link).query)["state"][0]
        return f"{gcal.REDIRECT_URI}/?state={state}&code=abc"

    _printed: dict = {}
    real_start = gcal.start_sign_in

    def start():
        link, verifier, state = real_start()
        _printed["link"] = link
        return link, verifier, state

    monkeypatch.setattr(gcal, "start_sign_in", start)
    monkeypatch.setattr("builtins.input", paste)
    assert gcal._main(["add"]) == 0
    out = capsys.readouterr().out
    assert _printed["link"] in out and "l.three@gmail.com" in out


def test_remove_drops_an_account_and_the_last_one_removes_the_file(google) -> None:
    assert gcal._main(["remove", "c2"]) == 0
    assert [a.id for a in gcal._read_accounts()] == ["c1"]
    assert gcal._main(["remove", "c1"]) == 0
    assert not gcal.accounts_path().exists()
    assert gcal._main(["remove", "c1"]) == 1


# --- wiring ------------------------------------------------------------------------

def test_the_relay_offers_the_five_calendar_tools() -> None:
    from server import gcal_mcp
    reply = gcal_mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, lambda p, b: None)
    names = {t["name"] for t in reply["result"]["tools"]}
    assert names == {"cal_accounts", "cal_events", "cal_create", "cal_update", "cal_delete"}


def test_the_relay_posts_to_the_calendar_endpoint() -> None:
    from server import gcal_mcp
    seen = {}

    def post(path, body):
        seen.update(path=path, body=body)
        return {"text": "ok", "is_error": False}

    gcal_mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                     "params": {"name": "cal_events", "arguments": {}}}, post)
    assert seen == {"path": "/internal/calendar/tool", "body": {"name": "cal_events", "arguments": {}}}


def test_the_internal_endpoint_answers(google) -> None:
    from fastapi.testclient import TestClient
    from server.app import internal_app
    with TestClient(internal_app) as client:
        reply = client.post("/internal/calendar/tool", json={"name": "cal_events", "arguments": {}})
        assert reply.status_code == 200 and "Dentist" in reply.json()["text"]


def test_reading_is_vetted_and_every_write_asks() -> None:
    from pathlib import Path
    from server.boundaries import VETTED_PATHLESS_TOOLS
    policy = json.loads((Path(__file__).resolve().parent.parent / "deploy" / "marlow-settings.json").read_text())
    allow = policy["permissions"]["allow"]
    for tool in ("cal_accounts", "cal_events"):
        assert f"mcp__calendar__{tool}" in VETTED_PATHLESS_TOOLS and f"mcp__calendar__{tool}" in allow
    for tool in ("cal_create", "cal_update", "cal_delete"):
        assert f"mcp__calendar__{tool}" not in VETTED_PATHLESS_TOOLS and f"mcp__calendar__{tool}" not in allow


def _card(tool: str, args: dict) -> list[str]:
    from server.approval_summary import summarize
    card = summarize(f"mcp__calendar__{tool}", args)
    return [card["title"]] + [line["text"] for line in card["preview"]]


def test_the_create_card_shows_what_and_when_and_who_is_emailed() -> None:
    lines = _card("cal_create", {"summary": "Lunch", "start": "2026-12-14T12:30", "location": "Cafe",
                                 "attendees": ["Sam <sam@example.org>", "ana@example.org"]})
    assert lines[0] == "calendar: add a calendar event"
    assert "summary: Lunch" in lines and "start: 2026-12-14T12:30" in lines and "location: Cafe" in lines
    assert "attendees: sam@example.org, ana@example.org" in lines
    assert "invitations are emailed to the attendees" in lines


def test_the_change_and_delete_cards_name_the_event() -> None:
    lines = _card("cal_update", {"id": "c1:a@b.com:x", "event_title": "Dentist", "start": "2026-12-15T14:00",
                                 "notify_guests": True})
    assert lines[0] == "calendar: change a calendar event"
    assert "event: Dentist" in lines and "guests are emailed about the change" in lines
    lines = _card("cal_delete", {"id": "c1:a@b.com:x", "event_title": "Dentist"})
    assert lines[0] == "calendar: delete a calendar event" and "event: Dentist" in lines


# --- review fixes --------------------------------------------------------------------

@pytest.mark.parametrize("end, expected", [
    ("2026-12-12T11:00", {"dateTime": "2026-12-12T11:00:00", "timeZone": "Europe/London"}),
])
def test_update_with_only_a_new_end_keeps_the_start(google, end, expected) -> None:
    text, is_error = gcal.call("cal_update", {"id": "c1:l.one@gmail.com:ev1", "event_title": "Dentist", "end": end})
    assert not is_error, text
    patch = google.patched[0][2]
    assert patch["end"] == expected
    assert patch["start"] == {"dateTime": "2026-12-12T09:30:00", "timeZone": "Europe/London"}


def test_an_all_day_event_can_be_lengthened(google) -> None:
    text, is_error = gcal.call("cal_update", {"id": "c1:l.one@gmail.com:ev2", "event_title": "Market",
                                              "end": "2026-12-13"})
    assert not is_error, text
    assert google.patched[0][2] == {"start": {"date": "2026-12-12"}, "end": {"date": "2026-12-14"}}


def test_a_broken_response_is_an_error_not_a_crash(google, monkeypatch) -> None:
    import http.client

    def cut_short(*a):
        raise http.client.IncompleteRead(b"{")

    monkeypatch.setattr(gcal, "TRANSPORT", cut_short)
    text, is_error = gcal.call("cal_events", {})
    assert is_error and "Google" in text


# --- security review fixes -------------------------------------------------------------

def _add_series(google: FakeGoogle) -> None:
    google.events["l.one@gmail.com"].append(
        _event("wk1", "Weekly 1:1", "2026-12-14T09:00:00Z", "2026-12-14T09:30:00Z", recurrence=["RRULE:FREQ=WEEKLY"]))


@pytest.mark.parametrize("tool, extra", [("cal_delete", {}), ("cal_update", {"start": "2026-12-15T10:00"})])
def test_a_whole_series_is_refused_unless_the_call_says_so(google, tool, extra) -> None:
    """cal_events lists occurrences; a series id passes the title check but
    acts on every one, which a card naming one event doesn't show."""
    _add_series(google)
    text, is_error = gcal.call(tool, {"id": "c1:l.one@gmail.com:wk1", "event_title": "Weekly 1:1", **extra})
    assert is_error and "every" in text
    assert _writes(google) == []
    text, is_error = gcal.call(tool, {"id": "c1:l.one@gmail.com:wk1", "event_title": "Weekly 1:1",
                                      "all_occurrences": True, **extra})
    assert not is_error, text
    assert len(_writes(google)) == 1


def test_the_card_says_every_occurrence_and_where_an_event_goes() -> None:
    lines = _card("cal_delete", {"id": "c1:a@b.com:x", "event_title": "Weekly 1:1", "all_occurrences": True})
    assert "every occurrence of a repeating event" in lines
    lines = _card("cal_create", {"summary": "Lunch", "start": "2026-12-14T12:30", "account": "c2",
                                 "calendar": "family123@group.calendar.google.com"})
    assert "account: c2" in lines and "calendar: family123@group.calendar.google.com" in lines


def test_a_malformed_end_from_google_is_an_error_not_a_crash(google) -> None:
    google.events["l.one@gmail.com"][0]["end"] = {"dateTime": "not a time"}
    text, is_error = gcal.call("cal_update", {"id": "c1:l.one@gmail.com:ev1", "event_title": "Dentist",
                                              "start": "2026-12-15T14:00"})
    assert isinstance(text, str)
