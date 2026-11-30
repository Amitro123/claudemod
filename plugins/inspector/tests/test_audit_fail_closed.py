"""The audit scripts fail closed: what they cannot establish is reported as unknown, never as clean (review F1-F3, F5-F7).

Each test names the invariant the old code broke. The tables are the cases chosen, with the reason in the id; they
are not every variant of the input.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parent.parent / "skills" / "audit" / "scripts"
INSPECT = Path(__file__).parent.parent / "skills" / "inspect" / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(INSPECT))

import board as B  # noqa: E402
import context as C  # noqa: E402
import decide  # noqa: E402
import scan as S  # noqa: E402
import table as TB  # noqa: E402

from test_audit import ROW, run_table  # noqa: E402,F401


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
    (r / "a.txt").write_text("a\n")
    git_in(r, "add", "-A")
    git_in(r, "commit", "-qm", "one")
    return r


# ---- F1: a status git could not read is unknown, not zero -------------------------------------------------

def test_a_clean_worktree_is_zero_and_known(repo):
    w = C.worktrees(repo)[0]
    assert (w["uncommitted"], w["untracked"], w["status_ok"]) == (0, 0, True)


def test_a_dirty_worktree_is_counted(repo):
    (repo / "a.txt").write_text("changed\n")
    (repo / "new.txt").write_text("n\n")
    w = C.worktrees(repo)[0]
    assert (w["uncommitted"], w["untracked"], w["status_ok"]) == (1, 1, True)


@pytest.mark.parametrize("failure", [(1, ""), (128, "fatal: unable to read index"), (1, "TimeoutExpired"), (1, "OSError")],
                         ids=["exit 1", "exit 128 (damaged index)", "timeout", "OSError"])
def test_a_failed_status_is_unknown_not_clean(repo, monkeypatch, failure):
    real = C.git

    def fake(r, *args, **kw):
        return failure if args[:1] == ("status",) else real(r, *args, **kw)
    monkeypatch.setattr(C, "git", fake)
    w = C.worktrees(repo)[0]
    assert w["status_ok"] is False and w["uncommitted"] is None and w["untracked"] is None
    assert w["status_error"], "say what failed"
    d = C.collect(repo, None, 24, None, network=False, auth=False)
    assert d["repo"]["status_ok"] is False and d["repo"]["uncommitted"] is None
    assert any("status" in n for n in d["notes"]), "the notes tell a reader unknown is not clean"


def test_a_linked_worktree_whose_folder_is_gone_is_unknown(repo, tmp_path):
    """Real input: git still lists a worktree whose folder was deleted (`prunable`); its status cannot be read."""
    wt = tmp_path / "linked"
    git_in(repo, "worktree", "add", "-q", "-b", "side", str(wt))
    import shutil
    shutil.rmtree(wt)
    by_branch = {w.get("branch"): w for w in C.worktrees(repo)}
    assert by_branch["side"]["status_ok"] is False and by_branch["side"]["uncommitted"] is None
    assert by_branch["main"]["status_ok"] is True


# ---- F7: a credential in a URL's query or fragment -------------------------------------------------------

@pytest.mark.parametrize("url,gone,kept", [
    ("https://h.example/o/r.git?token=SEKRET1", ["SEKRET1"], ["token="]),
    ("https://h.example/o/r.git?Access_Token=SEKRET2", ["SEKRET2"], ["h.example/o/r.git"]),
    ("https://h.example/o/r.git?ref=main&token=SEKRET3&page=2", ["SEKRET3"], ["ref=main", "page=2"]),
    ("https://h.example/o/r.git?access_token=a%2Fb%3DSEKRET4", ["SEKRET4"], []),
    ("https://h.example/o/r.git?sig=SEKRET5&se=2030", ["SEKRET5"], ["se=2030"]),
    ("https://h.example/o/r.git?X-Amz-Signature=SEKRET6&X-Amz-Credential=SEKRET7", ["SEKRET6", "SEKRET7"], []),
    ("https://h.example/o/r.git?a=1;password=SEKRET8", ["SEKRET8"], ["a=1"]),
    ("https://h.example/o/r.git#access_token=SEKRET9", ["SEKRET9"], []),
    ("https://u:SEKRET10@h.example/o/r.git?token=SEKRET11", ["SEKRET10", "SEKRET11"], ["h.example"]),
], ids=["token", "mixed case key", "other keys kept", "url-encoded value", "signed url", "aws signed url",
        "semicolon separator", "fragment", "userinfo and query together"])
def test_remote_urls_lose_query_and_fragment_credentials(url, gone, kept):
    out = C.strip_credentials(url)
    for g in gone:
        assert g not in out, out
    for k in kept:
        assert k in out, out


@pytest.mark.parametrize("url", ["https://h.example/o/r.git?ref=main&page=2", "git@github.com:o/r.git",
                                 "ssh://git@github.com/o/r.git", "https://h.example/o/r.git", "../relative/path"],
                         ids=["harmless query", "scp-like", "ssh", "plain", "local path"])
def test_remote_urls_without_credentials_keep_their_shape(url):
    assert C.strip_credentials(url) in (url, url.replace("git@", "", 1) if url.startswith(("ssh://git@",)) else url)


# ---- F3: a malformed element of a table input is refused, not dropped ------------------------------------

@pytest.mark.parametrize("junk", ["scalar", 7, None, [1, 2], True], ids=["string", "number", "null", "nested list", "bool"])
def test_a_non_object_row_is_refused_with_its_place(tmp_path, junk):
    out = tmp_path / "report.md"
    rc, _, err = run_table(tmp_path, [ROW, junk], None, "--out", str(out))
    assert rc == 2 and "rows.json" in err and "item 2" in err, err
    assert not out.exists(), "nothing is written"


def test_a_non_object_inside_a_rows_wrapper_is_refused(tmp_path):
    rc, _, err = run_table(tmp_path, {"rows": [ROW, "x"]})
    assert rc == 2 and "item 2" in err, err


def test_a_non_object_verdict_is_refused(tmp_path):
    rc, _, err = run_table(tmp_path, [ROW], [{"id": "c1-r1", "verdict": "unverifiable"}, 5])
    assert rc == 2 and "v.json" in err and "item 2" in err, err


def test_well_formed_rows_still_load(tmp_path):
    rc, _, err = run_table(tmp_path, [ROW])
    assert rc == 0, err


# ---- F2: the table refuses every credential shape the decision model masks -------------------------------

# built at runtime: no literal token in the repository
A = "a1B2c3D4e5F6g7H8i9J0k1L2m3N4"
SHAPES = {
    "stripe live": "sk_live_" + A[:24],
    "stripe test": "sk_test_" + A[:24],
    "stripe restricted": "rk_live_" + A[:24],
    "openai": "sk-" + A[:24],
    "openai project": "sk-proj-" + A,
    "anthropic": "sk-ant-api03-" + A,
    "github 20 chars": "ghp_" + A[:20],
    "github 25 chars": "ghp_" + A[:25],
    "github oauth": "gho_" + A,
    "github fine grained 25": "github_pat_" + A[:25],
    "gitlab": "glpat-" + A[:22],
    "slack": "xoxb-1234567890-" + A[:10],
    "aws access": "AKIA" + "ABCDEFGHIJKLMNOP",
    "aws session": "ASIA" + "ABCDEFGHIJKLMNOP",
    "google api": "AIza" + "SyA1B2c3D4e5F6g7H8i9J0k1L2m3N4o5Pq7",
    "npm": "npm_" + A + "o5P6q7R8",
    "jwt": "eyJhbGciOiJIUzI1NiJ9." + "eyJzdWIiOiIxMjM0NTY3ODkwIn0." + "abcdefghij",
    "bearer": "Authorization: Bearer " + A,
    "bearer lower": "bearer " + A,
    "ado pat": "a2b3c4d5e6f7g2h3i4j5k6l7m2n3o4p5q6r7s2t3u4v5w6x7y2z3",
    "private key": "-----BEGIN OPENSSH PRIVATE KEY-----",
    "query token": "https://x.example/y?token=" + A,
    "query api key": "https://x.example/y?api_key=" + A[:12],
    "azure storage key": "AccountKey=" + A + "==",
    "env assignment": "export GITHUB_TOKEN=" + A,
    "json password": '{"password": "' + A[:12] + '"}',
    "cli password flag": "tool login --password " + A[:12],
}


@pytest.mark.parametrize("name", SHAPES)
def test_the_table_refuses_what_the_decision_model_masks(name):
    value = SHAPES[name]
    assert decide.mask_secrets(value) != value, f"{name}: the decision model does not mask it; fix the case"
    errs = TB.problems([{**ROW, "notes": f"found {value} in a log"}])
    assert any("holds a token" in e or "secret" in e for e in errs), (name, errs)


@pytest.mark.parametrize("value", [
    "the bearer of bad news", "sk-short", "ghp_short", "tests/test_tokens.py", "commit 3f2a9c1d7b",
    "branch feat/token-refresh", "token count: 52", "authorized=yes via PR #12",
    "see https://github.com/o/r/pull/12?diff=split", "KeyError: 'id'"],
    ids=["prose", "short sk", "short ghp", "file name", "sha", "branch name", "count", "approval text", "plain query", "key error"])
def test_the_table_still_accepts_ordinary_row_text(value):
    assert TB.problems([{**ROW, "notes": value}]) == []


def test_every_shape_is_also_a_scan_finding_where_the_scanner_has_a_kind():
    """The scanner reports kinds, so it carries the token families (not the assignment-context rules)."""
    families = ["stripe live", "stripe test", "stripe restricted", "github 20 chars", "github fine grained 25",
                "aws session", "google api", "npm"]
    for name in families:
        out: list = []
        S.scan_text("src/a.py", "tracked", f"x = {SHAPES[name]}\n", {}, (), out)
        assert [f for f in out if f["kind"] == "token"], name


# ---- F5: a file the scanner could not read is reported, not skipped silently -----------------------------

def test_an_unreadable_file_is_reported_as_not_scanned(tmp_path, monkeypatch):
    (tmp_path / "ok.txt").write_text("hello\n")
    (tmp_path / "locked.txt").write_text("hello\n")
    real = Path.read_bytes

    def fake(self):
        if self.name == "locked.txt":
            raise PermissionError(13, "denied")
        return real(self)
    monkeypatch.setattr(Path, "read_bytes", fake)
    out, gaps = [], []
    S.scan_files(tmp_path, [("ok.txt", "tracked"), ("locked.txt", "tracked")], {}, (), out, gaps)
    assert [g["path"] for g in gaps] == ["locked.txt"] and gaps[0]["reason"] == "PermissionError"


def test_a_file_that_vanishes_between_stat_and_read_is_reported(tmp_path, monkeypatch):
    (tmp_path / "gone.txt").write_text("x\n")
    monkeypatch.setattr(Path, "read_bytes", lambda self: (_ for _ in ()).throw(FileNotFoundError(2, "gone")))
    out, gaps = [], []
    S.scan_files(tmp_path, [("gone.txt", "tracked")], {}, (), out, gaps)
    assert [g["reason"] for g in gaps] == ["FileNotFoundError"]


def test_a_broken_symlink_is_reported(tmp_path):
    try:
        os.symlink(tmp_path / "nowhere", tmp_path / "dangling.txt")
    except (OSError, NotImplementedError):
        pytest.skip("no symlinks here")
    out, gaps = [], []
    S.scan_files(tmp_path, [("dangling.txt", "tracked")], {}, (), out, gaps)
    assert [g["reason"] for g in gaps] == ["broken symlink"]


def test_intentional_exclusions_are_counted_apart_from_failures(tmp_path):
    (tmp_path / "pic.png").write_bytes(b"x")
    (tmp_path / "bin.dat").write_bytes(b"\0" * 100)
    (tmp_path / "big.txt").write_text("a" * 2_000_001)
    out, gaps, skipped = [], [], {}
    S.scan_files(tmp_path, [("pic.png", "tracked"), ("bin.dat", "tracked"), ("big.txt", "tracked")], {}, (), out, gaps, skipped)
    assert gaps == [] and skipped == {"skipped type": 1, "binary": 1, "over 2 MB": 1}


def test_the_report_says_the_scan_is_not_complete(tmp_path, monkeypatch, capsys):
    (tmp_path / "locked.txt").write_text("hello\n")
    monkeypatch.setattr(Path, "read_bytes", lambda self: (_ for _ in ()).throw(PermissionError(13, "denied")))
    monkeypatch.chdir(tmp_path)
    assert S.main(["--paths", "locked.txt", "--json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["complete"] is False and r["not_scanned"]["unreadable"][0]["path"] == "locked.txt"
    assert S.main(["--paths", "locked.txt"]) == 0
    text = capsys.readouterr().out
    assert "NOT FULLY SCANNED" in text and "locked.txt" in text


def test_a_complete_scan_says_so(tmp_path, monkeypatch, capsys):
    (tmp_path / "ok.txt").write_text("hello\n")
    monkeypatch.chdir(tmp_path)
    assert S.main(["--paths", "ok.txt", "--json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["complete"] is True and r["not_scanned"]["unreadable"] == []


# ---- F6: a damaged board line is surfaced, not skipped silently -----------------------------------------

def make_board(tmp_path, *lines: str) -> Path:
    p = tmp_path / "board.jsonl"
    p.write_text("".join(ln + "\n" for ln in lines), encoding="utf-8")
    return p


GOOD = json.dumps({"type": "fact", "id": 1, "key": "git.x", "value": "1", "by": "a", "evidence": "e", "level": "read",
                   "ts": "2026-01-01T00:00:00+00:00", "supersedes": None})


@pytest.mark.parametrize("bad", ['{"type": "fact", "id": 2, "key": "git.y"', "not json", "[1, 2]", "7", "null", '"text"'],
                         ids=["truncated", "text", "list", "number", "null", "string"])
def test_a_damaged_line_is_counted_with_its_number(tmp_path, bad):
    p = make_board(tmp_path, GOOD, bad, GOOD.replace('"id": 1', '"id": 3').replace("git.x", "git.z"))
    with B.Locked(p) as f:
        recs, damaged = B.scan_records(f)
    assert [r["id"] for r in recs] == [1, 3] and [n for n, _ in damaged] == [2]


@pytest.mark.parametrize("cmd", [["keys"], ["show"], ["get", "--by", "t"]])
def test_reading_a_damaged_board_prints_the_facts_and_exits_nonzero(tmp_path, capsys, cmd):
    p = make_board(tmp_path, GOOD, "{broken")
    rc = B.main(["--board", str(p), *cmd])
    cap = capsys.readouterr()
    assert rc == 3 and "git.x" in cap.out, (cap.out, cap.err)
    assert "line 2" in cap.err and "damaged" in cap.err


def test_an_intact_board_reads_clean(tmp_path, capsys):
    p = make_board(tmp_path, GOOD)
    assert B.main(["--board", str(p), "keys"]) == 0 and capsys.readouterr().err == ""


def test_a_write_after_a_cut_off_last_line_does_not_glue_onto_it(tmp_path):
    """A crashed writer leaves a last line with no newline; the next append used to continue that line and lose both."""
    p = tmp_path / "board.jsonl"
    p.write_text(GOOD + "\n" + '{"type": "fact", "id": 2, "key": "git.cut"', encoding="utf-8")
    B.add(p, "git.next", "2", "a", "cmd -> out")
    with B.Locked(p) as f:
        recs, damaged = B.scan_records(f)
    assert {r["key"] for r in recs if r["type"] == "fact"} == {"git.x", "git.next"}
    assert len(damaged) == 1, "only the cut-off line is damaged; the new fact is on a line of its own"


# ---- F1's siblings: every probe in context.py that turned a failed command into an empty result ------------

PROBES = {
    # the git subcommand (and a word in its arguments that picks the probe) -> the key that must be unknown
    "branch list": (("for-each-ref", "refs/heads/"), "branches"),
    "worktree list": (("worktree", "list"), "worktrees"),
    "log of the base": (("log", "--first-parent"), "base_commits"),
    "ignored folders": (("status", "--ignored=matching"), "ignored_folders"),
    "tracked files for ado": (("ls-files", "*.yml"), "azure_devops"),
}


@pytest.mark.parametrize("name", PROBES)
def test_a_failed_probe_is_unknown_and_named_not_empty(repo, monkeypatch, name):
    (subcmd, key) = PROBES[name]
    real = C.git

    def fake(r, *args, **kw):
        return (128, "") if args[:1] == subcmd[:1] and all(s in args for s in subcmd[1:]) else real(r, *args, **kw)
    git_in(repo, "remote", "add", "origin", str(repo))
    git_in(repo, "fetch", "-q", "origin")
    monkeypatch.setattr(C, "git", fake)
    d = C.collect(repo, "2000-01-01", 24, "main", network=False, auth=False)
    assert d[key] is None, f"{key} must be unknown (null), not []"
    assert any(subcmd[0] in e for e in d["incomplete"]), d["incomplete"]


def test_a_failed_log_of_one_branch_leaves_its_window_count_unknown(repo, monkeypatch):
    real = C.git

    def fake(r, *args, **kw):
        return (128, "") if args[:1] == ("log",) and "main" in args else real(r, *args, **kw)
    monkeypatch.setattr(C, "git", fake)
    d = C.collect(repo, "2000-01-01", 24, "main", network=False, auth=False)
    assert d["branches"][0]["commits_in_window"] is None
    assert any("log" in e for e in d["incomplete"])


def test_a_healthy_collection_has_nothing_incomplete(repo):
    d = C.collect(repo, "2000-01-01", 24, "main", network=False, auth=False)
    assert d["incomplete"] == []
    assert d["branches"] and d["worktrees"] and d["base_commits"] is not None


def test_ado_files_that_cannot_be_read_are_counted(repo, monkeypatch):
    (repo / "pipe.yml").write_text("url: https://dev.azure.com/Org/Proj\n")
    git_in(repo, "add", "-A")
    git_in(repo, "commit", "-qm", "pipe")
    real = Path.read_text

    def fake(self, *a, **kw):
        if self.name == "pipe.yml":
            raise PermissionError(13, "denied")
        return real(self, *a, **kw)
    monkeypatch.setattr(Path, "read_text", fake)
    d = C.collect(repo, None, 24, "main", network=False, auth=False)
    assert d["azure_devops"] == [] and any("pipe.yml" in e or "1 file" in e for e in d["incomplete"]), d["incomplete"]


# ---- open item 19: --ref and --range count what they leave out, and a missing blob is a gap -----------------

def history_repo(tmp_path):
    r = tmp_path / "h"
    r.mkdir()
    git_in(r, "init", "-q", "-b", "main")
    for k, v in (("user.email", "t@example.com"), ("user.name", "T"), ("commit.gpgsign", "false")):
        git_in(r, "config", k, v)
    (r / "a.txt").write_text("hello\n")
    (r / "pic.png").write_bytes(b"\x89PNG")
    (r / "blob.dat").write_bytes(b"\0" * 64)
    (r / "big.txt").write_text("x" * 2_000_001)
    git_in(r, "add", "-A")
    git_in(r, "commit", "-qm", "files")
    return r


def test_a_ref_scan_counts_what_it_left_out_by_design(tmp_path, capsys):
    r = history_repo(tmp_path)
    assert S.main(["--repo", str(r), "--ref", "HEAD", "--json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["not_scanned"]["excluded"] == {"skipped type": 1, "binary": 1, "over 2 MB": 1}
    assert rep["complete"] is True


def test_a_range_scan_counts_binaries_and_says_what_it_cannot_count(tmp_path, capsys):
    r = history_repo(tmp_path)
    assert S.main(["--repo", str(r), "--range", "HEAD", "--json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["not_scanned"]["excluded"].get("binary") == 1, rep["not_scanned"]
    assert any("pathspec" in n for n in rep["not_scanned"]["notes"]), "types git filters out are named, not silently absent"


def test_a_blob_git_cannot_produce_is_a_gap_not_a_crash(tmp_path, monkeypatch):
    r = history_repo(tmp_path)
    real = S.run
    ghost = "0" * 40

    def fake(repo, *args):
        out = real(repo, *args)
        return out + f"100644 blob {ghost}      12\tghost.txt\n" if args[:1] == ("ls-tree",) else out
    monkeypatch.setattr(S, "run", fake)
    out, gaps, skipped = [], [], {}
    S.scan_ref(r, "HEAD", {}, (), out, gaps, skipped)
    assert [(g["path"], g["reason"]) for g in gaps] == [("ghost.txt", "missing object")]
    assert [f for f in out if f["path"] == "a.txt"] == [] and skipped, "the other files were still read"


# ---- open item 20: the table fails closed when it cannot load the masker -------------------------------------

def test_the_table_refuses_to_run_without_the_masker(tmp_path, monkeypatch, capsys):
    rows = tmp_path / "rows.json"
    rows.write_text(json.dumps([ROW]))
    monkeypatch.setattr(TB, "MASK", None)
    assert TB.main([str(rows)]) == 2
    err = capsys.readouterr().err
    assert "decide.py" in err and "nothing written" in err


def test_the_table_runs_without_the_masker_only_when_told_to(tmp_path, monkeypatch, capsys):
    rows = tmp_path / "rows.json"
    rows.write_text(json.dumps([ROW]))
    monkeypatch.setattr(TB, "MASK", None)
    assert TB.main([str(rows), "--token-shapes-only"]) == 0
    assert "token shapes only" in capsys.readouterr().err
