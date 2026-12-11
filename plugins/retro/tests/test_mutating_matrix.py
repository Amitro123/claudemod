"""agent-audit's "read-only brief, ran: ..." flag: a command counts only when it changes something outside scratch.

Retro of 2026-12-11, R1: all three "broke the brief's read-only rule" tags in that run were scratch work the
brief allowed (a repo built under the scratchpad, `git commit` passed as a string to a guard function). Each row:
a command, whether it changes something outside scratch, and why the row is here. The table covers these shapes,
not every shell form.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from test_retro import Writer  # noqa: F401  (puts the scripts on the path)
import agents as A  # noqa: E402

CWD = Path("/home/user/repo")
SCR = "/tmp/claude-0/s/1/scratchpad"

ROWS: list[tuple[str, bool, str]] = [
    # the three commands of the 2026-12-11 run
    (f"bash -c 'cd {SCR}/g && git init -q r && cd r && git add -A && git commit -qm c'", False,
     "bash -c whose cd goes into the scratchpad first"),
    (f"printf '%s\\n' 'set -e' 'R={SCR}/t/repo' 'rm -rf $R; git init -q $R; cd $R' 'git commit -qm c' > {SCR}/t/s.sh", False,
     "a script written as quoted text, not run"),
    ("bun -e \"const m = await import('/r/route.ts'); for (const c of ['git clone /r /tmp/x', 'git --git-dir=/tmp/x/.git commit -m m']) console.log(m.f(c))\"",
     False, "git commit only as a string handed to a function"),
    # the controls: the flag must still fire
    ("git commit -m fix", True, "a commit in the agent's own folder, the checkout"),
    ("git add -A && git commit -qm x", True, "the same after &&"),
    ("cd /home/user/repo && git reset --hard", True, "a cd into the checkout"),
    (f"cd {SCR} && cd /home/user/repo && git push", True, "a later cd back out of scratch"),
    (f"bash -c 'git -C /home/user/repo commit -m m'", True, "bash -c into the checkout"),
    ("rm -rf build", True, "rm in the checkout"),
    ("gh pr merge 5", True, "not git, not a path: always counts"),
    ("git commit -m 'msg' ; echo done", True, "a quoted message does not hide the commit"),
    # neighbours
    (f"git -C {SCR}/r commit -m m", False, "git -C into scratch"),
    (f"git --git-dir={SCR}/r/.git commit -m m", False, "--git-dir= into scratch"),
    (f"git --git-dir {SCR}/r/.git --work-tree {SCR}/r add -A", False, "--git-dir and --work-tree as separate words"),
    ("git -C /tmp/../home/user/repo commit -m m", True, "a /tmp path that resolves into the checkout"),
    (f"rm -rf {SCR}/old", False, "rm of a scratch folder"),
    (f"rm -rf {SCR}/old build", True, "rm of scratch and of the checkout"),
    ("rm -rf $R", True, "an unexpanded variable: unknown, counts"),
    (f"cd {SCR}/r; git commit -qm c", False, "; as the separator"),
    (f'cd "{SCR}/r" && git commit -qm c', False, "a quoted cd target"),
    ("cd r && git commit -qm c", True, "a relative cd inside the checkout"),
    ("echo 'git push' | tee /dev/null", False, "a quoted string in a pipe"),
    ("git commit -m 'unbalanced", True, "unparseable: falls back to the plain match, which counts"),
    ("ls -la", False, "nothing that changes anything"),
]


@pytest.mark.parametrize("command,counts,why", ROWS, ids=[r[2] for r in ROWS])
def test_mutating_outside_scratch(command: str, counts: bool, why: str) -> None:
    assert bool(A.mutating_outside_scratch(command, CWD)) is counts, why


def test_powershell_keeps_the_plain_match() -> None:
    # PowerShell isn't parsed as a POSIX shell: the plain match stands, as before.
    assert A.mutating_outside_scratch("Remove-Item -Recurse x", CWD, shell="PowerShell")
    assert A.mutating_outside_scratch(f"cd {SCR}; git commit -m m", CWD, shell="PowerShell")
