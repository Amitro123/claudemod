"""retro mask(): a user name in a home path is masked in every form a transcript carries it (inspector lead L27).

Broken invariant: mask() hides "user names in paths" (its docstring). HOME_RE took the name only up to the first
space, so `C:/Users/Jane Doe/proj` kept "Doe"; its lookbehind rejected `/Users/` after a word character, so WSL's
`/mnt/c/Users/jdoe` was not masked; and the `\\\\wsl$\\<distro>\\home\\<name>` form had no rule at all.

Rows, each with its reason: the reported Windows name with a space (both slash forms), the WSL mount and both
WSL UNC hosts, a Linux home with a space; controls that must not change (the plain forms already masked, and
words after a home path that are not part of a path). The table covers these shapes, not every variant.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "distill" / "scripts"))
import transcript  # noqa: E402

# (text, must be gone, must stay, why)
ROWS = [
    ("cd C:/Users/Jane Doe/proj", ["Jane", "Doe"], ["/proj", "C:/Users/[user]"], "reported: a Windows name with a space, forward slashes"),
    ("cd C:\\Users\\Jane Doe\\repo", ["Jane", "Doe"], ["\\repo"], "the same name, backslashes"),
    ("ls /mnt/c/Users/jdoe/x", ["jdoe"], ["/x", "/mnt/c/Users/[user]"], "reported: WSL's mount of a Windows home"),
    ("open \\\\wsl$\\Ubuntu\\home\\jdoe\\x", ["jdoe"], ["\\x", "Ubuntu"], "reported: the WSL UNC host"),
    ("open \\\\wsl.localhost\\Ubuntu\\home\\jdoe\\x", ["jdoe"], ["\\x"], "the newer WSL UNC host"),
    ("cd /home/Jane Doe/src", ["Jane", "Doe"], ["/src"], "a Linux home with a space"),
    ("cd C:\\Users\\jdoe\\repo", ["jdoe"], ["\\repo"], "control: the plain Windows form"),
    ("cd /Users/jdoe/x", ["jdoe"], ["/x"], "control: macOS"),
    ("ls /home/jdoe then cd src", ["jdoe"], ["then cd src"], "control: words after a home path that are not a path stay"),
    ("see /home/jdoe", ["jdoe"], ["see /home/[user]"], "control: a home path at the end of the text"),
]


@pytest.mark.parametrize("text,gone,stay,why", ROWS, ids=[r[3] for r in ROWS])
def test_home_path(text, gone, stay, why):
    out = transcript.mask(text)
    assert [g for g in gone if g in out] == [], (why, out)
    assert [s for s in stay if s not in out] == [], (why, out)


# ---- the same forms in lint_skill.py's private-data check -------------------------------------------------------
# The lint flagged only `C:\Users\<name>` and `/Users/<name>`, with its own copy of the pattern: a draft carrying
# `/home/jdoe`, `C:/Users/jdoe` (a `\b` before `/` never matches after `:`), a WSL path or a spaced name passed.
# It now uses HOME_RE itself, whose name class excludes `[`, so an already-masked `[user]` is not flagged.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lint_skill as L  # noqa: E402
from test_retro import write_skill  # noqa: E402

COMPLETE = "## Procedure\n\n1. Run it.\n\n## Gotchas\n\n- x\n\n## Output\n\nA table.\n\nBudget: 10 tool calls.\n"
LINT_ROWS = [
    ("cd /home/jdoe/repo", True, "a Linux home: was never checked"),
    ("cd C:/Users/jdoe/repo", True, "a Windows home with forward slashes"),
    ("cd /mnt/c/Users/jdoe/repo", True, "WSL's mount"),
    ("cd C:/Users/Jane Doe/repo", True, "a name with a space"),
    ("cd C:\\Users\\jdoe\\repo", True, "control: the form it already caught"),
    ("cd /home/[user]/repo", False, "control: already masked"),
    ("cd C:\\Users\\[user]\\repo", False, "control: already masked, Windows"),
]


@pytest.mark.parametrize("text,flagged,why", LINT_ROWS, ids=[r[2] for r in LINT_ROWS])
def test_lint_flags_a_home_path_in_a_draft(tmp_path, text, flagged, why):
    d = tmp_path / "my-skill"
    write_skill(d, COMPLETE + "\n" + text + "\n")
    errors = L.lint(d)[0]
    assert any("home-path" in e for e in errors) is flagged, (why, errors)
