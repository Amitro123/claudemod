"""tools/no_session_links.py: a pull request's commits and description carry no link to a Claude session.

CLAUDE.md held this by review only ("[review] No session links"): the factory strips its own builder's lines, any
other commit was the author's to check. On 2026-12-01 a pasted patch's commit carried `Claude-Session: <link>`, and
the session's own attribution asks for that line on every commit; it was taken out by hand (retro R5).

Rows, each with its reason: the trailer and the bare link (the two forms in the wild); a mention of the rule in prose
(CLAUDE.md's own wording, a PR describing this check) that must pass; another claude.ai link; a body from the
environment; a real repository range.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import no_session_links as N  # noqa: E402

LINK = "https://claude.ai/code/session_01AbCdEf"

ROWS = [
    (f"fix: x\n\nClaude-Session: {LINK}\n", True, "the trailer, as the session's attribution writes it"),
    (f"fix: x\n\nSee {LINK} for the run.\n", True, "a bare link in the body"),
    ("fix: x\n\nclaude-session: https://example.com\n", True, "the trailer in another case, whatever it points at"),
    ("fix: x\n\nNo `Claude-Session:` line and no `claude.ai/code/session_` link here.\n", False,
     "control: the rule mentioned in prose (CLAUDE.md's own wording)"),
    ("fix: x\n\nhttps://claude.ai/code/artifacts is the gallery\n", False, "control: another claude.ai page"),
    ("fix: x\n\nCo-Authored-By: Claude <noreply@anthropic.com>\n", False, "control: the attribution that is allowed"),
]


@pytest.mark.parametrize("text,bad,why", ROWS, ids=[r[2] for r in ROWS])
def test_a_message(text, bad, why):
    assert bool(N.findings(text)) is bad, why


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True,
                          encoding="utf-8").stdout.strip()


@pytest.fixture()
def repo(tmp_path):
    r = tmp_path / "r"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    for k, v in (("user.email", "t@example.com"), ("user.name", "T"), ("commit.gpgsign", "false")):
        git(r, "config", k, v)
    (r / "a").write_text("1\n")
    git(r, "add", "-A")
    git(r, "commit", "-qm", "base")
    return r


def commit(r: Path, msg: str) -> None:
    (r / "a").write_text((r / "a").read_text() + "x\n")
    git(r, "add", "-A")
    git(r, "commit", "-qm", msg)


def run(r: Path, base: str, body: str | None = None) -> subprocess.CompletedProcess:
    env = {"PATH": __import__("os").environ["PATH"], **({"PR_BODY": body} if body is not None else {})}
    return subprocess.run([sys.executable, str(HERE / "no_session_links.py"), "--repo", str(r), "--base", base, "--head", "HEAD"],
                          capture_output=True, text=True, encoding="utf-8", env=env)


def test_a_range_with_a_session_trailer_fails_and_names_the_commit(repo):
    base = git(repo, "rev-parse", "HEAD")
    commit(repo, "clean one")
    commit(repo, f"dirty one\n\nClaude-Session: {LINK}")
    p = run(repo, base)
    assert p.returncode == 1 and "dirty one" in p.stdout and "clean one" not in p.stdout


def test_a_clean_range_passes(repo):
    base = git(repo, "rev-parse", "HEAD")
    commit(repo, "clean one\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
    assert run(repo, base).returncode == 0


def test_the_description_from_the_environment_is_checked(repo):
    base = git(repo, "rev-parse", "HEAD")
    commit(repo, "clean")
    p = run(repo, base, body=f"Summary\n\n{LINK}\n")
    assert p.returncode == 1 and "description" in p.stdout


def test_a_commit_before_the_base_is_not_this_prs(repo):
    commit(repo, f"old\n\nClaude-Session: {LINK}")
    base = git(repo, "rev-parse", "HEAD")
    commit(repo, "new and clean")
    assert run(repo, base).returncode == 0
