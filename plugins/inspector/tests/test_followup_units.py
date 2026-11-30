"""#217 G1/G2: units named as fixes, follow-up signals, and --unit given more than once.

A chain of follow-up PRs whose titles never say "fix" ("Close the gaps left by #1", "Guard remaining inputs") had
`likely fixes: 0` and no plan; several units could not be named, and a repeated --unit silently kept the last value.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "inspect" / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import evidence  # noqa: E402
from synth import commit, merge_pr, new_repo  # noqa: E402

NOTIFY = "def notify(user, msg):\n    send(user.email, msg)\n    log(msg)\n    return True\n"
NOTIFY_2 = "def notify(user, msg):\n    if user is None:\n        return False\n    send(user.email, msg)\n    log(msg)\n    return True\n"
NOTIFY_3 = ("def notify(user, msg):\n    if user is None or not msg:\n        return False\n    send(user.email, msg)\n"
            "    log(msg)\n    return True\n")
NOTIFY_4 = ("def notify(user, msg):\n    if user is None or not msg:\n        return False\n    queue(user.email, msg)\n"
            "    log(msg)\n    return True\n")


def chain(path: Path, with_fix: bool = False) -> Path:
    """#1 feature; #2 and #3 follow-ups that never say fix; #4 tests only; #5 a rename; #6 a follow-up with no phrase."""
    r = new_repo(path)
    commit(r, {"README.md": "# demo\n"}, "Initial commit")
    merge_pr(r, 1, "notifier", [({"src/notify.py": NOTIFY, "src/util.py": "def log(m):\n    print(m)\n"}, "Add the notifier")], "Add the notifier")
    merge_pr(r, 2, "gaps", [({"src/notify.py": NOTIFY_2}, "Guard a missing user")], "Close the gaps left by #1")
    merge_pr(r, 3, "rest", [({"src/notify.py": NOTIFY_3}, "Guard an empty message")], "Guard remaining empty inputs, follow-up to #2")
    merge_pr(r, 4, "tests", [({"tests/test_notify.py": "def test_notify():\n    assert True\n"}, "Cover notify")], "Remaining tests for the notifier")
    merge_pr(r, 5, "rename", [({"src/util.py": "def log(msg):\n    print(msg)\n"}, "Rename the log argument")], "Rename the log argument")
    merge_pr(r, 6, "queue", [({"src/notify.py": NOTIFY_4}, "Queue instead of sending")], "Notify instead of retry")
    if with_fix:
        merge_pr(r, 7, "realfix", [({"src/util.py": "def log(msg):\n    print(msg or '')\n"}, "fix: log crashed on None")], "fix: log crashed on None")
    return r


def labels(r: dict, key: str = "is_fix") -> list[str]:
    return [u["unit"] for u in r["timeline"] if u[key]]


@pytest.fixture(scope="module")
def repo(tmp_path_factory) -> Path:
    return chain(tmp_path_factory.mktemp("chain") / "repo")


@pytest.fixture(scope="module")
def repo_with_fix(tmp_path_factory) -> Path:
    return chain(tmp_path_factory.mktemp("chainfix") / "repo", with_fix=True)


def investigate(repo: Path, **kw) -> dict:
    return evidence.investigate(str(repo), github=False, history=50, **kw)


# ---- follow-up signals ---------------------------------------------------------------------------------------------------

def test_a_chain_with_no_fix_title_is_worked_from_its_follow_up_signals(repo):
    r = investigate(repo)
    assert labels(r) == ["#2", "#3"]
    assert [c["unit"] for c in r["follow_up_candidates"]] == ["#2", "#3"] and all(c["worked_as_fix"] for c in r["follow_up_candidates"])
    why = next(u for u in r["timeline"] if u["unit"] == "#2")["why"][0]
    assert why.startswith("follow-up signal: ") and "left by" in why and "(candidate, inferred)" in why
    assert "names earlier #1" in why
    assert "follow-up-candidate" in next(u for u in r["timeline"] if u["unit"] == "#3")["tags"]
    assert sorted(evidence.triage(r)) == ["#2", "#3"]


def test_the_summary_says_how_many_candidates_instead_of_ending_with_no_plan(repo):
    text = evidence.markdown(investigate(repo))
    assert "likely fixes: 2" in text
    assert "0 likely fixes by title, 2 candidates by follow-up signals worked as fixes (#2, #3)" in text


def test_a_unit_with_no_phrase_a_feature_and_a_tests_only_unit_are_not_candidates(repo):
    r = investigate(repo)
    candidates = {c["unit"] for c in r["follow_up_candidates"]}
    assert candidates.isdisjoint({"#1", "#4", "#5", "#6"})        # feature; tests-only; rename; no phrase


def test_a_real_fix_keeps_the_regex_verdict_and_candidates_are_only_listed(repo_with_fix):
    r = investigate(repo_with_fix)
    assert labels(r) == ["#7"]                                    # the regex verdict stands; nothing is promoted over it
    assert [c["unit"] for c in r["follow_up_candidates"]] == ["#2", "#3"]
    assert not any(c["worked_as_fix"] for c in r["follow_up_candidates"])
    text = evidence.markdown(r)
    assert "2 more candidates by follow-up signals, not worked (#2, #3): name them with --treat-as-fix" in text


def test_a_history_with_no_signal_at_all_says_how_to_name_units(tmp_path):
    r0 = new_repo(tmp_path / "plain")
    commit(r0, {"a.py": "x = 1\n"}, "Initial commit")
    merge_pr(r0, 1, "b", [({"a.py": "x = 2\n"}, "Change x")], "Change x")
    merge_pr(r0, 2, "c", [({"a.py": "x = 3\n"}, "Change x again")], "Notify instead of retry")
    r = investigate(r0)
    assert r["fixes"] == 0 and "follow_up_candidates" not in r
    assert "--treat-as-fix '#N' (repeatable)" in evidence.markdown(r)


@pytest.mark.parametrize("title, expected", [
    ("Close the gaps left by an earlier change", True),
    ("Follow-up: guard null", True),
    ("Guard remaining inputs", True),
    ("Siblings of the null check", True),
    ("Refactor the parser, see #3", False),       # a bare #N is no signal
    ("Cache results", False),
])
def test_signal_phrases(title, expected):
    assert bool(evidence.followup_signals([title], 9, {3})) is expected, title


def test_an_earlier_unit_is_named_only_when_it_is_older_and_known():
    got = evidence.followup_signals(["Close the gaps left by #3"], 9, {3})
    assert got[0] == "left by" and got[-1] == "names earlier #3" and len(got) <= 4
    assert "names earlier #12" not in " ".join(evidence.followup_signals(["Close the gaps left by #12"], 9, {3}))   # not a unit of this history
    assert "names earlier #12" not in " ".join(evidence.followup_signals(["Close the gaps left by #12"], 5, {12}))  # a later one


def test_a_pr_body_can_carry_the_signal(repo):
    r = investigate(repo)
    assert "#6" not in {c["unit"] for c in r["follow_up_candidates"]}
    shas = {u["unit"]: u for u in r["timeline"]}
    assert shas["#6"]["is_fix"] is False
    units = evidence.first_parent(str(repo), "HEAD", 50, None, set(), 1)
    worked = [u for u in units if u.pr == 6]
    evidence.fill_all_changes(str(repo), units, evidence.MONOREPO_ROOTS, "HEAD", 50, 1)
    for u in units:
        evidence.judge(u)
    out = evidence.followup_phase(worked, {1, 2, 3}, {6: "This one finishes the gaps left by #3."}, promote=False)
    assert [c["unit"] for c in out] == ["#6"] and "names earlier #3" in out[0]["signals"]


def test_a_feature_title_is_not_a_candidate_unless_it_names_an_earlier_unit(tmp_path):
    r0 = new_repo(tmp_path / "feat")
    commit(r0, {"a.py": "def f():\n    return 1\n"}, "Initial commit")
    merge_pr(r0, 1, "v", [({"a.py": "def f():\n    return 2\n"}, "Add the remaining validators")], "Add the remaining validators")
    merge_pr(r0, 2, "w", [({"a.py": "def f():\n    return 3\n"}, "Add the remaining checks left by #1")], "Add the remaining checks left by #1")
    r = investigate(r0)
    assert [c["unit"] for c in r["follow_up_candidates"]] == ["#2"]       # #1 is a feature with no earlier unit named


# ---- --treat-as-fix -----------------------------------------------------------------------------------------------------

def test_treat_as_fix_works_named_units_and_keeps_the_window(repo):
    r = investigate(repo, treat_as_fix=["#6", "#2"])
    assert labels(r) == ["#2", "#6"] and r["units"] == 7 and r["treat_as_fix"] == ["#6", "#2"]
    why = next(u for u in r["timeline"] if u["unit"] == "#6")["why"][0]
    assert why == "named with --treat-as-fix #6"
    assert not any(c["worked_as_fix"] for c in r.get("follow_up_candidates", []))     # the caller chose: no automatic promotion
    assert "named as fixes with --treat-as-fix: #6, #2" in evidence.markdown(r)


def test_treat_as_fix_accepts_a_sha_and_ignores_a_unit_that_is_already_a_fix(repo_with_fix):
    sha = next(u for u in investigate(repo_with_fix)["timeline"] if u["unit"] == "#5")["sha"]
    r = investigate(repo_with_fix, treat_as_fix=[sha[:10], "#7"])
    assert labels(r) == ["#5", "#7"]
    assert next(u for u in r["timeline"] if u["unit"] == "#7")["why"][0].startswith("title: ")      # not renamed to "named with"


def test_treat_as_fix_outside_the_window_or_unknown_is_an_error(repo):
    with pytest.raises(RuntimeError, match="not in the work window"):
        investigate(repo, limit=3, treat_as_fix=["#1"])
    with pytest.raises(RuntimeError, match="no unit #99"):
        investigate(repo, treat_as_fix=["#99"])


def test_a_removal_is_never_promoted(tmp_path):
    r0 = new_repo(tmp_path / "rm")
    commit(r0, {"a.py": "x = 1\n"}, "Initial commit")
    big = "".join(f"line {i}\n" for i in range(60))
    merge_pr(r0, 1, "add", [({"old.py": big}, "Add old module")], "Add old module")
    merge_pr(r0, 2, "drop", [({"old.py": None}, "Remove old module")], "Remove old module")
    r = investigate(r0, treat_as_fix=["#2"])
    assert next(u for u in r["timeline"] if u["unit"] == "#2")["is_fix"] is False


# ---- --unit repeated ----------------------------------------------------------------------------------------------------

def test_unit_given_twice_works_exactly_those_units_each_as_a_fix(repo):
    r = investigate(repo, unit=["#3", "#6"])
    assert [u["unit"] for u in r["timeline"]] == ["#3", "#6"] and labels(r) == ["#3", "#6"]
    assert r["unit"] == ["#3", "#6"]
    assert "unit #3, #6" in evidence.markdown(r)
    assert next(u for u in r["timeline"] if u["unit"] == "#6")["why"][0] == "named with --unit #6"


def test_a_single_unit_is_recorded_and_worked_as_before(repo):
    r = investigate(repo, unit="#6")
    assert r["unit"] == "#6" and [u["unit"] for u in r["timeline"]] == ["#6"] and labels(r) == ["#6"]
    assert "follow_up_candidates" not in r                      # a named unit is not second-guessed


def test_the_same_unit_twice_is_one_unit_and_a_bad_one_names_itself(repo):
    assert [u["unit"] for u in investigate(repo, unit=["#3", "#3"])["timeline"]] == ["#3"]
    with pytest.raises(RuntimeError, match="no unit #99"):
        investigate(repo, unit=["#3", "#99"])


def test_the_cli_repeats_unit_and_takes_treat_as_fix(repo, tmp_path, capsys):
    out = tmp_path / "run"
    assert evidence.main(["--repo", str(repo), "--unit", "#2", "--unit", "#6", "--no-github", "--out", str(out)]) == 0
    saved = json.loads((out / "evidence.json").read_text(encoding="utf-8"))
    assert [u["unit"] for u in saved["timeline"]] == ["#2", "#6"]
    out2 = tmp_path / "run2"
    assert evidence.main(["--repo", str(repo), "--treat-as-fix", "#6", "--no-github", "--out", str(out2)]) == 0
    assert json.loads((out2 / "evidence.json").read_text(encoding="utf-8"))["treat_as_fix"] == ["#6"]


def test_dossier_and_show_take_one_unit(repo, tmp_path, capsys):
    assert evidence.main(["--repo", str(repo), "--unit", "#2", "--unit", "#3", "--dossier", "--no-github"]) == 2
    err = capsys.readouterr().err
    assert "name one" in err and "#2, #3" in err
    assert evidence.main(["--repo", str(repo), "--show", "#2", "--unit", "#2", "--unit", "#3", "--json", str(tmp_path / "x.json")]) == 2


def test_the_help_says_unit_repeats_and_names_treat_as_fix(capsys):
    with pytest.raises(SystemExit):
        evidence.main(["--help"])
    out = capsys.readouterr().out
    assert "Repeatable: --unit" in out and "--treat-as-fix" in out


# ---- tests-only units stay out of the cases ------------------------------------------------------------------------------

def test_a_tests_only_fix_is_not_a_case(tmp_path):
    r0 = new_repo(tmp_path / "t")
    commit(r0, {"src/a.py": "def f():\n    return 1\n", "tests/test_a.py": "def test_a():\n    assert 1\n"}, "Initial commit")
    merge_pr(r0, 1, "fixsrc", [({"src/a.py": "def f():\n    return 2\n"}, "fix: f returned the wrong value")], "fix: f returned the wrong value")
    merge_pr(r0, 2, "fixtest", [({"tests/test_a.py": "def test_a():\n    assert f() == 2\n"}, "fix: flaky test")], "fix: flaky test")
    r = investigate(r0)
    assert labels(r) == ["#1", "#2"] and "tests-only" in next(u for u in r["timeline"] if u["unit"] == "#2")["tags"]
    assert evidence.triage(r) == ["#1"]
