"""The shipped prompts work on a box whose mail, calendar and chats are our
own tools (mail_*, cal_*, chats_*) as well as on one with the claude.ai
Gmail and Calendar connectors (docs/tasks/marlow-for-l.md).

CLAUDE.md maps one onto the other, but each job opened with "If Gmail is
available (check `ToolSearch`)". Our servers load up front, so ToolSearch
finds no "gmail" there, and a job read literally goes quiet: the check-in
would answer `[silent]` every run with nobody the wiser. So every prompt
that names a connector names our tool beside it."""
from __future__ import annotations

from pathlib import Path

import pytest

IDENTITY = Path(__file__).resolve().parent.parent / "identity"
PROMPTS = sorted([IDENTITY / "FIRST-RUN.md", *(IDENTITY / "cron").glob("*.md")])


@pytest.mark.parametrize("path", PROMPTS, ids=lambda p: p.name)
def test_a_prompt_that_names_gmail_names_our_mail_tool_too(path: Path) -> None:
    text = path.read_text()
    if "Gmail" in text or "search_threads" in text:
        assert "mail_search" in text, f"{path.name} names Gmail but not mail_search"


@pytest.mark.parametrize("path", PROMPTS, ids=lambda p: p.name)
def test_a_prompt_that_names_google_calendar_names_our_calendar_tool_too(path: Path) -> None:
    text = path.read_text()
    if "Google Calendar" in text or "list_events" in text:
        assert "cal_events" in text, f"{path.name} names Google Calendar but not cal_events"


@pytest.mark.parametrize("path", PROMPTS, ids=lambda p: p.name)
def test_a_gmail_query_comes_with_what_to_do_on_other_accounts(path: Path) -> None:
    """mail_search matches a query as plain text over a year on a non-Gmail
    account, so `in:inbox newer_than:4h` finds nothing there. Left out, it
    lists the last two days on every account."""
    text = path.read_text()
    if "newer_than:" in text:
        assert "leave the query out" in text, path.name


@pytest.mark.parametrize("name", ["email-flash.md", "morning.md"])
def test_the_check_in_and_the_briefing_look_at_unread_chats(name: str) -> None:
    text = " ".join((IDENTITY / "cron" / name).read_text().split())
    assert "chats_list" in text and "unread_only" in text, name
    # chats_read asks their phone; nobody is there to approve on a
    # scheduled run, so the jobs work from the list.
    assert "chats_read" not in text or "never `chats_read`" in text, name
