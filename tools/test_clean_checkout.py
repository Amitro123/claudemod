"""tools/clean_checkout.py: a gate sees the commit as CI does, not the working tree.

Release #246 passed its gate locally and failed in CI: `collate` had emptied `rows/`, git keeps no empty folder, and
the docs name it. Rows, each with its reason: the reported empty folder; an uncommitted edit and an untracked file,
the other things a working tree carries that a commit doesn't; the command's exit code passed through; the worktree
removed after a failing command; a ref that isn't a commit.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import clean_checkout as C  # noqa: E402


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@example.com", "-c", "user.name=T",
                    "-c", "commit.gpgsign=false", *args], check=True, capture_output=True, text=True, encoding="utf-8")


@pytest.fixture()
def repo(tmp_path):
    r = tmp_path / "r"
    (r / "rows").mkdir(parents=True)
    (r / "rows" / "a.md").write_text("row\n", encoding="utf-8")
    (r / "doc.md").write_text("committed\n", encoding="utf-8")
    git(r, "init", "-q", "-b", "main")
    git(r, "add", "-A")
    git(r, "commit", "-qm", "base")
    return r


def probe(code: str) -> list[str]:
    return [sys.executable, "-c", code]


@pytest.mark.parametrize("change,check,why", [
    (lambda r: (r / "rows" / "a.md").unlink() or git(r, "commit", "-qam", "empty rows"),
     "import os,sys; sys.exit(1 if os.path.isdir('rows') else 0)", "reported: an emptied folder is gone in CI's checkout"),
    (lambda r: (r / "doc.md").write_text("edited\n", encoding="utf-8"),
     "import sys; sys.exit(0 if open('doc.md').read() == 'committed\\n' else 1)", "an uncommitted edit is not tested"),
    (lambda r: (r / "new.md").write_text("x\n", encoding="utf-8"),
     "import os,sys; sys.exit(1 if os.path.exists('new.md') else 0)", "an untracked file is not there"),
])
def test_the_command_sees_the_commit_not_the_working_tree(repo, change, check, why):
    change(repo)
    assert C.run(repo, "HEAD", probe(check)) == 0, why


def test_the_exit_code_passes_through_and_the_worktree_goes(repo):
    assert C.run(repo, "HEAD", probe("import sys; sys.exit(3)")) == 3
    out = subprocess.run(["git", "-C", str(repo), "worktree", "list"], capture_output=True, text=True, encoding="utf-8").stdout
    assert len(out.strip().splitlines()) == 1, out


def test_a_ref_that_is_not_a_commit_is_refused(repo):
    assert C.run(repo, "no-such-ref", probe("pass")) == 2
