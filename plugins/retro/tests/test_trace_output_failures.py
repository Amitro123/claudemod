"""trace.py reports a failure the tool call's exit status does not show (inspector review session, open item 18).

The invariant the digest promised: "N failed (exact)" says how many calls failed. A Bash call piped through `tail`
exits 0 whatever pytest printed, so a session full of failing tests read as `0 failed (exact)` and distill had
nothing to route. A call whose OUTPUT shows a failure is now listed apart, labelled approx, never added to the exact
count. The fixtures are output the programs really printed (pytest 8 and CPython 3.13, captured 2026-11-30).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from test_retro import Writer, TR, T  # noqa: F401  (also puts the scripts on the path)

FIX = Path(__file__).parent / "fixtures"


def digest_of(tmp: Path, calls):
    w = Writer()
    w.user("Fix the thing.")
    for i, (tool, inp, result, ok) in enumerate(calls, 1):
        w.call(f"c{i}", tool, inp, result, ok=ok)
    f = tmp / "s.jsonl"
    w.save(f)
    return TR.digest(T.load(f))


PYTEST_FAIL = (FIX / "pytest_failing_output.txt").read_text(encoding="utf-8")
PYTEST_PASS = (FIX / "pytest_passing_output.txt").read_text(encoding="utf-8")
TRACEBACK = (FIX / "python_traceback_output.txt").read_text(encoding="utf-8")


def test_a_failing_pytest_run_that_exited_zero_is_listed_as_an_output_failure(tmp_path):
    d = digest_of(tmp_path, [("Bash", {"command": "python3 -m pytest x -q 2>&1 | tail -30"}, PYTEST_FAIL, True)])
    assert d["stats"]["errors"] == 0, "the exact count stays what the tool reported"
    assert d["stats"]["output_failures"] == 1 and d["labels"]["output_failures"] == "approx"
    assert d["failures"][0]["kind"] == "output" and "2 failed" in d["failures"][0]["error"]


@pytest.mark.parametrize("output,why", [
    (PYTEST_FAIL, "pytest's summary line"), (TRACEBACK, "a Python traceback"),
    ("FAILED tests/test_a.py::test_x - assert 1 == 2", "a short-summary line alone, as `tail -3` leaves it"),
    ("E       NameError: name 'x' is not defined", "pytest's error line alone"),
    ("npm ERR! code ELIFECYCLE", "npm"), ("--- FAIL: TestThing (0.00s)", "go test"),
    ("src/a.ts(3,1): error TS2304: Cannot find name 'x'.", "tsc"),
], ids=lambda v: v[:20] if isinstance(v, str) and len(v) > 40 else None)
def test_output_failure_shapes(tmp_path, output, why):
    d = digest_of(tmp_path, [("Bash", {"command": "run it"}, output, True)])
    assert d["stats"]["output_failures"] == 1, why


@pytest.mark.parametrize("output,why", [
    (PYTEST_PASS, "a passing pytest run"), ("0 failed, 12 passed", "zero failures"),
    ("def handler():\n    raise ValueError('x')   # Traceback (most recent call last) is printed by python", "source that mentions it, not at a line start"),
    ("3 files changed", "ordinary output"), ("", "no output"),
], ids=["passing pytest", "zero failed", "source text", "ordinary", "empty"])
def test_output_that_is_not_a_failure_is_not_listed(tmp_path, output, why):
    d = digest_of(tmp_path, [("Bash", {"command": "run it"}, output, True)])
    assert d["stats"]["output_failures"] == 0, why


def test_reading_a_file_that_shows_a_traceback_is_not_a_failure(tmp_path):
    """A Read or Grep result is text from a file: only a command's own output can show its failure."""
    d = digest_of(tmp_path, [("Read", {"file_path": "/x/log.txt"}, TRACEBACK, True),
                             ("Grep", {"pattern": "FAILED"}, PYTEST_FAIL, True)])
    assert d["stats"]["output_failures"] == 0


def test_a_call_that_failed_by_status_is_counted_once(tmp_path):
    d = digest_of(tmp_path, [("Bash", {"command": "pytest"}, PYTEST_FAIL, False)])
    assert d["stats"]["errors"] == 1 and d["stats"]["output_failures"] == 0


def test_the_rendered_digest_names_both_counts_and_marks_the_approximate_one(tmp_path):
    d = digest_of(tmp_path, [("Bash", {"command": "pytest | tail"}, PYTEST_FAIL, True)])
    text = TR.render(d)
    assert "0 failed (exact)" in text and "1 whose output shows a failure (approx" in text
    assert "output shows a failure" in text.split("## Failures and what came next")[1].split("##")[0]


# ---- "Tried 3+ times": reading is not retrying -------------------------------------------------------------

@pytest.mark.parametrize("cmds,flagged", [
    ([f"sed -n {i},{i+5}p a.py" for i in range(1, 6)], False),
    ([f"grep -n x file{i}.py" for i in range(5)], False),
    ([f"git diff HEAD~{i}" for i in range(1, 5)], False),
    ([f"cat f{i}.txt" for i in range(4)], False),
    (["python3 build.py --try 1", "python3 build.py --try 2", "python3 build.py --try 3"], True),
    (["npm test -- a", "npm test -- b", "npm test -- c"], True),
], ids=["sed ranges", "grep files", "git diff", "cat", "script runs", "npm test"])
def test_tried_3_plus_ignores_read_only_looks(tmp_path, cmds, flagged):
    d = digest_of(tmp_path, [("Bash", {"command": c}, "ok", True) for c in cmds])
    assert bool(d["repeats"]) is flagged, d["repeats"]
