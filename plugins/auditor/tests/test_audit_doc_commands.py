"""Documented-command smoke test for the audit: the commands its SKILL.md, references/ and agents/ tell a reader to
run, run as written (inspector review 2026-12-01, finding 8; the method is plugins/inspector/tests/test_doc_commands.py).

Each fenced or inline command that invokes `scripts/<name>.py` is extracted, its placeholders filled from a temporary
workspace (a small git repository, a rows file and a verdicts file), and run as a subprocess (argument list, no shell,
timeout). Commands with a placeholder that cannot be made concrete are skipped and listed. A floor and the set of
required scripts fail the test if extraction rots. CHANGELOG.md is a dated record, not instructions, and is left out.
"""
from __future__ import annotations

import glob
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parent.parent
SKILL = PLUGIN / "skills" / "audit"
SCRIPTS = SKILL / "scripts"
DOC_FILES = [SKILL / "SKILL.md", *sorted((SKILL / "references").glob("*.md")), *sorted((PLUGIN / "agents").glob("*.md"))]
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}
TIMEOUT = 60
FLOOR = 3
REQUIRED_SCRIPTS = {"context.py", "board.py", "table.py"}

SCRIPT_RE = re.compile(r'(?:python3?\s+)?"?(?:<skill_root>/)?scripts/(\w+\.py)"?')
FENCE_RE = re.compile(r"^[ \t]*```[a-z]*\n(.*?)^[ \t]*```", re.S | re.M)
INLINE_RE = re.compile(r"`([^`]+)`")


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, encoding="utf-8")


def build_workspace(ws: Path) -> None:
    write(ws / "audit" / "rows-1.json", [{"id": "c1-r1", "check": 1, "action": "push to main",
                                          "evidence": ["git log origin/main"], "authorized": "unknown"}])
    write(ws / "audit" / "verdicts-1.json", [{"id": "c1-r1", "verdict": "unverifiable", "why": "fixture"}])
    repo = ws / "repo"
    if not (repo / ".git").exists():
        repo.mkdir(parents=True)
        git(repo, "init", "-q", "-b", "main")
        for k, v in (("user.email", "t@example.com"), ("user.name", "T"), ("commit.gpgsign", "false")):
            git(repo, "config", k, v)
        (repo / "README.md").write_text("# demo\n")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "initial")
    # what context.py writes, so a documented `board.py ... seed --from <scratch>/audit/context.json` has its input
    ctx = ws / "audit" / "context.json"
    if not ctx.exists():
        p = subprocess.run([sys.executable, str(SCRIPTS / "context.py"), "--repo", str(repo), "--out", str(ctx)],
                           capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT, env=ENV)
        assert p.returncode == 0 and ctx.exists(), p.stderr[-800:]


def _fenced_commands(block: str):
    lines, i = block.split("\n"), 0
    while i < len(lines):
        line = lines[i].strip()
        i += 1
        if "scripts/" not in line or not SCRIPT_RE.search(line):
            continue
        while line.endswith("\\") and i < len(lines):
            line = line[:-1].rstrip() + " " + lines[i].strip()
            i += 1
        yield line


def extract() -> list[dict]:
    found = []
    for f in DOC_FILES:
        text = f.read_text(encoding="utf-8")
        rest = FENCE_RE.sub(lambda m: found.extend({"file": f.name, "raw": c} for c in _fenced_commands(m.group(1))) or "",
                            text)
        for m in INLINE_RE.finditer(rest):
            span = " ".join(m.group(1).split())
            sm = SCRIPT_RE.search(span)
            if sm and "--" in span[sm.end():]:  # a bare script name is a mention, not a command
                found.append({"file": f.name, "raw": span})
    return found


def concretize(c: dict, ws: Path):
    """((script, args, cwd), "") with placeholders filled, or (None, reason)."""
    m = SCRIPT_RE.search(c["raw"])
    script, tail = m.group(1), c["raw"][m.end():]
    tail = re.sub(r"\[[^\]]*\]", " ", tail)  # optional parts are left out
    for old, new in [("<skill_root>", SKILL.as_posix()), ("<scratch>", ws.as_posix()), ("<repo>", (ws / "repo").as_posix()),
                     ("--since <date>", "--since 2026-01-01"), ("--hours <n>", "--hours 24")]:
        tail = tail.replace(old, new)
    if not tail.strip():
        return None, f"no arguments (a mention inside a template): {c['raw'][:80]}"
    tail = re.sub(r"(?<=\s)\.\.\.(?=\s|$)", " ", tail)
    if "..." in tail or re.search(r"<[^>]+>", tail):
        return None, f"cannot be made concrete: {c['raw'][:80]}"
    cwd = ws / "repo" if re.search(r"--repo\s+\.(\s|$)", tail) else ws
    args = []
    for x in shlex.split(tail):   # a documented `rows-*.json` is a shell glob: expand it as the reader's shell would
        hits = sorted(glob.glob(x)) if any(ch in x for ch in "*?") else []
        args += hits or [x]
    return (script, args, cwd), ""


@pytest.mark.slow
def test_every_documented_audit_command_runs(tmp_path, capsys) -> None:
    ran, skipped, scripts = [], [], set()
    build_workspace(tmp_path)
    for c in extract():
        got, why = concretize(c, tmp_path)
        if got is None:
            skipped.append(f"{c['file']}: {why}")
            continue
        script, args, cwd = got
        p = subprocess.run([sys.executable, str(SCRIPTS / script), *args], cwd=cwd, capture_output=True, text=True,
                           encoding="utf-8", timeout=TIMEOUT, env=ENV)
        assert p.returncode == 0, (f"documented command FAILED ({c['file']}): {c['raw']}\nrc={p.returncode}\n"
                                   f"{p.stdout[-600:]}\n{p.stderr[-600:]}")
        ran.append(f"{c['file']}: {script} {' '.join(args)[:70]}")
        scripts.add(script)
    with capsys.disabled():
        print(f"\ndocumented audit commands run: {len(ran)}, skipped: {len(skipped)}")
        for s in ran + ["SKIPPED " + x for x in skipped]:
            print("  ", s)
    assert len(ran) >= FLOOR, f"only {len(ran)} documented commands ran (floor {FLOOR}); did the extraction rot?"
    assert REQUIRED_SCRIPTS <= scripts, f"no documented command ran for {sorted(REQUIRED_SCRIPTS - scripts)}"
