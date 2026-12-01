"""Parsed git output must not depend on the caller's colour settings (inspector review finding F4), for the audit's
two git wrappers. The settings and why each was chosen: plugins/inspector/tests/test_git_color_matrix.py."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "audit" / "scripts"))

import context  # noqa: E402
import scan  # noqa: E402

COLOR_SETTINGS = {
    "ui always": [("color.ui", "always")],
    "diff always only": [("color.diff", "always")],
    "grep always only": [("color.grep", "always")],
    "branch always only": [("color.branch", "always")],
    "ui and grep always": [("color.ui", "always"), ("color.grep", "always")],
}


def set_git_config(monkeypatch, pairs):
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


WRAPPERS = {
    "scan.run": lambda r, *a: scan.run(r, *a),
    "context.git": lambda r, *a: context.git(r, *a)[1],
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
    out = WRAPPERS[wrapper](repo, *COMMANDS[command])
    assert out.strip(), "the command printed nothing: the test would pass for the wrong reason"
    assert "\x1b" not in out, f"{wrapper} {command} under {setting}: {out!r}"


def test_the_settings_do_colour_plain_git(repo, monkeypatch):
    """Guards the matrix: if git stopped colouring under these settings the tests above would prove nothing."""
    set_git_config(monkeypatch, COLOR_SETTINGS["ui always"])
    plain = subprocess.run(["git", "-C", str(repo), "grep", "-n", "needle"], capture_output=True, text=True,
                           encoding="utf-8").stdout
    assert "\x1b" in plain
