"""Regression tests for the 2026-12-01 review of plugins/inspector, the findings in the audit skill (3, 4, 11).

The audit moved to this plugin afterwards; the inspector's findings are in plugins/inspector/tests/test_review_2026_12_01.py.
Each test reproduces a finding first: a suffix-matched email allowlist, a board line that parses but crashed a reader,
and a remote whose query string became the repository name.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parent.parent
AUDIT = PLUGIN / "skills" / "audit" / "scripts"
sys.path.insert(0, str(AUDIT))

import board as B  # noqa: E402
import context as C  # noqa: E402
import scan as S  # noqa: E402


# ------------------------------------------------------------------ 3. email allowlist boundary
@pytest.mark.parametrize("email,allow,found", [
    ("alice@evil-example.com", ("example.com",), True),       # the reported lookalike suffix
    ("alice@notexample.com", ("example.com",), True),
    ("alice@example.com", ("example.com",), False),           # exact
    ("alice@mail.example.com", ("example.com",), False),      # subdomain
    ("alice@Mail.EXAMPLE.com", ("example.com",), False),      # case
    ("alice@corp.acme.io", ("ACME.io",), False),              # case in the allowlist
    ("alice@corp.acme.io", ("@acme.io",), False),             # a user's "@domain" spelling
    ("alice@xacme.io", (".acme.io",), True),
    ("bob@intranet.latest", (), True),                        # built-in `test` must not swallow `.latest`
    ("bob@ci.test", (), False),                               # built-in reserved TLD, subdomain
    ("bob@example.org", (), False),                           # built-in, exact
])
def test_email_allowlist_needs_a_label_boundary(email, allow, found):
    out: list = []
    S.scan_text("x.py", "path", f"contact {email}", {}, S.SAFE_DOMAINS + allow, out)
    assert bool([f for f in out if f["kind"] == "email"]) is found, out


def test_reported_reproduction_now_finds_the_email():
    out: list = []
    S.scan_text("x.py", "path", "contact alice@evil-example.com", {}, ("example.com",), out)
    assert [f["detail"] for f in out] == ["domain=evil-example.com"]


# ------------------------------------------------------------------ 4. malformed board records
def _board(tmp: Path, *lines) -> Path:
    p = tmp / "board.jsonl"
    p.write_text("".join((x if isinstance(x, str) else json.dumps(x)) + "\n" for x in lines), encoding="utf-8")
    return p


FACT = {"type": "fact", "id": 1, "key": "git.default_branch", "value": "main", "by": "a", "evidence": "git x",
        "level": "read", "ts": "2026-12-01T00:00:00+00:00", "supersedes": None}
FACT2 = {**FACT, "id": 3, "key": "repo.name", "value": "widget"}


@pytest.mark.parametrize("bad", [
    {"type": "fact"},                                            # the reported reproduction
    {**FACT, "id": 2, "key": None},
    {**FACT, "id": 2, "value": 7},
    {**FACT, "id": "2"},
    {**FACT, "id": True},
    {**FACT, "id": 2, "supersedes": "1"},
    {"type": "confirm", "id": 2, "key": "k", "value": "v", "by": "a", "level": "read", "ts": "t"},   # no fact id
    {"type": "read", "by": "a"},
    {"type": "mystery", "id": 2},
])
def test_malformed_records_are_damaged_not_a_traceback(tmp_path, bad):
    p = _board(tmp_path, FACT, bad, FACT2)
    proc = subprocess.run([sys.executable, str(AUDIT / "board.py"), "--board", str(p), "keys"],
                          capture_output=True, text=True, encoding="utf-8")
    assert "Traceback" not in proc.stderr, proc.stderr
    assert proc.returncode == 3, (proc.returncode, proc.stderr)
    assert "git.default_branch = main" in proc.stdout and "repo.name = widget" in proc.stdout   # neighbours survive
    assert "1 damaged line(s) (line 2)" in proc.stderr
    for cmd in (["show"], ["get", "--by", "t"]):
        q = subprocess.run([sys.executable, str(AUDIT / "board.py"), "--board", str(p), *cmd],
                           capture_output=True, text=True, encoding="utf-8")
        assert q.returncode == 3 and "Traceback" not in q.stderr, (cmd, q.stderr)


def test_records_the_board_writes_are_all_valid(tmp_path):
    p = tmp_path / "b.jsonl"
    B.add(p, "git.default_branch", "main", "a", "git x")
    B.add(p, "git.default_branch", "main", "b", "git y")                 # a confirm
    B.add(p, "git.default_branch", "dev", "c", "git z", resolve="re-read")  # a superseding fact with a resolution
    B.get(p, "git.*", "d", max_age=60)                                   # a read with max_age
    assert B.damaged_lines(p) == []


# ------------------------------------------------------------------ 11. remote identity
@pytest.mark.parametrize("url,kind,owner,repo", [
    ("https://github.com/acme/widget.git?x=1", "github", "acme", "widget"),
    ("https://github.com/acme/widget#readme", "github", "acme", "widget"),
    ("https://user:s3cr3tpw@github.com/acme/widget.git?token=q9z8y7", "github", "acme", "widget"),
    ("ssh://git@github.com:22/acme/widget.git", "github", "acme", "widget"),
    ("git@github.com:acme/widget.git", "github", "acme", "widget"),
    ("https://evilgithub.com/acme/widget", "other", None, None),
    ("https://dev.azure.com/org/proj/_git/repo?version=GBmain", "azure-devops", "org", "repo"),
    ("https://gitlab.com/g/sub/r.git/", "gitlab", "g/sub", "r"),
])
def test_remote_identity_ignores_query_fragment_and_lookalike_hosts(url, kind, owner, repo):
    r = C.classify_remote(url)
    assert (r["kind"], r["owner"], r["repo"]) == (kind, owner, repo), r
    assert "s3cr3tpw" not in r["url"] and "q9z8y7" not in r["url"]


