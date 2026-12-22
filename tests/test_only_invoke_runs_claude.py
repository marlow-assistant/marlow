"""CLAUDE.md's first hard constraint, as a check (2026-12-22): `server/invoke.py`
is the only module that runs `claude`, and nothing uses an Anthropic SDK.

invoke.py scrubs the environment, closes stdin and builds the argv. A second
caller would skip all three, and an SDK would bill an API key. Neither shows up
as a failing test anywhere else: the turn still works.

A caller has to name the binary somehow, so naming it is what this looks for.
A new entry in NAMES_ALLOWED needs a reason beside it.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SHIPPED = ("server", "hooks", "cron")

NAMES_ALLOWED = {
    # Runs it, and names it in its log lines.
    "server/invoke.py": {"claude_bin", "claude"},
    # Defines the setting and its default.
    "server/config.py": {"MARLOW_CLAUDE_BIN", "claude"},
    # Copies the setting into the crontab's environment. Runs nothing with it.
    "server/schedules.py": {"MARLOW_CLAUDE_BIN", "claude_bin"},
}


SDKS = {"anthropic", "claude_agent_sdk", "claude_code_sdk"}
# The bare binary or a path to it, or a shell line that runs it: followed by a
# flag or a quoted prompt, or by nothing because the rest is joined on.
COMMAND = re.compile(
    r"""(\S*/)?claude\s*|.*?(^|[\s;&|(/])claude\s+[-"'$].*|.*([;&|(]|\bexec)\s*(\S*/)?claude\s*""", re.S
)


def names_of_claude(source: str) -> set[str]:
    """Every way `source` names the claude binary or an Anthropic SDK."""
    tree = ast.parse(source)
    prose = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}  # docstrings
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= SDKS & {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found |= SDKS & {node.module.split(".")[0]}
        elif isinstance(node, ast.Attribute) and node.attr == "claude_bin":
            found.add("claude_bin")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in prose:
            if node.value in ("claude_bin", "MARLOW_CLAUDE_BIN"):
                found.add(node.value)
            elif COMMAND.fullmatch(node.value):
                found.add("claude")
    return found


@pytest.mark.parametrize(
    ("source", "found"),
    [
        ("subprocess.run([settings.claude_bin, '-p'])", "claude_bin"),
        ("getattr(settings, 'claude_bin')", "claude_bin"),
        ("os.environ['MARLOW_CLAUDE_BIN']", "MARLOW_CLAUDE_BIN"),
        ("subprocess.run(['claude', '-p', 'hi'])", "claude"),
        ("subprocess.run(['/usr/local/bin/claude', '-p'])", "claude"),
        ("os.system('claude -p hi')", "claude"),
        ("os.system(f'claude -p {prompt}')", "claude"),
        ("os.system('cd /tmp && claude --resume x')", "claude"),
        ("os.system(f'claude {args}')", "claude"),
        ("subprocess.run('claude ' + args, shell=True)", "claude"),
        ("subprocess.run('claude \"hi\"', shell=True)", "claude"),
        ("subprocess.run(['bash', '-c', 'exec claude'])", "claude"),
        ("import anthropic", "anthropic"),
        ("from anthropic.types import Message", "anthropic"),
        ("def f():\n    import claude_agent_sdk", "claude_agent_sdk"),
    ],
)
def test_it_catches_a_second_caller(source, found):
    assert names_of_claude(source) == {found}


@pytest.mark.parametrize(
    "source",
    [
        '"""Runs after `claude -p` returns."""',
        "# subprocess.run(['claude', '-p'])",
        "def f():\n    'claude -p is what invoke.py runs.'",
        "MODEL = 'claude-sonnet-5-6'",
        "HOST = 'api.anthropic.com'",
        "PATH = '~/.claude/settings.json'",
        "logger.info('claude exited with %s', code)",
    ],
)
def test_it_leaves_ordinary_mentions_alone(source):
    assert names_of_claude(source) == set()


def test_only_invoke_runs_claude():
    files = [p for d in SHIPPED for p in sorted((REPO / d).rglob("*.py"))]
    assert REPO / "server" / "invoke.py" in files
    extra = {}
    for path in files:
        rel = path.relative_to(REPO).as_posix()
        names = names_of_claude(path.read_text(encoding="utf-8")) - NAMES_ALLOWED.get(rel, set())
        if names:
            extra[rel] = sorted(names)
    assert not extra, f"only server/invoke.py may run claude (CLAUDE.md, hard constraints): {extra}"


def test_the_scan_sees_the_real_caller():
    # If invoke.py names the binary some new way, the scan has to learn it, or
    # it would miss a second caller doing the same.
    assert "claude_bin" in names_of_claude((REPO / "server" / "invoke.py").read_text(encoding="utf-8"))


def test_no_sdk_is_a_dependency():
    for path in sorted((REPO / "server").glob("requirements*.txt")):
        for line in path.read_text(encoding="utf-8").splitlines():
            assert not re.match(r"\s*(anthropic|claude)", line, re.I), f"{path.name}: {line}"
