"""scripts/reset-onboarding.sh, run with systemctl, sudo and hostname faked
on PATH. It needs root and a real box, so the fakes only record what it would
have done: which unit it stops, whose files it touches, and the update.sh it
runs at the end. MARLOW_SERVER_REPO points the checkout at a temp dir, as it
does for update.sh, so the update.sh it runs is a fake too."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "reset-onboarding.sh"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")

FAKE_SUDO = """#!/usr/bin/env bash
echo "sudo $*" >> "$CALLS"
case "$*" in
    *rev-list*) echo 0123456789abcdef ;;
    *--abbrev-ref*) echo main ;;
esac
"""
FAKE_SYSTEMCTL = """#!/usr/bin/env bash
echo "systemctl $*" >> "$CALLS"
"""
FAKE_HOSTNAME = """#!/usr/bin/env bash
echo testbox
"""
FAKE_UPDATE = """#!/usr/bin/env bash
echo "update.sh MARLOW_USER=${MARLOW_USER:-} $*" >> "$CALLS"
"""


def _fake(path: Path, text: str) -> None:
    path.write_text(text)
    path.chmod(0o755)


def _run(tmp_path: Path, *args: str, user: str | None = None):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    _fake(bin_dir / "sudo", FAKE_SUDO)
    _fake(bin_dir / "systemctl", FAKE_SYSTEMCTL)
    _fake(bin_dir / "hostname", FAKE_HOSTNAME)
    repo = tmp_path / "repo"
    (repo / "deploy").mkdir(parents=True, exist_ok=True)
    _fake(repo / "deploy" / "update.sh", FAKE_UPDATE)
    calls = tmp_path / "calls.log"
    calls.write_text("")
    env = {
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "CALLS": str(calls),
        "MARLOW_SERVER_REPO": str(repo),
    }
    if user is not None:
        env["MARLOW_USER"] = user
    r = subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, env=env)
    # The script moves old state into a fresh /var/tmp dir; the fakes moved
    # nothing, so it is empty.
    m = re.search(r"moved to (\S+)", r.stdout)
    if m and Path(m.group(1)).is_dir():
        shutil.rmtree(m.group(1))
    return r, calls.read_text().splitlines()


def test_another_instance_resets_its_own_unit_and_files(tmp_path: Path) -> None:
    """L's instance: marlow-server@l, /home/l, run as l. The script used to
    name marlow's throughout, so on L's instance it would have reset Mike's."""
    r, calls = _run(tmp_path, "testbox", user="l")
    assert r.returncode == 0, r.stderr
    assert "systemctl stop marlow-server@l" in calls
    as_user = [c for c in calls if c.startswith("sudo ")]
    assert as_user and all(c.startswith("sudo -u l ") for c in as_user), as_user
    assert any("/home/l/marlow-identity" in c for c in as_user)
    assert not any(c.startswith("systemctl") and c.split()[-1] == "marlow-server" for c in calls)
    assert not any("/home/marlow/" in c for c in calls)


def test_the_first_instance_is_still_the_default(tmp_path: Path) -> None:
    r, calls = _run(tmp_path, "testbox")
    assert r.returncode == 0, r.stderr
    assert "systemctl stop marlow-server" in calls
    assert any(c.startswith("sudo -u marlow ") and "/home/marlow/marlow-identity" in c for c in calls)


def test_it_ends_with_update_sh_for_the_same_instance_and_branch(tmp_path: Path) -> None:
    """Going back to the seed commit also takes CLAUDE.md, FIRST-RUN.md and
    the shipped job prompts back to what install.sh seeded, so Marlow would
    run on rules older than its code. update.sh reinstalls them; on the
    branch the checkout is on, since a test box may be parked on one."""
    r, calls = _run(tmp_path, "testbox", user="l")
    assert r.returncode == 0, r.stderr
    assert calls[-1] == "update.sh MARLOW_USER=l --branch main"


def test_a_user_name_that_is_not_plain_is_refused(tmp_path: Path) -> None:
    r, calls = _run(tmp_path, "testbox", user="l; rm -rf /")
    assert r.returncode != 0
    assert calls == []


def test_the_wrong_hostname_does_nothing(tmp_path: Path) -> None:
    r, calls = _run(tmp_path, "otherbox", user="l")
    assert r.returncode == 2
    assert calls == []
