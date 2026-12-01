"""Parsed git output must not depend on the caller's colour settings (review finding F4).

The invariant: every `git` an inspector script runs and then parses prints plain text, whatever
`color.*` the user, the system or the environment sets. A setting is turned on through GIT_CONFIG_* (what
`git -c` on a parent process and a CI image do), not written into the test repository.

The settings chosen: `color.ui=always` (the one that broke ten tests), then the command-specific keys that
override `color.ui` (so a fix that only sets `color.ui` still fails), and `color.ui` together with a
command key (the two layers at once).
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).parent
for sub in ("inspect", "audit"):
    sys.path.insert(0, str(HERE.parent / "skills" / sub / "scripts"))

import context  # noqa: E402
import evidence  # noqa: E402
import scan  # noqa: E402
import snapshot  # noqa: E402

COLOR_SETTINGS = {
    "ui always": [("color.ui", "always")],
    "diff always only": [("color.diff", "always")],
    "grep always only": [("color.grep", "always")],
    "branch always only": [("color.branch", "always")],
    "ui and grep always": [("color.ui", "always"), ("color.grep", "always")],
}


def set_git_config(monkeypatch, pairs):
    """Add pairs to whatever GIT_CONFIG_* the environment already carries (a cloud image sets some)."""
    n = int(os.environ.get("GIT_CONFIG_COUNT", "0"))
    for i, (k, v) in enumerate(pairs, start=n):
        monkeypatch.setenv(f"GIT_CONFIG_KEY_{i}", k)
        monkeypatch.setenv(f"GIT_CONFIG_VALUE_{i}", v)
    monkeypatch.setenv("GIT_CONFIG_COUNT", str(n + len(pairs)))


def git_in(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True,
                          encoding="utf-8").stdout


@pytest.fixture()
def repo(tmp_path):
    r = tmp_path / "r"
    r.mkdir()
    git_in(r, "init", "-q", "-b", "main")
    for k, v in (("user.email", "t@example.com"), ("user.name", "T"), ("commit.gpgsign", "false")):
        git_in(r, "config", k, v)
    (r / "a.py").write_text("def a():\n    return 1\n")
    git_in(r, "add", "-A")
    git_in(r, "commit", "-qm", "one")
    (r / "a.py").write_text("def a():\n    return 2  # needle\n")
    git_in(r, "add", "-A")
    git_in(r, "commit", "-qm", "two")
    return r


# each wrapper, and a command whose output colour would change
WRAPPERS = {
    "evidence.git": lambda r, *a: evidence.git(str(r), *a),
    "scan.run": lambda r, *a: scan.run(r, *a),
    "context.git": lambda r, *a: context.git(r, *a)[1],
    "snapshot.git": lambda r, *a: snapshot.git(str(r), *a),
}
COMMANDS = {
    "diff": ("diff", "HEAD~1", "HEAD"),
    "grep": ("grep", "-n", "needle"),
    "branch": ("branch", "--list"),
    "show": ("show", "--format=%H", "HEAD"),
}


@pytest.mark.parametrize("setting", COLOR_SETTINGS)
@pytest.mark.parametrize("wrapper", WRAPPERS)
@pytest.mark.parametrize("command", COMMANDS)
def test_no_escape_sequences_reach_a_parser(repo, monkeypatch, setting, wrapper, command):
    set_git_config(monkeypatch, COLOR_SETTINGS[setting])
    # sanity: the setting really colours plain git, so a pass means the wrapper turned it off
    out = WRAPPERS[wrapper](repo, *COMMANDS[command])
    assert out.strip(), "the command printed nothing: the test would pass for the wrong reason"
    assert "\x1b" not in out, f"{wrapper} {command} under {setting}: {out!r}"


def test_the_settings_do_colour_plain_git(repo, monkeypatch):
    """Guards the matrix: if git stopped colouring under these settings the tests above would prove nothing."""
    set_git_config(monkeypatch, COLOR_SETTINGS["ui always"])
    plain = subprocess.run(["git", "-C", str(repo), "grep", "-n", "needle"], capture_output=True, text=True,
                           encoding="utf-8").stdout
    assert "\x1b" in plain


@pytest.mark.parametrize("setting", COLOR_SETTINGS)
def test_blame_porcelain_and_grep_parse_under_colour(repo, monkeypatch, setting):
    """The two calls the collector parses by position: blame --porcelain and grep -n."""
    set_git_config(monkeypatch, COLOR_SETTINGS[setting])
    origins = evidence.blame_ranges(str(repo), "HEAD", "a.py", [(1, 2)], None)
    assert origins and all(len(o[0]) == 40 and o[0].isalnum() for o in origins), origins
    hits = evidence.git(str(repo), "grep", "-n", "needle", "HEAD")
    assert hits.startswith("HEAD:a.py:2:"), hits
