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

def reader(tmp: Path, wrote: list[int], others: list[int], transcript: bool = True, shell: str = "",
           read: str = "cat {path}") -> T.AgentRun:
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
            cmd = read.format(path=cards[i - 1], folder=cards[i - 1].parent, name=cards[i - 1].name)
            w.call(f"q{i}", "Bash", {"command": cmd}, "{}", side=True, aid="vvv")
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
    ("Budget: 5 turns per case.", 0, 10, "10 (5 turns per case)", "a per-case budget in turns keeps its unit (review F5)"),
])
def test_the_calls_cell_shows_the_total_budget(tmp_path, prompt, claims, other, want, why):
    row = A.audit_run(worker(tmp_path, prompt, claims, other), tmp_path, {})
    assert table_row(row)[3] == want, why


# ---- 4. a shared queue's cards belong to the reader plan.py gave them ---------------------------------------------
# The review of #293 found that guessing from shell commands who wrote a card has a long tail: a reader reads its
# siblings' cards too (`jq . cards/2.json > /tmp/x`, `cp cards/2.json /tmp/`), and each form read as a write. plan.py
# names each card in the answer to its claim, in the reader's own transcript, so a queue card's owner is read from
# there. Rows: the reported reader (claimed 1, another reader holds 2, 3 not written); reads of a sibling's card with a
# write sign, which must stay `by another`; a claim made in a loop; a claimed card not written (MISSING); an agent with
# no claims (its writes decide, as before).

def queue_reader(tmp: Path, claimed: list[int], exist: list[int], other: str = "") -> T.AgentRun:
    cards = [tmp / "run" / "cards" / f"{i}.json" for i in (1, 2, 3)]
    cards[0].parent.mkdir(parents=True, exist_ok=True)
    for i in exist:
        cards[i - 1].write_text("{}")
    prompt = "Asks:\n1. Claim a case and write its card.\nBudget: 25 tool calls per case.\nDeliverables: " + ", ".join(map(str, cards))

    def work(w):
        for i in claimed:
            w.call(f"c{i}", "Bash", {"command": f"python3 /x/plan.py --run {tmp / 'run'} --claim {i} --reader 1"},
                   f"claimed case {i} (#{i}): cards/{i}.json holds its stub", side=True, aid="vvv")
            w.call(f"w{i}", "Bash", {"command": f"cat > {cards[i - 1]} <<'EOF'\n{{}}\nEOF"}, "", side=True, aid="vvv")
        if other:
            w.call("o", "Bash", {"command": other.format(c2=cards[1])}, "", side=True, aid="vvv")
    return run(tmp, prompt, "completed", {"finished": True}, work)


@pytest.mark.parametrize("claimed,exist,other,want,why", [
    ([1], [1, 2], "", ["1.json yes", "2.json by another", "3.json MISSING", "1 of 3 written by it"], "reported: the shared queue"),
    ([1], [1, 2], "jq . {c2} > /tmp/c2.txt", ["2.json by another", "1 of 3"], "a sibling's card read into a temp file"),
    ([1], [1, 2], "jq . {c2} 2>/dev/null", ["2.json by another"], "a sibling's card read, stderr thrown away"),
    ([1], [1, 2], "cp {c2} /tmp/", ["2.json by another"], "a copy from a sibling's card"),
    ([1, 2], [1], "", ["1.json yes", "2.json MISSING", "1 of 3 written by it"], "a claimed card not written"),
])
def test_a_queue_card_belongs_to_the_reader_that_claimed_it(tmp_path, claimed, exist, other, want, why):
    cell = table_row(A.audit_run(queue_reader(tmp_path, claimed, exist, other), tmp_path, {}))[5]
    for w in want:
        assert w in cell, (why, cell)


def test_a_claim_made_in_a_shell_loop_names_its_card(tmp_path):
    """Reader 4 of 2026-12-18 claimed with `for n in 10 11 8; do plan.py --claim "$n"; done`: its card is its own and the
    case counts (3 cases, so 75)."""
    cards = [tmp_path / "run" / "cards" / f"{i}.json" for i in (9, 7, 10)]
    cards[0].parent.mkdir(parents=True)
    for c in cards:
        c.write_text("{}")

    def work(w):
        for i in (9, 7):
            w.call(f"c{i}", "Bash", {"command": f"python3 /x/plan.py --run /r --claim {i} --reader 4"},
                   f"claimed case {i} (#{i}): cards/{i}.json holds its stub", side=True, aid="vvv")
        w.call("loop", "Bash", {"command": 'for n in 10 11 8; do python3 /x/plan.py --run /r --claim "$n" --reader 4; done'},
               "claimed case 10 (#55): cards/10.json holds its stub\nreader 4 still holds cards/10.json: finish that card",
               side=True, aid="vvv")
    a = run(tmp_path, "At most 25 tool calls per case.\nDeliverables: " + ", ".join(map(str, cards)), "completed",
            {"finished": True}, work)
    row = table_row(A.audit_run(a, tmp_path, {}))
    assert row[3] == "3 (75: 25 per case)" and "3 of 3 written by it" in row[5], row


def test_a_script_written_in_one_call_and_run_in_another_counts(tmp_path):
    """Verifier 1 of 2026-12-18 (no queue): one call writes verdicts-1.py with a here-doc naming verdicts-1.json, the
    next runs it. Its own file is `yes`."""
    out = tmp_path / "out" / "verdicts-1.json"
    out.parent.mkdir(parents=True)
    out.write_text("{}")
    script = tmp_path / "out" / "verdicts-1.py"

    def work(w):
        w.call("s1", "Bash", {"command": f"cat > {script} <<'EOF'\nimport json\nO = \"{out}\"\njson.dump([], open(O, 'w'))\nEOF"},
               "", side=True, aid="vvv")
        w.call("s2", "Bash", {"command": f"python3 {script}"}, "", side=True, aid="vvv")
    a = run(tmp_path, f"Budget: 25 tool calls.\nDeliverables: write {out}", "completed", {"finished": True}, work)
    assert table_row(A.audit_run(a, tmp_path, {}))[5] == "verdicts-1.json yes"


def test_a_card_the_agent_wrote_and_then_deleted_is_not_counted(tmp_path):
    """`N of M written by it` counts only the files that are there (the review of #293, F4)."""
    a = reader(tmp_path, [1, 2], [])
    (tmp_path / "cards" / "2.json").unlink()
    cell = table_row(A.audit_run(a, tmp_path, {}))[5]
    assert "1 of 3 written by it" in cell and "2.json MISSING" in cell, cell


# A background agent with no `finished` whose last event is long before the session's end is not running (a past
# session read with --all, an agent killed with its session): it is judged (the review of #293, F3). Rows: hours before
# the end; exactly 30 minutes (inclusive); a minute before (live, control); no session end known (as before).
@pytest.mark.parametrize("gap,running,why", [
    (3 * 3600, False, "its last event 3 hours before the session ended: stopped, not running"),
    (30 * 60, False, "exactly 30 minutes: the cutoff is inclusive"),
    (60, True, "a minute before the end: still running (control)"),
    (None, True, "no session end known: as before"),
])
def test_a_stale_background_agent_is_not_running(tmp_path, gap, running, why):
    out = tmp_path / "out" / "verdicts-1.json"
    prompt = f"Asks:\n1. Check each claim.\nBudget: 10 tool calls.\nDeliverables: write {out}"
    a = run(tmp_path, prompt, "async_launched", {}, lambda w: w.call("v1", "Bash", {"command": "git log -1"}, "abc", side=True, aid="vvv"))
    from datetime import datetime, timedelta
    last = a.end or a.start
    end = None if gap is None else (datetime.fromisoformat(last.replace("Z", "+00:00")) + timedelta(seconds=gap)).isoformat()
    row = A.audit_run(a, tmp_path, {"session_end": end})
    assert row["running"] is running, why
    assert ("not yet" if running else "MISSING") in table_row(row)[5], why


def test_the_session_end_reaches_the_audit(tmp_path, monkeypatch):
    """main() hands each agent its session's end, so a stale agent of a past session is judged."""
    seen = []
    real = A.still_running
    monkeypatch.setattr(A, "still_running", lambda a, end=None: seen.append(end) or real(a, end))
    out = tmp_path / "out" / "verdicts-1.json"
    run(tmp_path, f"Budget: 10 tool calls.\nDeliverables: write {out}", "async_launched", {},
        lambda w: w.call("v1", "Bash", {"command": "git log -1"}, "abc", side=True, aid="vvv"))
    A.main([str(tmp_path / "proj" / "sess.jsonl"), "--json", "--cwd", str(tmp_path)])
    assert seen and all(seen), seen
