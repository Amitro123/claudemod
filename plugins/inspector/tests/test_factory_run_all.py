"""Regression tests for plugins/factory/evals/run-all.sh failing open (lead 1 of docs/inspector/2026-12-10-case.md).

Broken invariant: the script's exit status says whether every requested case ran to completion. Before the fix it
dropped each `claude plugin eval` status and exited with the summary printer's own status (0), so a failed or
incomplete factory eval run looked like a pass. Inspector's sibling script was fixed in #226; this is the port.

The tests live in inspector's suite because the factory script now calls inspector's
`plugins/inspector/evals/check_eval_output.py` in place, and this suite runs in CI (inspector.yml).
A stub `claude` on PATH plays the evaluator; its behaviour per case id is set through FAKE_PLAN.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
FACTORY_RUN_ALL = REPO / "plugins" / "factory" / "evals" / "run-all.sh"
CHECKER = REPO / "plugins" / "inspector" / "evals" / "check_eval_output.py"

POSIX = pytest.mark.skipif(os.name == "nt", reason="the eval runners are bash scripts")

FAKE_CLAUDE = r'''#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
out = a[a.index("--json") + 1]
runs = int(a[a.index("--runs") + 1])
arms = ["with"] if a[a.index("--ablation") + 1] == "none" else ["with", "without"]
case = a[a.index("--case") + 1].rstrip("*")
mode = json.loads(os.environ.get("FAKE_PLAN", "{}")).get(case, "ok")
if mode == "fail":
    print("authentication failed", file=sys.stderr); sys.exit(1)
run = {"score": 1.0, "costUsd": 0.01, "graders": [{"name": "key-x", "passed": True}]}
if mode == "partial":
    arms = arms[:1]
rs = {x: [dict(run) for _ in range(runs)] for x in arms}
if mode == "error":
    rs["with"][0]["error"] = "auth"
if mode == "noscore":
    rs["with"][0]["score"] = None
agg = {"score": 1.0, "scoreWithout": 0.5, "delta": 0.5, "passRate": 1.0}
json.dump({"costUsd": 0.1, "cases": [{"name": case + "-x", "arms": rs, "aggregates": agg}]}, open(out, "w"))
'''


def _tree(tmp: Path, checker: bool = True) -> Path:
    """A copy of the real script and checker, laid out as in the repository, with two cases."""
    factory = tmp / "repo" / "plugins" / "factory"
    for cid in ("case-a", "case-b"):
        (factory / "evals" / cid).mkdir(parents=True)
        (factory / "evals" / cid / "case.yaml").write_text(f"name: {cid}\n", encoding="utf-8")
    shutil.copy(FACTORY_RUN_ALL, factory / "evals" / "run-all.sh")
    if checker:
        (tmp / "repo" / "plugins" / "inspector" / "evals").mkdir(parents=True)
        shutil.copy(CHECKER, tmp / "repo" / "plugins" / "inspector" / "evals" / "check_eval_output.py")
    return factory


def _env(tmp: Path, plan: dict, **extra: str) -> dict:
    bin_ = tmp / "bin"
    bin_.mkdir()
    c = bin_ / "claude"
    c.write_text(FAKE_CLAUDE, encoding="utf-8")
    c.chmod(c.stat().st_mode | stat.S_IEXEC)
    home = tmp / "home"          # the script prepends $HOME/.local/bin; a real claude there must not shadow the stub
    home.mkdir()
    env = {k: v for k, v in os.environ.items() if k not in ("ABLATION", "ALLOW_TOOLS", "KEEP_TEMP", "MODEL")}
    env.update({"PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}", "HOME": str(home), "RUNS": "2",
                "FAKE_PLAN": json.dumps(plan), **extra})
    return env


def _run(factory: Path, env: dict) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(factory / "evals" / "run-all.sh"), "case-a", "case-b"],
                          capture_output=True, text=True, encoding="utf-8", env=env)


# plan, extra env, expected rc, why chosen
CASES = [
    ({}, {}, 0, "a clean run is unchanged (AC 3)"),
    ({"case-b": "fail"}, {}, 1, "the reported bug: an evaluator failure (AC 1)"),
    ({"case-a": "fail", "case-b": "ok"}, {}, 1, "the flag is sticky: a later success does not hide an earlier failure (AC 4)"),
    ({"case-b": "partial"}, {}, 1, "exit 0 but an arm is missing (AC 2)"),
    ({"case-b": "error"}, {}, 1, "exit 0 but a run carries an error (AC 2)"),
    ({"case-b": "noscore"}, {}, 1, "exit 0 but a run has no score (AC 2)"),
    ({}, {"ABLATION": "none"}, 0, "another setting of the same input: the expected arms follow ABLATION (AC 6)"),
]


@POSIX
@pytest.mark.parametrize("plan,extra,rc,why", CASES, ids=[c[3] for c in CASES])
def test_factory_run_all_exit_status(tmp_path, plan, extra, rc, why):
    factory = _tree(tmp_path)
    p = _run(factory, _env(tmp_path, plan, **extra))
    assert p.returncode == rc, f"{why}\n{p.stdout}{p.stderr}"
    assert "case" in p.stdout and "WITH" in p.stdout and "W/OUT" in p.stdout and "delta" in p.stdout
    if rc:
        assert "FAILED:" in p.stderr
        if "fail" in plan.values():
            assert "exit 1" in p.stdout
        else:
            assert "INCOMPLETE" in p.stdout
    else:
        assert "FAILED" not in p.stderr and "INCOMPLETE" not in p.stdout


@POSIX
def test_factory_run_all_ignores_a_stale_result(tmp_path):
    factory = _tree(tmp_path)
    results = factory / "evals" / "results"
    results.mkdir()
    run = {"score": 1.0, "costUsd": 0.01, "graders": [{"name": "key-x", "passed": True}]}
    stale = {"costUsd": 0.1, "cases": [{"name": "case-a-x", "arms": {"with": [run] * 2, "without": [run] * 2}}]}
    (results / "out-case-a.json").write_text(json.dumps(stale), encoding="utf-8")
    p = _run(factory, _env(tmp_path, {"case-a": "fail"}))
    assert p.returncode == 1 and "no result file" in p.stdout, p.stdout + p.stderr


@POSIX
def test_factory_run_all_fails_closed_without_the_checker(tmp_path):
    factory = _tree(tmp_path, checker=False)
    p = _run(factory, _env(tmp_path, {}))
    assert p.returncode == 1, p.stdout + p.stderr
