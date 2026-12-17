"""Read-only mail over IMAP (server/mail.py, server/mail_mcp.py;
docs/tasks/marlow-for-l.md, "Mail"). A fake IMAP server stands in for the
real one: every test can see exactly which commands were sent."""
from __future__ import annotations

import json
import stat
from email.message import EmailMessage
from pathlib import Path

import pytest

from server import mail, mail_mcp


# --- a fake IMAP4_SSL --------------------------------------------------------

def _message(subject: str, sender: str, body: str, *, html: bool = False) -> bytes:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = "owner@example.com"
    msg["Subject"] = subject
    msg["Date"] = "Thu, 10 Dec 2026 09:30:00 +0000"
    msg["Message-ID"] = f"<{abs(hash(subject))}@example.org>"
    if html:
        msg.set_content(body, subtype="html")
    else:
        msg.set_content(body)
    return bytes(msg)


class FakeIMAP:
    """Records commands; serves `messages` (uid -> (flags, raw bytes))."""

    instances: list["FakeIMAP"] = []

    def __init__(self, host: str, port: int, timeout: float | None = None, ssl_context=None) -> None:
        self.host, self.port, self.ssl_context = host, port, ssl_context
        self.commands: list[tuple] = []
        self.capabilities = ("IMAP4REV1", "X-GM-EXT-1") if host == "imap.gmail.com" else ("IMAP4REV1",)
        self.messages: dict[int, tuple[bytes, bytes]] = {
            41: (b"(\\Seen)", _message("Older note", "Shop <shop@example.com>", "An older one.")),
            42: (b"()", _message("=?utf-8?q?Caf=C3=A9_pickup?=", "Neighbour <n@example.org>",
                                 "Collection is on the porch, any time after six.")),
        }
        self.login_ok = True
        self.appended: list[bytes] = []
        FakeIMAP.instances.append(self)

    def login(self, user: str, password: str):
        self.commands.append(("LOGIN", user))
        if not self.login_ok:
            raise mail.imaplib.IMAP4.error("[AUTHENTICATIONFAILED] Invalid credentials")
        return "OK", [b"logged in"]

    def list(self):
        self.commands.append(("LIST",))
        if self.host != "imap.gmail.com":
            return "OK", [b'(\\HasNoChildren) "/" "INBOX"']
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"',
                      b'(\\All \\HasNoChildren) "/" "[Gmail]/All Mail"',
                      b'(\\Drafts \\HasNoChildren) "/" "[Gmail]/Drafts"']

    def append(self, mailbox, flags, date_time, message):
        self.commands.append(("APPEND", mailbox, flags))
        self.appended.append(message)
        return "OK", [b"APPEND completed"]

    def select(self, mailbox: str, readonly: bool = False):
        self.commands.append(("SELECT", mailbox, readonly))
        return "OK", [b"2"]

    def uid(self, command: str, *args):
        self.commands.append(("UID", command, *args))
        if command == "SEARCH":
            return "OK", [b" ".join(str(u).encode() for u in sorted(self.messages))]
        if command == "FETCH":
            uids = [int(u) for u in args[0].split(",")]
            data: list = []
            for u in uids:
                if u not in self.messages:
                    continue
                flags, raw = self.messages[u]
                data.append((b"%d (UID %d FLAGS %s BODY[] {%d}" % (u, u, flags, len(raw)), raw))
                data.append(b")")
            return "OK", data
        raise AssertionError(f"unexpected UID {command}")

    def logout(self):
        self.commands.append(("LOGOUT",))
        return "BYE", []


@pytest.fixture
def accounts(tmp_path, monkeypatch) -> Path:
    FakeIMAP.instances = []
    monkeypatch.setattr(mail, "IMAP_FACTORY", FakeIMAP)
    path = tmp_path / "mail_accounts.json"
    path.write_text(json.dumps({"accounts": [
        {"id": "a1", "address": "owner@gmail.com", "host": "imap.gmail.com", "port": 993, "password": "app-pass-1"},
        {"id": "a2", "address": "owner@example.net", "host": "mail.example.net", "port": 993, "password": "app-pass-2"},
    ]}))
    path.chmod(0o600)
    monkeypatch.setattr(mail, "accounts_path", lambda: path)
    return path


def _sent(kind: str) -> list[tuple]:
    return [c for imap in FakeIMAP.instances for c in imap.commands if c[0] == kind]


# --- read-only ---------------------------------------------------------------

def test_every_mailbox_is_opened_read_only(accounts) -> None:
    """EXAMINE, never SELECT: nothing Marlow does may mark mail read."""
    mail.call("mail_search", {})
    mail.call("mail_read", {"id": "a1-42"})
    selects = _sent("SELECT")
    assert selects and all(readonly for _, _, readonly in selects)


def test_fetches_peek_so_nothing_is_marked_seen(accounts) -> None:
    mail.call("mail_search", {})
    mail.call("mail_read", {"id": "a1-42"})
    fetches = [c for c in _sent("UID") if c[1] == "FETCH"]
    assert fetches and all("BODY.PEEK[" in c[3] for c in fetches)


def test_no_command_that_changes_mail_is_ever_sent(accounts) -> None:
    mail.call("mail_search", {"query": "from:shop"})
    mail.call("mail_read", {"id": "a2-41"})
    sent = {c[1] if c[0] == "UID" else c[0] for imap in FakeIMAP.instances for c in imap.commands}
    assert sent <= {"LOGIN", "LIST", "SELECT", "SEARCH", "FETCH", "LOGOUT"}


# --- search ------------------------------------------------------------------

def test_search_covers_every_account_newest_first(accounts) -> None:
    text, is_error = mail.call("mail_search", {})
    assert not is_error, text
    assert "owner@gmail.com" in text and "owner@example.net" in text
    assert text.index("a1-42") < text.index("a1-41")


def test_search_decodes_headers_and_shows_unread_and_a_snippet(accounts) -> None:
    text, _ = mail.call("mail_search", {"account": "a1"})
    line = next(l for l in text.splitlines() if "a1-42" in l)
    assert "Café pickup" in line and "Neighbour" in line and "unread" in line
    assert "porch" in text
    assert "owner@example.net" not in text


def test_gmail_searches_all_mail_with_gmail_syntax(accounts) -> None:
    mail.call("mail_search", {"query": 'from:shop "pickup"', "account": "a1"})
    assert ("SELECT", '"[Gmail]/All Mail"', True) in _sent("SELECT")
    search = next(c for c in _sent("UID") if c[1] == "SEARCH")
    assert search[2:] == ("X-GM-RAW", '"from:shop \\"pickup\\""')


def test_gmail_with_no_query_is_the_inbox_lately(accounts) -> None:
    mail.call("mail_search", {"account": "a1"})
    search = next(c for c in _sent("UID") if c[1] == "SEARCH")
    assert search[2:] == ("X-GM-RAW", '"in:inbox newer_than:2d"')


def test_other_hosts_search_the_inbox_by_text(accounts) -> None:
    mail.call("mail_search", {"query": "porch", "account": "a2"})
    assert ("SELECT", '"INBOX"', True) in _sent("SELECT")
    search = next(c for c in _sent("UID") if c[1] == "SEARCH")
    assert search[2] == "SINCE" and search[4:] == ("TEXT", '"porch"')


@pytest.mark.parametrize("query", ["a\r\nb", "café", "x" * 501])
def test_a_query_that_cannot_be_sent_safely_is_refused(accounts, query) -> None:
    text, is_error = mail.call("mail_search", {"query": query})
    assert is_error
    assert not _sent("UID")


def test_limit_is_bounded(accounts) -> None:
    for bad in (0, 51, "10", True):
        _, is_error = mail.call("mail_search", {"limit": bad})
        assert is_error, bad


def test_one_account_failing_still_reports_the_others(accounts, monkeypatch) -> None:
    real = FakeIMAP.__init__

    def init(self, host, port, timeout=None, ssl_context=None):
        real(self, host, port, timeout, ssl_context)
        if host == "mail.example.net":
            self.login_ok = False

    monkeypatch.setattr(FakeIMAP, "__init__", init)
    text, is_error = mail.call("mail_search", {})
    assert not is_error
    assert "a1-42" in text
    assert "owner@example.net" in text and "sign in" in text
    assert "app-pass" not in text


# --- read --------------------------------------------------------------------

def test_read_returns_headers_and_body(accounts) -> None:
    text, is_error = mail.call("mail_read", {"id": "a1-42"})
    assert not is_error, text
    assert "Subject: Café pickup" in text and "From: Neighbour" in text
    assert "on the porch, any time after six" in text


def test_a_read_body_is_fenced_with_a_token_the_sender_cannot_guess(accounts) -> None:
    """The untrusted note sits above the message, but nothing marked its end,
    so a body could write its own "end of message" and carry on as if it
    were someone else speaking (/security-review, 2026-12-11)."""
    import re as _re
    first, _ = mail.call("mail_read", {"id": "a1-42"})
    second, _ = mail.call("mail_read", {"id": "a1-42"})
    tokens = []
    for text in (first, second):
        begin = _re.search(r"^--- message body ([0-9a-f]{16}) ---$", text, _re.M)
        assert begin, text
        token = begin.group(1)
        assert text.rstrip().endswith(f"--- end of message body {token} ---")
        assert "on the porch, any time after six" in text[begin.end():]
        tokens.append(token)
    assert tokens[0] != tokens[1]


def test_read_falls_back_to_html_as_text(accounts) -> None:
    FakeIMAP.instances = []
    real = FakeIMAP.__init__

    def init(self, host, port, timeout=None, ssl_context=None):
        real(self, host, port, timeout, ssl_context)
        self.messages[43] = (b"()", _message(
            "Offer", "Olio <hi@example.com>",
            "<html><style>p{color:red}</style><body><p>A free <b>chair</b> &amp; table</p></body></html>",
            html=True))

    import unittest.mock as um
    with um.patch.object(FakeIMAP, "__init__", init):
        text, _ = mail.call("mail_read", {"id": "a1-43"})
    assert "A free chair & table" in text
    assert "<" not in text.split("\n\n", 1)[1] and "color:red" not in text


def test_read_caps_a_long_body(accounts) -> None:
    import unittest.mock as um
    real = FakeIMAP.__init__

    def init(self, host, port, timeout=None, ssl_context=None):
        real(self, host, port, timeout, ssl_context)
        self.messages[44] = (b"()", _message("Long", "x@example.com", "word " * 20000))

    with um.patch.object(FakeIMAP, "__init__", init):
        text, _ = mail.call("mail_read", {"id": "a1-44"})
    assert len(text) < mail.MAX_BODY_CHARS + 2000
    assert "truncated" in text


@pytest.mark.parametrize("bad", ["", "a1", "a9-42", "a1-x", "a1-42-1", 42])
def test_read_refuses_an_id_it_did_not_give(accounts, bad) -> None:
    text, is_error = mail.call("mail_read", {"id": bad})
    assert is_error


def test_read_of_a_missing_message_says_so(accounts) -> None:
    text, is_error = mail.call("mail_read", {"id": "a1-999"})
    assert is_error and "not found" in text


# --- accounts ----------------------------------------------------------------

def test_accounts_lists_addresses_and_never_passwords(accounts) -> None:
    text, is_error = mail.call("mail_accounts", {})
    assert not is_error
    assert "a1" in text and "owner@gmail.com" in text and "owner@example.net" in text
    assert "app-pass" not in text


def test_no_accounts_file_is_a_plain_answer(accounts) -> None:
    accounts.unlink()
    text, is_error = mail.call("mail_search", {})
    assert is_error and "no mail accounts" in text.lower()


@pytest.mark.parametrize("content", [
    "not json",
    '{"accounts": [{"id": "a1", "address": "x@gmail.com"}]}',
    '{"accounts": [{"id": "a1", "address": "x@gmail.com", "host": "h", "port": "993", "password": "p"}]}',
    '{"accounts": [{"id": "a-1", "address": "x@gmail.com", "host": "h", "port": 993, "password": "p"}]}',
])
def test_a_malformed_accounts_file_is_refused(accounts, content) -> None:
    accounts.write_text(content)
    text, is_error = mail.call("mail_accounts", {})
    assert is_error


def test_unknown_tool_is_an_error(accounts) -> None:
    _, is_error = mail.call("mail_send", {})
    assert is_error


def test_add_account_writes_a_private_file_and_checks_the_login(tmp_path, monkeypatch) -> None:
    FakeIMAP.instances = []
    monkeypatch.setattr(mail, "IMAP_FACTORY", FakeIMAP)
    path = tmp_path / "data" / "mail_accounts.json"
    monkeypatch.setattr(mail, "accounts_path", lambda: path)

    mail.add_account("Owner@Gmail.com", "abcd efgh ijkl mnop")
    mail.add_account("owner@example.net", "pw", host="mail.example.net")

    stored = json.loads(path.read_text())["accounts"]
    assert [a["id"] for a in stored] == ["a1", "a2"]
    assert stored[0]["host"] == "imap.gmail.com" and stored[0]["address"] == "owner@gmail.com"
    assert stored[0]["password"] == "abcdefghijklmnop", "Google shows app passwords with spaces"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert ("LOGIN", "owner@gmail.com") in _sent("LOGIN")


def test_add_account_saves_nothing_when_the_login_fails(tmp_path, monkeypatch) -> None:
    class Refusing(FakeIMAP):
        def login(self, user, password):
            raise mail.imaplib.IMAP4.error("[AUTHENTICATIONFAILED]")

    monkeypatch.setattr(mail, "IMAP_FACTORY", Refusing)
    path = tmp_path / "mail_accounts.json"
    monkeypatch.setattr(mail, "accounts_path", lambda: path)
    with pytest.raises(mail.MailError):
        mail.add_account("owner@gmail.com", "wrong")
    assert not path.exists()


def _refused_with(reason: bytes):
    class Refusing(FakeIMAP):
        def login(self, user, password):
            raise mail.imaplib.IMAP4.error(reason)  # imaplib raises the server's bytes
    return Refusing


def test_a_refused_sign_in_says_what_the_server_said(tmp_path, monkeypatch) -> None:
    """Google's reason tells a wrong address or account apart from IMAP being
    off. Without it, setup for a second user (2026-12-17) guessed "revoked"
    for an app password made on her other account, and a one-off script
    had to show what Google said."""
    monkeypatch.setattr(mail, "IMAP_FACTORY", _refused_with(b"[AUTHENTICATIONFAILED] Invalid credentials (Failure)"))
    monkeypatch.setattr(mail, "accounts_path", lambda: tmp_path / "m.json")
    with pytest.raises(mail.MailError) as refused:
        mail.add_account("owner@gmail.com", "abcdefghijklmnop")
    message = str(refused.value)
    assert '"[AUTHENTICATIONFAILED] Invalid credentials (Failure)"' in message
    assert "b'" not in message
    assert "the account it was made on" in message, "names the likeliest cause"


def test_the_server_reason_is_one_short_printable_line(tmp_path, monkeypatch) -> None:
    """A custom IMAP host is any server: its reason reaches the terminal and
    the agent, so no control characters and no essay."""
    monkeypatch.setattr(mail, "IMAP_FACTORY", _refused_with(b"NO \x1b[31mbad\x07\r\nnext " + b"x" * 2000))
    monkeypatch.setattr(mail, "accounts_path", lambda: tmp_path / "m.json")
    with pytest.raises(mail.MailError) as refused:
        mail.add_account("owner@example.net", "pw", host="mail.example.net")
    message = str(refused.value)
    assert message.isprintable()
    assert len(message) < 600


def test_a_non_gmail_address_needs_a_host(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(mail, "accounts_path", lambda: tmp_path / "m.json")
    with pytest.raises(mail.MailError):
        mail.add_account("owner@example.net", "pw")


def test_the_accounts_file_is_in_the_sandbox_hidden_data_dir() -> None:
    """The app passwords sit where bwrap mounts a tmpfs over every turn
    (boundaries.SECRET_PATHS): the agent can't read them."""
    from server.boundaries import SECRET_PATHS
    from server.config import settings
    assert mail.accounts_path().parent == settings.data_dir
    assert str(settings.data_dir) in SECRET_PATHS


# --- the relay ---------------------------------------------------------------

def test_the_relay_lists_the_four_tools() -> None:
    reply = mail_mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, lambda p, b: None)
    names = {t["name"] for t in reply["result"]["tools"]}
    assert names == {"mail_accounts", "mail_search", "mail_read", "mail_draft"}


def test_the_relay_posts_the_call_and_returns_the_answer() -> None:
    seen = {}

    def post(path, body):
        seen.update(path=path, body=body)
        return {"text": "two messages", "is_error": False}

    reply = mail_mcp.handle(
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "mail_search", "arguments": {"query": "x"}}}, post)
    assert seen == {"path": "/internal/mail/tool", "body": {"name": "mail_search", "arguments": {"query": "x"}}}
    assert reply["result"] == {"content": [{"type": "text", "text": "two messages"}], "isError": False}


def test_the_relay_refuses_a_tool_it_does_not_offer() -> None:
    reply = mail_mcp.handle(
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "mail_send"}},
        lambda p, b: pytest.fail("must not post"))
    assert "error" in reply


def test_the_relay_reports_an_unreachable_server() -> None:
    def post(path, body):
        raise OSError("no socket")

    reply = mail_mcp.handle(
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "mail_accounts"}}, post)
    assert reply["result"]["isError"] is True


def test_the_internal_endpoint_answers_a_tool_call(accounts) -> None:
    from fastapi.testclient import TestClient
    from server.app import internal_app

    with TestClient(internal_app) as client:
        reply = client.post("/internal/mail/tool", json={"name": "mail_accounts", "arguments": {}})
        assert reply.status_code == 200
        assert reply.json() == {"text": "a1: owner@gmail.com\na2: owner@example.net", "is_error": False}
        reply = client.post("/internal/mail/tool", json={"name": "mail_send", "arguments": {}})
        assert reply.json()["is_error"] is True


def test_search_and_accounts_are_vetted_but_reading_a_message_asks() -> None:
    """Like the Gmail connector on Mike's box: the list view is a standing
    grant, a full body is per occasion (marlow-settings.json, _connector_comment).
    On a scheduled run a prompt is a deny, so a brief works from snippets."""
    from server.boundaries import VETTED_PATHLESS_TOOLS
    policy = json.loads((Path(__file__).resolve().parent.parent / "deploy" / "marlow-settings.json").read_text())
    allow = set(policy["permissions"]["allow"])
    for tool in ("mcp__mail__mail_accounts", "mcp__mail__mail_search"):
        assert tool in VETTED_PATHLESS_TOOLS and tool in allow
    assert "mcp__mail__mail_read" not in VETTED_PATHLESS_TOOLS
    assert "mcp__mail__mail_read" not in allow


def test_removing_the_last_account_removes_the_file_and_add_works_again(accounts) -> None:
    mail.remove_account("a1")
    mail.remove_account("a2")
    assert not accounts.exists(), "no file means no mail tools on the next turn"
    mail.add_account("owner@gmail.com", "pw")
    assert [a.id for a in mail.load_accounts()] == ["a1"]


def test_an_empty_accounts_file_does_not_block_adding(accounts) -> None:
    accounts.write_text('{"accounts": []}')
    mail.add_account("owner@gmail.com", "pw")
    assert len(mail.load_accounts()) == 1


def test_an_account_can_be_named_by_address_in_any_case(accounts) -> None:
    text, is_error = mail.call("mail_search", {"account": " Owner@Gmail.com "})
    assert not is_error and "a1-42" in text


def test_gmail_is_decided_by_host_not_by_capability(accounts, monkeypatch) -> None:
    real = FakeIMAP.__init__

    def init(self, host, port, timeout=None, ssl_context=None):
        real(self, host, port, timeout, ssl_context)
        self.capabilities = ("IMAP4REV1",)

    monkeypatch.setattr(FakeIMAP, "__init__", init)
    mail.call("mail_search", {"account": "a1"})
    search = next(c for c in _sent("UID") if c[1] == "SEARCH")
    assert search[2] == "X-GM-RAW"


def test_flags_after_the_literal_are_still_read(accounts, monkeypatch) -> None:
    def uid(self, command, *args):
        self.commands.append(("UID", command, *args))
        if command == "SEARCH":
            return "OK", [b"41"]
        flags, raw = self.messages[41]
        return "OK", [(b"41 (UID 41 BODY[] {%d}" % len(raw), raw), b" FLAGS (\\Seen))"]

    monkeypatch.setattr(FakeIMAP, "uid", uid)
    text, _ = mail.call("mail_search", {"account": "a1"})
    line = next(l for l in text.splitlines() if "a1-41" in l)
    assert "unread" not in line


def test_the_tls_certificate_and_hostname_are_verified(accounts) -> None:
    """imaplib.IMAP4_SSL with no context uses ssl._create_stdlib_context(),
    which checks NEITHER (found by /security-review, 2026-12-11): anyone on
    the path could present a certificate and collect the app password at
    LOGIN. An app password is full access, not read-only."""
    import ssl
    mail.call("mail_accounts", {})
    mail.call("mail_search", {})
    contexts = [imap.ssl_context for imap in FakeIMAP.instances]
    assert contexts and all(
        c is not None and c.verify_mode == ssl.CERT_REQUIRED and c.check_hostname for c in contexts
    )


# --- drafts ------------------------------------------------------------------

def _appended() -> list:
    import email as _email, email.policy as _policy
    return [_email.message_from_bytes(m, policy=_policy.default)
            for imap in FakeIMAP.instances for m in imap.appended]


def test_a_draft_is_saved_to_drafts_flagged_as_a_draft(accounts) -> None:
    text, is_error = mail.call("mail_draft", {
        "account": "a1", "to": "friend@example.com", "subject": "Saturday", "body": "See you at ten.",
    })
    assert not is_error, text
    assert _sent("APPEND") == [("APPEND", '"[Gmail]/Drafts"', "(\\Draft)")]
    (draft,) = _appended()
    assert draft["From"] == "owner@gmail.com" and draft["To"] == "friend@example.com"
    assert draft["Subject"] == "Saturday" and "See you at ten." in draft.get_content()
    assert "not sent" in text.lower()


def test_a_reply_threads_under_the_original_and_goes_to_its_sender(accounts) -> None:
    text, is_error = mail.call("mail_draft", {"reply_to_id": "a1-42", "to": "Neighbour <n@example.org>",
                                              "body": "Thanks, I'll come by at seven."})
    assert not is_error, text
    (draft,) = _appended()
    original_id = draft["In-Reply-To"]
    assert original_id and original_id.endswith("@example.org>")
    assert original_id in draft["References"]
    assert draft["To"] == "Neighbour <n@example.org>"
    assert draft["Subject"] == "Re: Café pickup"
    assert draft["From"] == "owner@gmail.com"


def test_a_reply_keeps_an_existing_re(accounts, monkeypatch) -> None:
    real = FakeIMAP.__init__

    def init(self, host, port, timeout=None, ssl_context=None):
        real(self, host, port, timeout, ssl_context)
        self.messages[45] = (b"()", _message("RE: plans", "x@example.com", "hi"))

    monkeypatch.setattr(FakeIMAP, "__init__", init)
    mail.call("mail_draft", {"reply_to_id": "a1-45", "to": "x@example.com", "body": "ok"})
    assert _appended()[0]["Subject"] == "RE: plans"


def test_drafting_only_ever_appends_to_the_drafts_mailbox(accounts) -> None:
    mail.call("mail_draft", {"account": "a1", "to": "f@example.com", "subject": "s", "body": "b"})
    mail.call("mail_draft", {"reply_to_id": "a1-42", "to": "n@example.org", "body": "b"})
    sent = {c[1] if c[0] == "UID" else c[0] for imap in FakeIMAP.instances for c in imap.commands}
    assert sent <= {"LOGIN", "LIST", "SELECT", "SEARCH", "FETCH", "APPEND", "LOGOUT"}
    assert {c[1] for c in _sent("APPEND")} == {'"[Gmail]/Drafts"'}
    assert all(readonly for _, _, readonly in _sent("SELECT"))


def test_nothing_in_the_module_can_send() -> None:
    import ast
    tree = ast.parse(Path(mail.__file__).read_text())
    imported = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imported |= {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not imported & {"smtplib", "smtpd", "aiosmtplib", "subprocess", "urllib", "http", "requests"}


@pytest.mark.parametrize("args, why", [
    ({"to": "f@example.com", "subject": "s", "body": "b"}, "two accounts: which one"),
    ({"account": "a1", "subject": "s", "body": "b"}, "no recipient"),
    ({"account": "a1", "to": "not-an-address", "subject": "s", "body": "b"}, "bad address"),
    ({"account": "a1", "to": "f@example.com\nBcc: x@evil.example", "subject": "s", "body": "b"}, "header injection"),
    ({"account": "a1", "to": "f@example.com", "subject": "s\r\nBcc: x@evil.example", "body": "b"}, "header injection"),
    ({"account": "a1", "to": '"boss@company.example" <x@evil.example>', "subject": "s", "body": "b"},
     "a display name that is itself an address"),
    ({"account": "a1", "to": "f@example.com\u200b", "subject": "s", "body": "b"}, "invisible character"),
    ({"account": "a1", "to": "Boss \u202e <f@example.com>", "subject": "s", "body": "b"}, "bidi override"),
    ({"account": "a1", "to": "f@example.com", "subject": "s"}, "no body"),
    ({"account": "a1", "to": "f@example.com", "subject": "s", "body": "x" * 100001}, "too long"),
    ({"reply_to_id": "a1-999", "to": "n@example.org", "body": "b"}, "no such message"),
    ({"reply_to_id": "a1-42", "body": "b"}, "a reply names its recipient, so the card shows it"),
    ({"reply_to_id": "a1-42", "account": "a2", "to": "n@example.org", "body": "b"}, "account contradicts the reply"),
])
def test_a_bad_draft_is_refused_and_nothing_is_saved(accounts, args, why) -> None:
    text, is_error = mail.call("mail_draft", args)
    assert is_error, why
    assert not _sent("APPEND"), why


def test_an_account_without_a_drafts_mailbox_is_refused(accounts) -> None:
    text, is_error = mail.call("mail_draft", {"account": "a2", "to": "f@example.com", "subject": "s", "body": "b"})
    assert is_error and "drafts" in text.lower()
    assert not _sent("APPEND")


def test_drafting_asks_every_time() -> None:
    """Like the Gmail connector's create_draft on Mike's box: a draft goes in
    their mailbox under their name, so each one is approved, and a scheduled
    run (where a prompt is a deny) never writes one."""
    from server.boundaries import VETTED_PATHLESS_TOOLS
    policy = json.loads((Path(__file__).resolve().parent.parent / "deploy" / "marlow-settings.json").read_text())
    assert "mcp__mail__mail_draft" not in VETTED_PATHLESS_TOOLS
    assert "mcp__mail__mail_draft" not in policy["permissions"]["allow"]


def test_the_approval_card_shows_the_draft() -> None:
    from server.approval_summary import summarize
    summary = summarize("mcp__mail__mail_draft", {"to": "f@example.com", "subject": "Saturday", "body": "See you at ten."})
    assert summary["title"] == "mail: draft an email"
    shown = " ".join(p["text"] for p in summary["preview"])
    assert "f@example.com" in shown and "Saturday" in shown and "See you at ten." in shown


def test_a_reply_never_takes_its_recipient_from_reply_to(accounts) -> None:
    """The approval card shows only what the model passed, so the recipient
    must be one of those (/code-review 2026-12-11): a stranger's Reply-To
    would otherwise address the draft somewhere the user never saw."""
    _, is_error = mail.call("mail_draft", {"reply_to_id": "a1-42", "body": "b"})
    assert is_error and not _sent("APPEND")


def test_a_plain_drafts_folder_is_used_when_nothing_is_flagged(accounts, monkeypatch) -> None:
    def listing(self):
        self.commands.append(("LIST",))
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren) "/" "Drafts"']

    monkeypatch.setattr(FakeIMAP, "list", listing)
    text, is_error = mail.call("mail_draft", {"account": "a2", "to": "f@example.com", "subject": "s", "body": "b"})
    assert not is_error, text
    assert [c[1] for c in _sent("APPEND")] == ['"Drafts"']
