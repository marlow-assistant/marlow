"""scripts/rerun_unstarted_ci.py: a run that never got a runner is started
again; a run that tested something, or that a newer push replaced, is not.

Why it exists (2026-12-23): GitHub had no macOS runners to give, and `main`
showed a red ios badge for code no test had run on.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from rerun_unstarted_ci import MAX_RERUNS, GitHub, retry, should_rerun  # noqa: E402

# The shape GitHub reports for a job no runner took: the run is a failure, its
# job is cancelled, and it has no steps.
UNSTARTED = [{"name": "ios-test", "conclusion": "cancelled", "steps": []}]
TESTS_FAILED = [{"name": "ios-test", "conclusion": "failure", "steps": [{"name": "Test", "conclusion": "failure"}]}]
PASSED = [{"name": "ios-test", "conclusion": "success", "steps": [{"name": "Test", "conclusion": "success"}]}]


def run(**over):
    return {"id": 7, "status": "completed", "conclusion": "failure", "workflow_id": 3, "head_branch": "main", **over}


def test_a_run_no_runner_took_is_rerun():
    assert should_rerun(run(), UNSTARTED, newest_run_id=7)


@pytest.mark.parametrize("why, the_run, jobs, newest", [
    ("its tests failed", run(), TESTS_FAILED, 7),
    ("it passed", run(conclusion="success"), PASSED, 7),
    ("a newer push cancelled it while it was queued", run(conclusion="cancelled"), UNSTARTED, 7),
    # ios.yml cancels in-progress runs per branch, so this would kill the newer one.
    ("a newer run exists on the branch", run(), UNSTARTED, 8),
    ("it is still going", run(status="queued", conclusion=None), UNSTARTED, 7),
    ("one of its jobs did start", run(), UNSTARTED + TESTS_FAILED, 7),
    ("GitHub listed no jobs", run(), [], 7),
])
def test_anything_else_is_left_alone(why, the_run, jobs, newest):
    assert not should_rerun(the_run, jobs, newest), why


class FakeGitHub:
    """Each attempt is the jobs it ends with; a rerun moves to the next one."""

    def __init__(self, *attempts):
        self.attempts = list(attempts)
        self.reruns = 0
        self.polls_left = 0

    def run(self, run_id):
        if self.polls_left:
            self.polls_left -= 1
            return run(status="queued", conclusion=None)
        jobs = self.attempts[self.reruns]
        return run(conclusion="success" if jobs is PASSED else "failure")

    def jobs(self, run_id):
        return self.attempts[self.reruns]

    def newest_run_id(self, the_run):
        return 7

    def rerun(self, run_id):
        self.reruns += 1
        self.polls_left = 2  # a rerun is queued for a while first


@pytest.mark.parametrize("attempts, reruns", [
    ([TESTS_FAILED], 0),
    ([UNSTARTED, PASSED], 1),
    ([UNSTARTED, UNSTARTED, TESTS_FAILED], 2),
    ([UNSTARTED] * 9, MAX_RERUNS),
])
def test_it_keeps_trying_until_the_job_starts_or_the_limit(attempts, reruns):
    gh, slept = FakeGitHub(*attempts), []
    assert retry(gh, 7, slept.append) == reruns
    assert gh.reruns == reruns
    assert bool(slept) == bool(reruns)  # waits for each rerun to finish


def flaky_gh(monkeypatch, failures):
    """`gh api` that fails that many times, then answers. Returns the calls."""
    calls = []

    def fake_run(args, **kwargs):
        calls.append(args)
        if len(calls) <= failures:
            raise subprocess.CalledProcessError(1, args)
        return subprocess.CompletedProcess(args, 0, stdout='{"status": "completed"}')

    monkeypatch.setattr("rerun_unstarted_ci.subprocess.run", fake_run)
    monkeypatch.setattr("rerun_unstarted_ci.time.sleep", lambda _: None)
    return calls


def test_a_passing_github_error_does_not_end_an_hour_of_polling(monkeypatch):
    calls = flaky_gh(monkeypatch, failures=2)
    assert GitHub("o/r").run(7) == {"status": "completed"}
    assert len(calls) == 3


def test_an_error_that_lasts_is_raised(monkeypatch):
    calls = flaky_gh(monkeypatch, failures=99)
    with pytest.raises(subprocess.CalledProcessError):
        GitHub("o/r").run(7)
    assert len(calls) == 5


def test_a_rerun_request_is_sent_once(monkeypatch):
    # It may have worked despite the error, and a second would then be refused.
    calls = flaky_gh(monkeypatch, failures=1)
    with pytest.raises(subprocess.CalledProcessError):
        GitHub("o/r").rerun(7)
    assert len(calls) == 1
