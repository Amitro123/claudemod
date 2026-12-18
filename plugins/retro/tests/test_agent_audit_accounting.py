"""Issue #290: three accounting bugs `/retro:agent-audit --latest` showed on a full `/inspector:inspect` run (10
background sub-agents, audited while 2 verifiers were still working).

The broken invariant: the audit judges and shows what each agent did, at the end of its run. It blamed a verifier
that was still running for a file it wrote a minute later (execution owner), credited each queue reader with every
card its brief listed though each wrote 3 of 12, and showed a per-case budget (25) where the agent's total (75) was
meant, so a reader within budget read as over it.

Meta files from real Claude Code runs (2026-12-18): a finished sub-agent's `.meta.json` holds `"finished": true`; a
running one's has no `finished` key at all, and its Agent call answered `status: async_launched`.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "skills" / "distill" / "scripts"))
sys.path.insert(0, str(ROOT / "skills" / "agent-audit" / "scripts"))
import agents as A  # noqa: E402
import transcript as T  # noqa: E402
from test_retro import Writer  # noqa: E402


def run(tmp: Path, prompt: str, status: str | None, meta: dict | None, work, plugin: bool = False) -> T.AgentRun:
    """One sub-agent: `work(writer)` adds its calls; `meta` is its `.meta.json` (None: no file)."""
    main = Writer()
    main.user("Investigate.")
    if not plugin:
        tur = {"agentId": "vvv", "agentType": "inspector:verifier"}
        if status:
            tur["status"] = status
        main.call("m1", "Agent", {"description": "Verifier 1", "subagent_type": "inspector:verifier", "prompt": prompt},
                  "Async agent launched successfully.\nagentId: vvv" if status == "async_launched" else "agentId: vvv\ndone",
                  tur=tur)
    path = tmp / "proj" / "sess.jsonl"
    main.save(path)
    sub = path.with_suffix("") / "subagents"
    w = Writer()
    if plugin:
        w.user(prompt, side=True, aid="vvv")
    work(w)
    w.save(sub / "agent-vvv.jsonl")
    if meta is not None:
        (sub / "agent-vvv.meta.json").write_text(json.dumps({"agentType": "inspector:verifier", **meta}))
    return T.load(path).agents[0]


def table_row(row: dict) -> list[str]:
    text = A.render([row], [], None, [], {"by_skill": [], "by_model": []})
    line = next(ln for ln in text.splitlines() if ln.startswith("| ") and row["agent"][:12] in ln)
    return [c.strip() for c in line.strip("|").split(" | ")]


# ---- 1. a running agent is not judged on what it hasn't written yet ------------------------------------------------
# Rows, each with its reason: the reported case (background, no `finished` in its meta); a background agent that
# did finish (its missing file is its own); a synchronous one that completed (control); a meta that says it did
# not finish (an agent that stopped is still blamed); one a plugin started, running (no Agent call, no status).

@pytest.mark.parametrize("status,meta,plugin,running,why", [
    ("async_launched", {}, False, True, "reported: the verifiers, audited while still working"),
    ("async_launched", {"finished": True}, False, False, "a background agent that finished: its missing file is its own"),
    ("completed", {"finished": True}, False, False, "control: a synchronous agent that completed"),
    ("completed", {"finished": False}, False, False, "a meta that says it stopped unfinished: still an execution problem"),
    (None, {}, True, True, "started by a plugin, still running: no Agent call, no status"),
])
def test_a_running_agent_is_not_blamed_for_a_missing_deliverable(tmp_path, status, meta, plugin, running, why):
    out = tmp_path / "out" / "verdicts-1.json"
    prompt = f"Asks:\n1. Check each claim.\nBudget: 10 tool calls.\nDeliverables: write {out}"
    a = run(tmp_path, prompt, status, meta, lambda w: w.call("v1", "Bash", {"command": "git log -1"}, "abc", side=True, aid="vvv"),
            plugin=plugin)
    row = A.audit_run(a, tmp_path, {})
    blamed = [c for c in row["causes"]["execution"] + row["causes"]["brief"] if "deliverable missing" in c]
    if running:
        assert blamed == [], (why, row["causes"])
        assert any("still running" in f for f in row["flags"]), (why, row["flags"])
        assert "not yet" in table_row(row)[5], why
    else:
        assert blamed, (why, row["causes"])
        assert "MISSING" in table_row(row)[5], why
    assert row["running"] is running, why


# ---- 2. a shared queue: the Deliverables cell shows the agent's own writes ------------------------------------------
# Rows: the reported reader (brief lists 3 cards, it wrote 1, another reader wrote 1, one is not written); one that
# wrote all it was given (control); no transcript, so who wrote a file is unknown and only `exists` is shown. Then the
# shell forms the 2026-12-18 run's agents really used (no Write tool): a heredoc to the card (the readers); a script
# that joins a folder and the file name (sweeper 3); and a `cat` that only reads another reader's card, which stays
# `by another`.

def reader(tmp: Path, wrote: list[int], others: list[int], transcript: bool = True, shell: str = "") -> T.AgentRun:
    cards = [tmp / "cards" / f"{i}.json" for i in (1, 2, 3)]
    cards[0].parent.mkdir(parents=True, exist_ok=True)
    for i in wrote + others:
        cards[i - 1].write_text("{}")
    prompt = "Asks:\n1. Claim a case and write its card.\nBudget: 30 tool calls.\nDeliverables: " + ", ".join(map(str, cards))

    def work(w):
        if not transcript:
            return
        w.call("r0", "Bash", {"command": "git log -1"}, "abc", side=True, aid="vvv")
        for i in wrote:
            cmd = shell.format(path=cards[i - 1], folder=cards[i - 1].parent, name=cards[i - 1].name)
            if shell:
                w.call(f"r{i}", "Bash", {"command": cmd}, "", side=True, aid="vvv")
            else:
                w.call(f"r{i}", "Write", {"file_path": str(cards[i - 1]), "content": "{}"}, "ok", side=True, aid="vvv")
        for i in others:
            w.call(f"q{i}", "Bash", {"command": f"cat {cards[i - 1]}"}, "{}", side=True, aid="vvv")
    a = run(tmp, prompt, "completed", {"finished": True}, work)
    if not transcript:
        a.calls = []
    return a


@pytest.mark.parametrize("wrote,others,transcript,shell,want,why", [
    ([1], [2], True, "", ["1.json yes", "2.json by another", "3.json MISSING", "1 of 3 written by it"],
     "reported: a reader credited with every card of the shared queue"),
    ([1, 2, 3], [], True, "", ["1.json yes", "2.json yes", "3.json yes", "3 of 3 written by it"], "control: it wrote them all"),
    ([], [1, 2], False, "", ["1.json yes", "2.json yes", "3.json MISSING"], "no transcript: who wrote it is unknown"),
    ([1], [2], True, "cat > {path} <<'EOF'\n{{}}\nEOF", ["1.json yes", "2.json by another", "1 of 3 written by it"],
     "a heredoc to the card (the readers' form)"),
    ([1], [2], True, "python3 - <<'E'\nimport json\nD='{folder}'\njson.dump({{}}, open(D + '/{name}', 'w'))\nE",
     ["1.json yes", "2.json by another"], "a script joining a folder and the name (sweeper 3's form)"),
])
def test_the_deliverables_cell_shows_what_the_agent_wrote(tmp_path, wrote, others, transcript, shell, want, why):
    row = A.audit_run(reader(tmp_path, wrote, others, transcript, shell), tmp_path, {})
    cell = table_row(row)[5]
    for w in want:
        assert w in cell, (why, cell)
    if not transcript:
        assert "written by it" not in cell and "by another" not in cell, (why, cell)


# ---- 3. the Calls (budget) cell shows the agent's total budget -----------------------------------------------------
# Rows: the reported per-case budget with 3 cases claimed (75 in all, not 25); a per-case budget whose cases can't
# be counted (no total: the unit is shown); a total budget (control); a budget in turns (control).

def worker(tmp: Path, prompt: str, claims: int, other: int) -> T.AgentRun:
    def work(w):
        for i in range(claims):
            w.call(f"c{i}", "Bash", {"command": f"python3 /x/plan.py --run /r --claim {i + 1} --reader 1"},
                   f"claimed case {i + 1} (#{i + 50}): cards/{i + 1}.json holds its stub", side=True, aid="vvv")
        for i in range(other):
            w.call(f"o{i}", "Read", {"file_path": f"/src/f{i}.py"}, "x", side=True, aid="vvv")
    return run(tmp, prompt, "completed", {"finished": True}, work)


@pytest.mark.parametrize("prompt,claims,other,want,why", [
    ("At most 25 tool calls per case.", 3, 33, "36 (75: 25 per case)", "reported: 3 cases at 25 per case"),
    ("At most 25 tool calls per case.", 0, 10, "10 (25 per case)", "cases not countable: no total, the unit is named"),
    ("Budget: 25 tool calls.", 0, 10, "10 (25)", "control: a total budget"),
    ("Budget: 5 turns.", 0, 10, "10 (5 turns)", "control: a budget in turns"),
])
def test_the_calls_cell_shows_the_total_budget(tmp_path, prompt, claims, other, want, why):
    row = A.audit_run(worker(tmp_path, prompt, claims, other), tmp_path, {})
    assert table_row(row)[3] == want, why
