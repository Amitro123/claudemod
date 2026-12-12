"""tools/review_record.py: a PR ready to merge carries a review record of its head.

The 2026-12-12 audit read the day's 20 merges from GitHub: 9 had no review of the commit that merged. #263 and #273
merged before their review ran (each review then found a major), #262 and #275 took a commit after the review, and
#268, #270, #276, #278 had none. CLAUDE.md held "merge only after the review" by review alone.

Rows, each with its reason: the shapes those PRs had (decided as the audit decided them), the record forms review-pr
wrote that day (quoted from the PRs, SHAs replaced), the exemptions (draft, release), and the forgeries a public
repository invites (an outsider's comment, the premerge output, a SHA not in the PR).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import review_record as R  # noqa: E402

A, B, C, D = "a1" * 20, "b2" * 20, "c3" * 20, "d4" * 20


def commit(sha, files=("plugins/factory/hooks/flow.ts",), merge=False):
    return {"sha": sha, "merge": merge, "files": [] if merge else list(files)}


def note(body, who="OWNER"):
    return {"author_association": who, "body": body}


# Record bodies as review-pr wrote them on 2026-12-11/12 (the SHAs replaced).
ROUND = f"## Factory review, round 2\n\nReviewed **{A[:7]}** against 1234567. The fixes are in **{B[:7]}** (head {B[:7]}), so this review is about the older commit."
FULL = f"## Factory review (review-pr skill)\n\nReviewed SHA: `{A}` (base: `origin/main`)"
PLAIN = f"Factory review of #264 at {A[:7]} against main (7654321). Checks: pytest tools, plugin validate."
AFTER = f"## Factory review, after the merge\n\nThis PR was merged before its review ran. The review covered **{A[:7]}**"

ROWS = [
    ([commit(A), commit(B)], [note(ROUND)], True, "review-pr's round record: the reviewed commit and its fixes, the fixes are the head"),
    ([commit(A)], [note(FULL)], True, "the full 40-character SHA form"),
    ([commit(A)], [note(PLAIN)], True, "the one-line form (#264, #271)"),
    ([commit(A), commit(B)], [], False, "#268, #270, #276, #278: no record at all"),
    ([commit(A), commit(B)], [note(FULL)], False, "#275: a code commit after the record (ecc13ad changed register.tsx)"),
    ([commit(A), commit(B, ("plugins/factory/tests/factory.test.tsx",))], [note(FULL)], False,
     "#262: a test-only commit after the record is still a change nobody reviewed"),
    ([commit(A), commit(B, merge=True)], [note(FULL)], True, "#260, #266: only a merge of main after the record"),
    ([commit(A), commit(B, ("docs/open-items.d/x.md",))], [note(FULL)], True, "#274: only an open-items fragment after it"),
    ([commit(A), commit(B, ("plugins/retro/changelog.d/x.md", "plugins/inspector/evals/premerge/rows/2026-12-12-x.md"))],
     [note(FULL)], True, "a changelog entry and a premerge row after it: what the release collates"),
    ([commit(A), commit(B, ("docs/open-items.d/x.md", "tools/fragments.py"))], [note(FULL)], False,
     "a fragment beside a code file is a code change"),
    ([commit(A), commit(B), commit(C, merge=True)], [note(ROUND)], True, "fixes, then a merge of main"),
    ([commit(A), commit(B), commit(C), commit(D, merge=True)], [note(ROUND)], False, "a code commit hidden before a merge"),
    ([commit(A)], [note(AFTER)], True,
     "a record written after a merge still names the commit: GitHub already merged it, the check is for the next PR"),
    ([commit(A)], [note(FULL, who="NONE")], False, "an outsider's comment is not a record (a public repository)"),
    ([commit(A)], [note(FULL, who="CONTRIBUTOR")], False, "nor a past contributor's"),
    ([commit(A)], [note(f"```\npremerge: 4 of 4 answered, 0 yes. review {A[:7]}\n```")], False,
     "the premerge output names no review"),
    ([commit(A)], [note(f"Looks good, merging {A[:7]}")], False, "a comment that never says review"),
    ([commit(A)], [note(f"## Factory review\n\nReviewed **{C[:7]}**.")], False, "a record of a commit not in this PR"),
    ([commit(A)], [note(f"## Factory review\n\nReviewed **{A[:6]}**.")], False, "six hex digits are not a SHA here"),
    ([commit(A), commit(B)], [note(f"## Review\n\nReviewed **{B[:7]}**."), note(f"## Review\n\nReviewed **{A[:7]}**.")],
     True, "the latest commit any record names counts, whatever the comments' order"),
]


@pytest.mark.parametrize("commits,comments,ok,why", ROWS, ids=[r[3] for r in ROWS])
def test_decide(commits, comments, ok, why):
    assert R.decide(commits, comments)[0] is ok, why


def test_a_draft_passes_and_says_it_runs_again():
    ok, why = R.decide([commit(A)], [], draft=True)
    assert ok and "ready" in why


@pytest.mark.parametrize("title,ok", [("release: factory 0.29.0", True), ("Release: x", True),
                                      ("fix: the release step", False), ("factory: prerelease", False)])
def test_only_a_release_title_is_exempt(title, ok):
    assert R.decide([commit(A)], [], title=title)[0] is ok


def test_the_failure_names_the_unreviewed_commit():
    ok, why = R.decide([commit(A), commit(B)], [note(FULL)])
    assert not ok and B[:7] in why and "flow.ts" in why


def _git(cwd, *a):
    subprocess.run(["git", "-C", str(cwd), *a], check=True, capture_output=True, text=True, encoding="utf-8")


def _sha(cwd, ref="HEAD"):
    return subprocess.run(["git", "-C", str(cwd), "rev-parse", ref], check=True, capture_output=True, text=True,
                          encoding="utf-8").stdout.strip()


def test_a_real_repository_through_the_command(tmp_path, monkeypatch):
    """pr_commits on a real range: a fix after the record fails, a merge of main after it passes."""
    r = tmp_path / "r"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@example.com")
    _git(r, "config", "user.name", "t")
    (r / "a.py").write_text("x = 1\n", encoding="utf-8")
    _git(r, "add", "a.py")
    _git(r, "commit", "-qm", "base")
    base = _sha(r)
    _git(r, "checkout", "-qb", "pr")
    (r / "a.py").write_text("x = 2\n", encoding="utf-8")
    _git(r, "commit", "-qam", "change")
    reviewed = _sha(r)
    comments = tmp_path / "c.json"
    comments.write_text(json.dumps([note(f"## Factory review\n\nReviewed **{reviewed[:7]}**.")]), encoding="utf-8")
    monkeypatch.delenv("PR_DRAFT", raising=False)
    monkeypatch.delenv("PR_TITLE", raising=False)
    assert R.main(["--repo", str(r), "--base", base, "--head", "pr", "--comments-json", str(comments)]) == 0

    _git(r, "checkout", "-q", "main")
    (r / "b.md").write_text("main moved\n", encoding="utf-8")
    _git(r, "add", "b.md")
    _git(r, "commit", "-qm", "main")
    _git(r, "checkout", "-q", "pr")
    _git(r, "merge", "-q", "--no-edit", "main")
    assert R.main(["--repo", str(r), "--base", base, "--head", "pr", "--comments-json", str(comments)]) == 0

    (r / "a.py").write_text("x = 3\n", encoding="utf-8")
    _git(r, "commit", "-qam", "after the review")
    assert R.main(["--repo", str(r), "--base", base, "--head", "pr", "--comments-json", str(comments)]) == 1


def test_git_failure_is_exit_2(tmp_path):
    c = tmp_path / "c.json"
    c.write_text("[]", encoding="utf-8")
    assert R.main(["--repo", str(tmp_path), "--base", "nope", "--head", "nope2", "--comments-json", str(c)]) == 2
