"""Regression tests for the 2026-12-01 review of plugins/inspector (findings 1-11).

Each test reproduces a finding first: a false-green release runner, a suffix-matched email allowlist, a board or
evidence file that parses but crashes a reader, an ungated threshold, an unexplained skip, a remote whose query
string became the repository name, and documentation that disagreed with the runner.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parent.parent
AUDIT = PLUGIN / "skills" / "audit" / "scripts"
INSPECT = PLUGIN / "skills" / "inspect" / "scripts"
EVALS = PLUGIN / "evals"
for p in (AUDIT, INSPECT, EVALS):
    sys.path.insert(0, str(p))

import board as B  # noqa: E402
import check_eval_output as CEO  # noqa: E402
import context as C  # noqa: E402
import crosscheck as X  # noqa: E402
import scan as S  # noqa: E402

POSIX = pytest.mark.skipif(os.name == "nt", reason="the eval runners are bash scripts")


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


# ------------------------------------------------------------------ 5. malformed saved evidence
REF = "a" * 40


@pytest.mark.parametrize("ev,where", [
    ({"timeline": [{}], "ref_sha": REF}, "timeline[0]"),                                   # the reported reproduction
    ({"timeline": [{"unit": "#1", "commits": [{}]}]}, "timeline[0].commits[0]"),
    ({"timeline": [{"unit": "#1", "commits": [{"sha": "zz"}]}]}, "timeline[0].commits[0]"),
    ({"timeline": [{"unit": "#1", "commits": "x"}]}, "timeline[0]"),
    ({"timeline": [{"unit": "#1", "introduced_by": [{}]}]}, "timeline[0].introduced_by[0]"),
    ({"timeline": [{"unit": "#1", "commits": [{"sha": "abcdef1", "left_behind": [{"line": "x"}]}]}]},
     "timeline[0].commits[0].left_behind[0]"),
    ({"timeline": [{"unit": "#1"}, {"unit": 2}]}, "timeline[1]"),                          # valid, then invalid
    ({"timeline": [{"unit": "#1"}], "left_behind": [{"unit": "#1", "line": "x"}]}, "left_behind[0]"),
])
def test_malformed_evidence_is_refused_with_its_place(ev, where):
    with pytest.raises(X.EvidenceShapeError) as e:
        X.crosscheck(ev, [])
    assert str(e.value).startswith(where + ":")


def test_malformed_evidence_cli_exits_2_without_traceback(tmp_path):
    ev = tmp_path / "ev.json"
    ev.write_text(json.dumps({"timeline": [{}], "ref_sha": REF}), encoding="utf-8")
    cards = tmp_path / "cards.json"
    cards.write_text("[]", encoding="utf-8")
    p = subprocess.run([sys.executable, str(INSPECT / "crosscheck.py"), "--evidence", str(ev), "--cards", str(cards)],
                       capture_output=True, text=True, encoding="utf-8")
    assert p.returncode == 2 and "Traceback" not in p.stderr and "invalid evidence (timeline[0]" in p.stderr, p.stderr


# ------------------------------------------------------------------ 1, 2. eval runners fail closed
def _result(cases, arms=("with", "without"), runs=2, drop_run=False):
    out = {"costUsd": 0.1, "cases": []}
    for name in cases:
        a = {}
        for arm in arms:
            rs = [{"score": 1.0, "costUsd": 0.01, "graders": [{"name": "key-x", "passed": True}]} for _ in range(runs)]
            a[arm] = rs[:-1] if drop_run else rs
        out["cases"].append({"name": name, "arms": a})
    return out


def test_checker_accepts_a_complete_result():
    assert CEO.problems(_result(["c1"]), prefixes=["c1"], arms=("with", "without"), runs=2) == []


@pytest.mark.parametrize("data,needle", [
    ({}, "no cases"),
    (_result(["c1"], arms=("with",)), "arm 'without' missing"),
    (_result(["c1"], drop_run=True), "1 of 2 runs"),
    (_result(["other"]), "no case ran"),
    ({"cases": [{"name": "c1", "arms": {"with": [{"score": None, "graders": []}] * 2,
                                        "without": [{"score": 1, "graders": [{"name": "g", "passed": "yes"}]}] * 2}}]},
     "no numeric score"),
    ({"cases": [{"name": "c1", "arms": {"with": [{"score": 1, "graders": [{"name": "g", "passed": True}], "error": "auth"}] * 2,
                                        "without": [{"score": 1, "graders": [{"name": "g", "passed": True}]}] * 2}}]},
     "error: auth"),
])
def test_checker_refuses_incomplete_results(data, needle):
    bad = CEO.problems(data, prefixes=["c1"], arms=("with", "without"), runs=2)
    assert any(needle in b for b in bad), bad


FAKE_CLAUDE = r'''#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
mode = os.environ.get("FAKE_MODE", "ok")
out = a[a.index("--json") + 1]
runs = int(a[a.index("--runs") + 1])
arms = ["with"] if a[a.index("--ablation") + 1] == "none" else ["with", "without"]
names = json.loads(os.environ["FAKE_CASES"])
if mode == "fail":
    print("authentication failed", file=sys.stderr); sys.exit(1)
if mode == "partial":
    names = names[:1]; arms = arms[:1]
run = {"score": 1.0, "costUsd": 0.01, "graders": [{"name": "key-x", "passed": True}]}
json.dump({"costUsd": 0.1, "cases": [{"name": n, "arms": {x: [run] * runs for x in arms}} for n in names]}, open(out, "w"))
'''


def _fake_path(tmp: Path) -> dict:
    bin_ = tmp / "bin"
    bin_.mkdir()
    c = bin_ / "claude"
    c.write_text(FAKE_CLAUDE, encoding="utf-8")
    c.chmod(c.stat().st_mode | stat.S_IEXEC)
    return {**os.environ, "PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}", "RUNS": "2"}


def _plugin_copy(tmp: Path) -> Path:
    root = tmp / "inspector"
    (root / "evals" / "case-a").mkdir(parents=True)
    (root / "evals" / "case-a" / "case.yaml").write_text("name: case-a\n", encoding="utf-8")
    (root / "evals" / "backtest-01-followups-at-50").mkdir()
    (root / "evals" / "backtest-01-followups-at-50" / "case.yaml").write_text("name: backtest-01-followups-at-50\n",
                                                                               encoding="utf-8")
    for f in ("run-all.sh", "run-with-router.sh", "check_eval_output.py"):
        shutil.copy(EVALS / f, root / "evals" / f)
    return root


@POSIX
@pytest.mark.parametrize("mode,rc", [("ok", 0), ("fail", 1), ("partial", 1)])
def test_run_all_exit_status_follows_the_evaluator(tmp_path, mode, rc):
    root = _plugin_copy(tmp_path)
    env = {**_fake_path(tmp_path), "FAKE_MODE": mode, "FAKE_CASES": json.dumps(["case-a"])}
    p = subprocess.run(["bash", str(root / "evals" / "run-all.sh"), "case-a"], capture_output=True, text=True, encoding="utf-8", env=env)
    assert p.returncode == rc, p.stdout + p.stderr
    if rc:
        assert "FAILED" in p.stderr


@POSIX
def test_run_all_ignores_a_stale_result(tmp_path):
    root = _plugin_copy(tmp_path)
    (root / "evals" / "results").mkdir()
    (root / "evals" / "results" / "out-case-a.json").write_text(json.dumps(_result(["case-a"])), encoding="utf-8")
    env = {**_fake_path(tmp_path), "FAKE_MODE": "fail", "FAKE_CASES": "[]"}
    p = subprocess.run(["bash", str(root / "evals" / "run-all.sh"), "case-a"], capture_output=True, text=True, encoding="utf-8", env=env)
    assert p.returncode == 1 and "no result file" in p.stdout, p.stdout


@POSIX
@pytest.mark.parametrize("mode,cases,rc", [("ok", ["bt-solo", "bt-both"], 0), ("fail", ["bt-solo", "bt-both"], 1),
                                           ("ok", ["bt-solo"], 1), ("partial", ["bt-solo", "bt-both"], 1)])
def test_router_comparison_fails_closed(tmp_path, mode, cases, rc):
    root = _plugin_copy(tmp_path)
    router = tmp_path / "model-router"
    router.mkdir()
    env = {**_fake_path(tmp_path), "FAKE_MODE": mode, "FAKE_CASES": json.dumps(cases)}
    p = subprocess.run(["bash", str(root / "evals" / "run-with-router.sh"), str(router)], capture_output=True,
                       text=True, encoding="utf-8", env=env)
    assert p.returncode == rc, p.stdout + p.stderr
    if rc:
        assert "nothing compared" in p.stderr and "total:" not in p.stdout


# ------------------------------------------------------------------ 6. required thresholds
GATE = EVALS / "gate"


def _gate(tmp: Path, thr: dict, *extra) -> subprocess.CompletedProcess:
    row = {"precision": 0.95, "gold": {"recall": 0.9}, "not_real": 40}
    (tmp / "row.json").write_text(json.dumps(row), encoding="utf-8")
    (tmp / "thr.json").write_text(json.dumps(thr), encoding="utf-8")
    return subprocess.run([sys.executable, str(GATE / "scorecard_gate.py"), "--row", str(tmp / "row.json"),
                           "--thresholds", str(tmp / "thr.json"), *extra], capture_output=True, text=True,
                          encoding="utf-8")


def test_a_required_null_threshold_fails_the_gate(tmp_path):
    thr = {"thresholds": {"precision_min": 0.9, "recall_min": 0.75, "not_real_max": None}, "required": ["not_real_max"]}
    p = _gate(tmp_path, thr)
    assert p.returncode == 1 and "required threshold not set" in p.stdout, p.stdout
    p = _gate(tmp_path, thr, "--allow-unset")
    assert p.returncode == 0 and "[WARN] not_real_max" in p.stdout and "All thresholds passed" not in p.stdout


def test_the_shipped_thresholds_require_a_false_positive_bound():
    thr = json.loads((GATE / "thresholds.json").read_text(encoding="utf-8"))
    assert {"precision_min", "recall_min", "not_real_max"} <= set(thr["required"])
    assert set(thr["required"]) <= set(thr["thresholds"])


# ------------------------------------------------------------------ 10. skipped invariants need a reason
def _run_folder(tmp: Path) -> tuple[Path, Path]:
    sys.path.insert(0, str(Path(__file__).parent))
    from test_gate_check import build
    run = build(tmp)
    (run / "dedupe.md").unlink()
    ov = tmp / "ov.json"
    ov.write_text(json.dumps({"artifacts": {"dedupe_log": {"required": False}}}), encoding="utf-8")
    return run, ov


def _check(run, ov, *extra):
    p = subprocess.run([sys.executable, str(GATE / "check_run.py"), str(run), "--expect", "1,2", "--override", str(ov),
                        *extra], capture_output=True, text=True, encoding="utf-8")
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip().startswith("{") else None), p.stderr


def test_release_mode_fails_unexplained_skips(tmp_path):
    run, ov = _run_folder(tmp_path)
    code, rep, _ = _check(run, ov)
    assert code == 0 and set(rep["unexplained_skips"]) == {"inputs.match_log_raw", "leads.count"}   # default unchanged
    code, rep, _ = _check(run, ov, "--release")
    assert code == 1 and not rep["ok"]
    code, rep, _ = _check(run, ov, "--release", "--skip-reason", "inputs.match_log_raw=no dedupe step in this run",
                          "--skip-reason", "leads.count=same")
    assert code == 0 and rep["ok"] and rep["unexplained_skips"] == []
    reasons = {i["id"]: i.get("skip_reason") for i in rep["invariants"] if i["status"] == "skipped"}
    assert reasons == {"inputs.match_log_raw": "no dedupe step in this run", "leads.count": "same"}


@pytest.mark.parametrize("arg", ["leads.count", "leads.count=", "nope=why"])
def test_bad_skip_reason_is_invalid_input(tmp_path, arg):
    run, ov = _run_folder(tmp_path)
    assert _check(run, ov, "--skip-reason", arg)[0] == 2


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


# ------------------------------------------------------------------ 7. documented case inventory
def test_readme_case_inventory_matches_the_runner():
    discovered = sorted(p.parent.name for p in EVALS.glob("*/case.yaml"))
    text = (EVALS / "README.md").read_text(encoding="utf-8")
    listed = sorted(n for n in discovered if f"| `{n}` |" in text)
    assert listed == discovered, f"README table lists {listed}, run-all.sh discovers {discovered}"
    assert f"## 2. Paid: what the skill does with the evidence ({len(discovered)} cases)" in text
    assert f"{len(discovered)} cases × 2 arms × 2 runs" in text
