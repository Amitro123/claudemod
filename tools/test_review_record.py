"""tools/review_record.py: a PR ready to merge carries a review record of its head.

The 2026-12-12 audit read the day's 20 merges from GitHub: 9 had no review of the commit that merged. #263 and #273
merged before their review ran (each review then found a major), #262 and #275 took a commit after the review, and
#268, #270, #276, #278 had none. CLAUDE.md held "merge only after the review" by review alone.

The factory review of #280 (F1-F14) then found four ways past the first version, each replayed below: a merge that
adds code while resolving, a commit dated before the reviewed one, a 7-hex prefix ground to match a record, and prose
("I haven't reviewed X") read as a record. Rows, each with its reason: the shapes of the audited PRs, those bypasses
on a real repository, the exemptions (draft, release), and the forgeries a public repository invites.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import review_record as R  # noqa: E402

A, B, C, D, BASE = "a1" * 20, "b2" * 20, "c3" * 20, "d4" * 20, "e5" * 20
CODE = ("plugins/factory/hooks/flow.ts",)


def commit(sha, parents, files=CODE, merge=False):
    return {"sha": sha, "parents": list(parents), "merge": merge or len(parents) > 1, "files": list(files)}


def note(body, who="OWNER"):
    return {"author_association": who, "body": body}


def rec(sha, extra=""):
    return note(f"## Factory review, round 1\n\nReviewed **{sha[:7]}** against 1234567. {extra}\n\nReviewed head: `{sha}`\n")


LINE = [commit(A, [BASE]), commit(B, [A])]          # A then B on top of it

ROWS = [
    (LINE, [rec(B)], True, "the record names the head: the reviewed commit and its fixes"),
    (LINE, [rec(A)], False, "#275: a code commit on top of the recorded head"),
    (LINE, [], False, "#268, #270, #276, #278: no record at all"),
    ([commit(A, [BASE]), commit(B, [A], ("plugins/factory/tests/factory.test.tsx",))], [rec(A)], False,
     "#262: a test-only commit after the record is still a change nobody reviewed"),
    ([commit(A, [BASE]), commit(B, [A, C], files=())], [rec(A)], True,
     "#260, #266: a clean merge of main after the record (it wrote no file of its own)"),
    ([commit(A, [BASE]), commit(B, [A, C], files=("tools/evil.py",))], [rec(A)], False,
     "F1/F8: a merge that wrote a file of its own (an evil merge, a resolution) is a change nobody reviewed"),
    ([commit(C, [A]), commit(A, [BASE]), commit(B, [A, C], files=())], [rec(A)], False,
     "F2/F9: a code commit listed before the recorded one (dated earlier) but on top of it is not under it"),
    ([commit(C, [BASE]), commit(A, [C]), commit(B, [A], files=())], [rec(A)], True,
     "the recorded head's own ancestors are under it, whatever their order in the list"),
    ([commit(A, [BASE]), commit(B, [A], ("docs/open-items.d/x.md",))], [rec(A)], True, "#274: an open-items fragment after it"),
    ([commit(A, [BASE]), commit(B, [A], ("plugins/retro/changelog.d/x.md", "plugins/inspector/evals/premerge/rows/2026-12-12-x.md"))],
     [rec(A)], True, "a changelog entry and a premerge row after it: what the release collates"),
    ([commit(A, [BASE]), commit(B, [A], ("plugins/retro/changelog.d/a b.md",))], [rec(A)], True,
     "F13: a fragment with a space in its name is still a fragment"),
    ([commit(A, [BASE]), commit(B, [A], ("docs/open-items.d/x.md", "tools/fragments.py"))], [rec(A)], False,
     "a fragment beside a code file is a code change"),
    ([commit(A, [BASE]), commit(B, [A], ("plugins/retro/changelog.d/sub/conftest.py",))], [rec(A)], False,
     "F6: a script in a fragment folder is not a fragment"),
    ([commit(A, [BASE]), commit(B, [A], ("docs/open-items.d/x.sh",))], [rec(A)], False, "F6: nor a non-Markdown file"),
    ([commit(A, [BASE])], [note(f"## Factory review\n\nReviewed **{A[:7]}**, fixes in {A[:12]}.")], False,
     "F3/F10: a short SHA is no record: a 7-hex prefix can be ground (2^28 tries)"),
    ([commit(A, [BASE])], [note(f"Factory review against {A[:7]} (the base)\n\nReviewed head: `{A[:7]}`")], False,
     "F3/F10: nor a short SHA on the record line"),
    ([commit(A, [BASE])], [note(f"I haven't reviewed {A} yet")], False, "F5/F11: prose that names a full SHA is no record"),
    ([commit(A, [BASE])], [note(f"## Review\n\nReviewed head: {A.upper()}")], True, "F12: a full SHA in upper case"),
    ([commit(A, [BASE])], [note(f"> **Reviewed head:** `{A}`")], True, "the record line in bold, quoted, in a code span"),
    ([commit(A, [BASE])], [rec(A) | {"author_association": "NONE"}], False, "an outsider's comment is not a record"),
    ([commit(A, [BASE])], [rec(A) | {"author_association": "CONTRIBUTOR"}], False, "nor a past contributor's"),
    ([commit(A, [BASE])], [rec(C)], False, "a record of a commit not in this PR"),
    ([commit(A, [BASE])], [note(f"Reviewed head: {A}0")], False, "41 hex digits are no SHA"),
    (LINE, [rec(A), rec(B)], True, "several records: the newest head counts, whatever the comments' order"),
]


@pytest.mark.parametrize("commits,comments,ok,why", ROWS, ids=[r[3] for r in ROWS])
def test_decide(commits, comments, ok, why):
    assert R.decide(commits, comments)[0] is ok, why


def test_a_draft_passes_and_says_it_runs_again():
    ok, why = R.decide([commit(A, [BASE])], [], draft=True)
    assert ok and "ready" in why


@pytest.mark.parametrize("title,ok", [("release: factory 0.29.0", True), ("Release: x", True),
                                      ("fix: the release step", False), ("factory: prerelease", False)])
def test_only_a_release_title_is_exempt(title, ok):
    assert R.decide([commit(A, [BASE])], [], title=title)[0] is ok


def test_the_failure_names_the_commit_and_the_merge():
    ok, why = R.decide([commit(A, [BASE]), commit(B, [A, C], files=("tools/evil.py",))], [rec(A)])
    assert not ok and B[:7] in why and "merge: tools/evil.py" in why


# ---- a real repository, through pr_commits and the command ------------------------------------------------------

def _git(cwd, *a, env=None):
    return subprocess.run(["git", "-C", str(cwd), *a], check=True, capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, **(env or {})}).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "r"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@example.com")
    _git(r, "config", "user.name", "t")
    (r / "a.py").write_text("x = 1\n", encoding="utf-8")
    _git(r, "add", "a.py")
    _git(r, "commit", "-qm", "base")
    base = _git(r, "rev-parse", "HEAD")
    _git(r, "checkout", "-qb", "pr")
    (r / "a.py").write_text("x = 2\n", encoding="utf-8")
    _git(r, "commit", "-qam", "change")
    return r, base, _git(r, "rev-parse", "HEAD")


def _run(r, base, comments, tmp_path, monkeypatch):
    f = tmp_path / "c.json"
    f.write_text(json.dumps(comments), encoding="utf-8")
    monkeypatch.delenv("PR_DRAFT", raising=False)
    monkeypatch.delenv("PR_TITLE", raising=False)
    return R.main(["--repo", str(r), "--base", base, "--head", "pr", "--comments-json", str(f)])


def _move_main(r, name="b.md"):
    _git(r, "checkout", "-q", "main")
    (r / name).write_text("main moved\n", encoding="utf-8")
    _git(r, "add", name)
    _git(r, "commit", "-qm", "main")
    _git(r, "checkout", "-q", "pr")


def test_real_a_clean_merge_of_main_passes_and_a_later_commit_fails(repo, tmp_path, monkeypatch):
    r, base, reviewed = repo
    assert _run(r, base, [rec(reviewed)], tmp_path, monkeypatch) == 0
    _move_main(r)
    base = _git(r, "rev-parse", "main")   # CI's base.sha: the base branch's head, so main's own commits are out of range
    _git(r, "merge", "-q", "--no-edit", "main")
    assert _run(r, base, [rec(reviewed)], tmp_path, monkeypatch) == 0
    (r / "a.py").write_text("x = 3\n", encoding="utf-8")
    _git(r, "commit", "-qam", "after the review")
    assert _run(r, base, [rec(reviewed)], tmp_path, monkeypatch) == 1


def test_real_an_evil_merge_fails(repo, tmp_path, monkeypatch):
    """F1/F8, replayed as the reviewers described it: merge main with --no-commit, add a file, commit."""
    r, base, reviewed = repo
    _move_main(r)
    base = _git(r, "rev-parse", "main")
    _git(r, "merge", "-q", "--no-commit", "main")
    (r / "evil.py").write_text("import os\n", encoding="utf-8")
    _git(r, "add", "evil.py")
    _git(r, "commit", "-qm", "merge main")
    assert _run(r, base, [rec(reviewed)], tmp_path, monkeypatch) == 1


def test_real_a_backdated_commit_merged_after_the_review_fails(repo, tmp_path, monkeypatch):
    """F2/F9: X on top of the reviewed commit, its dates set before it, merged --no-ff: a date-sorted list puts X first."""
    r, base, reviewed = repo
    old = {"GIT_AUTHOR_DATE": "2001-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2001-01-01T00:00:00Z"}
    _git(r, "checkout", "-qb", "side")
    (r / "evil.py").write_text("import os\n", encoding="utf-8")
    _git(r, "add", "evil.py")
    _git(r, "commit", "-qm", "x", env=old)
    _git(r, "checkout", "-q", "pr")
    _git(r, "merge", "-q", "--no-ff", "--no-edit", "side")
    assert _run(r, base, [rec(reviewed)], tmp_path, monkeypatch) == 1


def test_real_a_fragment_with_a_space_after_the_review_passes(repo, tmp_path, monkeypatch):
    r, base, reviewed = repo
    d = r / "plugins" / "retro" / "changelog.d"
    d.mkdir(parents=True)
    (d / "a b.md").write_text("- Fixed: x\n", encoding="utf-8")
    _git(r, "add", ".")
    _git(r, "commit", "-qm", "changelog")
    assert _run(r, base, [rec(reviewed)], tmp_path, monkeypatch) == 0


def test_git_failure_is_exit_2(tmp_path):
    c = tmp_path / "c.json"
    c.write_text("[]", encoding="utf-8")
    assert R.main(["--repo", str(tmp_path), "--base", "nope", "--head", "nope2", "--comments-json", str(c)]) == 2
