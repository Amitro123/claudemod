"""Regression tests for the 2026-12-01 review of plugins/inspector (findings 1, 2, 5, 6, 7, 10).

Each test reproduces a finding first: a false-green release runner, an evidence file that parses but crashed the
cross-check, an ungated threshold, an unexplained skip, and documentation that disagreed with the runner. Findings 3, 4
and 11 were in the audit skill, which moved to the auditor plugin: plugins/auditor/tests/test_audit_review_2026_12_01.py.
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
INSPECT = PLUGIN / "skills" / "inspect" / "scripts"
EVALS = PLUGIN / "evals"
for p in (INSPECT, EVALS):
    sys.path.insert(0, str(p))

import check_eval_output as CEO  # noqa: E402
import crosscheck as X  # noqa: E402

POSIX = pytest.mark.skipif(os.name == "nt", reason="the eval runners are bash scripts")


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


# ------------------------------------------------------------------ 7. documented case inventory
def test_readme_case_inventory_matches_the_runner():
    discovered = sorted(p.parent.name for p in EVALS.glob("*/case.yaml"))
    text = (EVALS / "README.md").read_text(encoding="utf-8")
    listed = sorted(n for n in discovered if f"| `{n}` |" in text)
    assert listed == discovered, f"README table lists {listed}, run-all.sh discovers {discovered}"
    assert f"## 2. Paid: what the skill does with the evidence ({len(discovered)} cases)" in text
    assert f"{len(discovered)} cases × 2 arms × 2 runs" in text
