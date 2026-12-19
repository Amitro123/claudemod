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
from pathlib import Path, PureWindowsPath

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


# ---- 4. the review of #293 (factory, 2026-12-19) ---------------------------------------------------------------------
# F1/F2: a command is a write of the card only when the card is what it writes into. Rows, each a shape a reader that
# only reads another reader's card really uses, and must stay `by another`: a read whose stderr goes away
# (`2>/dev/null`, `2>&1`), whose output goes to a temp file, a copy *from* the card, Python opening it to read, a temp
# file that only shares the card's name, a backup next to it. Then writes that must still count: a redirect with a
# quoted path, tee, a copy *to* the card's folder, `sed -i`, a script that names the path through a variable, Node.

@pytest.mark.parametrize("read,why", [
    ("jq . {path} 2>/dev/null", "stderr thrown away: a read"),
    ("jq . {path} 2>&1 | head", "stderr joined to stdout: a read"),
    ("cat {path} > /tmp/c.txt", "a read saved to a temp file"),
    ("cp {path} /tmp/", "a copy from the card"),
    ("python3 -c \"import json; json.load(open('{path}'))\"", "python opening it to read"),
    ("cat > /tmp/{name} <<'EOF'\n{{}}\nEOF", "a temp file with the card's name in another folder"),
    ("cat {path} > {path}.bak", "a backup next to the card is another file"),
    ("python3 - <<'E'\nif 2 > 1: print(open('{path}').read())\nE", "a > inside a script's code is no redirect"),
])
def test_a_read_of_another_readers_card_is_not_a_write(tmp_path, read, why):
    row = A.audit_run(reader(tmp_path, [1], [2], read=read), tmp_path, {})
    cell = table_row(row)[5]
    assert "2.json by another" in cell and "1 of 3 written by it" in cell, (why, cell)


@pytest.mark.parametrize("shell,why", [
    ("echo {{}} >> \"{path}\"", "an appending redirect to a quoted path"),
    ("echo {{}} | tee {path}", "tee"),
    ("cp /tmp/{name} {folder}/", "a copy into the card's folder keeps the file name"),
    ("sed -i s/a/b/ {path}", "sed -i edits the card in place"),
    ("python3 - <<'E'\nD = '{folder}'\np = D + '/{name}'\nwith open(p, 'w') as f: f.write('{{}}')\nE",
     "a script naming the path through a variable"),
    ("node -e \"require('fs').writeFileSync('{path}', '{{}}')\"", "node's writeFileSync"),
    ("cd {folder} && echo {{}} > {name}", "a bare file name after a cd"),
    ("cat > /tmp/w.py <<'EOF'\nO = '{path}'\nopen(O, 'w').write('{{}}')\nEOF\npython3 /tmp/w.py",
     "a script written with a here-doc, then run (verifier 1 of 2026-12-18)"),
])
def test_a_shell_write_of_the_card_still_counts(tmp_path, shell, why):
    row = A.audit_run(reader(tmp_path, [1], [2], shell=shell), tmp_path, {})
    cell = table_row(row)[5]
    assert "1.json yes" in cell and "2.json by another" in cell, (why, cell)


def test_a_card_the_agent_wrote_and_then_deleted_is_not_counted(tmp_path):
    """F4: `N of M written by it` counts only the files that are there."""
    a = reader(tmp_path, [1, 2], [])
    (tmp_path / "cards" / "2.json").unlink()
    cell = table_row(A.audit_run(a, tmp_path, {}))[5]
    assert "1 of 3 written by it" in cell and "2.json MISSING" in cell, cell


# F3: a background agent with no `finished` whose last event is long before the session's end is not running (a past
# session read with --all, an agent killed with its session): it is judged. Rows: hours before the end (stale); a
# minute before (live, control); no session end known (as before).
@pytest.mark.parametrize("gap,running,why", [
    (3 * 3600, False, "its last event 3 hours before the session ended: stopped, not running"),
    (30 * 60, False, "exactly 30 minutes: the cutoff is inclusive (round 2, F10)"),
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


def test_the_session_end_reaches_the_audit(tmp_path, monkeypatch, capsys):
    """F3, wired: main() hands each agent its session's end, so a stale agent of a past session is judged."""
    seen = []
    real = A.still_running
    monkeypatch.setattr(A, "still_running", lambda a, end=None: seen.append(end) or real(a, end))
    out = tmp_path / "out" / "verdicts-1.json"
    run(tmp_path, f"Budget: 10 tool calls.\nDeliverables: write {out}", "async_launched", {},
        lambda w: w.call("v1", "Bash", {"command": "git log -1"}, "abc", side=True, aid="vvv"))
    A.main([str(tmp_path / "proj" / "sess.jsonl"), "--json", "--cwd", str(tmp_path)])
    assert seen and all(seen), seen


def test_a_claim_made_in_a_shell_loop_is_counted(tmp_path):
    """Reader 4 of 2026-12-18 claimed its third case with `for n in 10 11 8 12; do plan.py --claim $n; done`: the
    number is a variable, and one call's output says `claimed case 10` once among refusals. 3 cases, so 75."""
    def work(w):
        for i in (9, 7):
            w.call(f"c{i}", "Bash", {"command": f"python3 /x/plan.py --run /r --claim {i} --reader 4"},
                   f"claimed case {i} (#{i}): cards/{i}.json holds its stub", side=True, aid="vvv")
        w.call("loop", "Bash", {"command": 'for n in 10 11 8; do python3 /x/plan.py --run /r --claim "$n" --reader 4; done'},
               "claimed case 10 (#55): cards/10.json holds its stub\nreader 4 still holds cards/10.json: finish that card",
               side=True, aid="vvv")
    a = run(tmp_path, "At most 25 tool calls per case.", "completed", {"finished": True}, work)
    assert table_row(A.audit_run(a, tmp_path, {}))[3] == "3 (75: 25 per case)"


def test_a_script_written_in_one_call_and_run_in_another_counts(tmp_path):
    """Verifier 1 of 2026-12-18: one call writes verdicts-1.py with a here-doc, a later call runs it, and the script
    opens verdicts-1.json for writing. Its own file is `yes`, not `by another`."""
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


# The Windows runner (pytest-windows) failed on the first version of the F1 fix: a path written `C:\Users\...\1.json`
# lost its backslashes to POSIX shell escaping, and paths compared with `/` only. These rows run on every platform with a
# Windows path. Writes that must count: a here-doc to the card, tee, a copy into its folder, sed -i, the drive letter in
# another case, forward slashes, a script written in one call and run in the next. Reads that must not: stderr thrown
# away, a temp file of the same name, a copy from the card.
WIN_CARD = PureWindowsPath(r"C:\Users\runneradmin\AppData\Local\Temp\pytest-0\cards\1.json")
WIN_CASES = [
    ("cat > {p} <<'EOF'\n{{}}\nEOF", True, "a here-doc to the card"),
    ("echo {{}} | tee {p}", True, "tee"),
    ("cp C:\\Temp\\1.json {d}\\", True, "a copy into the card's folder"),
    ("sed -i s/a/b/ {p}", True, "sed -i"),
    ("echo {{}} > \"{p}\"", True, "a quoted path"),
    ("echo {{}} > {lower}", True, "the drive letter in lower case"),
    ("echo {{}} > {fwd}", True, "forward slashes"),
    ("jq . {p} 2>/dev/null", False, "a read, stderr thrown away"),
    ("cat > C:\\Temp\\1.json <<'EOF'\n{{}}\nEOF", False, "a temp file of the same name"),
    ("cp {p} C:\\Temp\\", False, "a copy from the card"),
]


@pytest.mark.parametrize("cmd,wrote,why", WIN_CASES, ids=[c[2] for c in WIN_CASES])
def test_a_windows_path_is_read_as_a_path(cmd, wrote, why):
    p = str(WIN_CARD)
    c = cmd.format(p=p, d=str(WIN_CARD.parent), lower="c" + p[1:], fwd=p.replace("\\", "/"))
    assert A.shell_writes(c, p, WIN_CARD) is wrote, (why, c, A.write_targets(c))


def test_a_windows_script_written_then_run_counts():
    out = r"C:\Users\me\run\verdicts-1.json"
    script = r"C:\Users\me\run\verdicts-1.py"
    w = Writer()
    calls = [T.Call("s1", "Bash", {"command": f"cat > {script} <<'EOF'\nO = r\"{out}\"\nopen(O, 'w').write('[]')\nEOF"}, ok=True)]
    scripts = A.scripts_written(calls)
    assert A.shell_writes(f"python3 {script}", out, PureWindowsPath(out), None, scripts)



# ---- 5. round 2 of the review of #293 (the fixes alone, 2026-12-19) -------------------------------------------------
# The reading of a command is sure only when it knows every command in it; otherwise the plain match of before decides,
# so the precise reading takes credit away only where it understood the whole command. Each row is one command (or two
# calls) against the card {p} in folder {d}, with the audit's folder elsewhere ({cwd}). `True`: the agent wrote the card.
def writes(tmp: Path, cmds: list[str], tool: str = "Bash") -> bool:
    card = tmp / "run" / "cards" / "2.json"
    cwd = tmp / "work"
    fmt = lambda c: c.format(p=card, d=card.parent, cwd=cwd)
    calls = [T.Call(f"c{i}", tool, {"command": fmt(c)}, ok=True) for i, c in enumerate(cmds)]
    scripts = A.scripts_written(calls)
    return any(A.shell_writes(fmt(c), str(card), card, cwd, scripts, tool) for c in cmds)


ROUND2 = [
    # what round 1 missed and the plain match had credited: each must still count
    (["cat <<'EOF' > {p}\n{{}}\nEOF"], True, "F4: the here-doc before the redirect"),
    (["tee {p} <<'EOF'\n{{}}\nEOF"], True, "F4: tee fed by a here-doc"),
    (["cat <<'EOF' > /tmp/w.py\nopen('{p}', 'w').write('{{}}')\nEOF", "python3 /tmp/w.py"], True,
     "F4: a script written with the here-doc first, run in the next call"),
    (["python3 - <<'A'\nprint(1)\nA\ncat > /tmp/w2.py <<'B'\nopen('{p}', 'w').write('{{}}')\nB", "python3 /tmp/w2.py"], True,
     "F4: an earlier here-doc doesn't take the script's body"),
    (["cat > /tmp/run.sh <<'EOF'\necho {{}} > {p}\nEOF\nbash /tmp/run.sh"], True, "F4: a shell script written, then run"),
    (["python3 - <<'E'\nimport os\np = '{p}'\nopen(p + '.tmp', 'w').write('{{}}')\nos.replace(p + '.tmp', p)\nE"], True,
     "F5: the atomic write, os.replace"),
    (["python3 - <<'E'\nfrom pathlib import Path\nPath('{p}.tmp').rename('{p}')\nE"], True, "F5: Path.rename"),
    (["node -e \"require('fs').copyFileSync('/tmp/x', '{p}')\""], True, "F5: fs.copyFileSync"),
    (["node -e \"const s = require('fs').createWriteStream('{p}')\""], True, "F5: createWriteStream"),
    (["python3 - <<'E'\nfrom pathlib import Path\nwith Path('{p}').open('w') as f: f.write('{{}}')\nE"], True,
     "F2: Path(p).open('w')"),
    (["bash -lc \"echo {{}} > {p}\""], True, "F9: bash -lc"),
    (["perl -pi -e 's/a/b/' {p}"], True, "F2: perl -pi"),
    (["dd if=/tmp/x of={p}"], True, "F2: dd of="),
    (["curl -s -o {p} https://example.invalid/x"], True, "F2: curl -o"),
    (["wget -q -O {p} https://example.invalid/x"], True, "F2: wget -O"),
    (["jq . /tmp/x | sponge {p}"], True, "F2: sponge"),
    (["bash <<'EOF'\necho {{}} > {p}\nEOF"], True, "F2: a here-doc run by bash"),
    (["grep x <<< hi\necho {{}} > {p}"], True, "F7: a here-string swallows no lines"),
    (["python3 /opt/tools/emit.py {p} > /tmp/log"], True, "F2: an unknown script given the card: not sure, the plain match"),
    (["echo \"unbalanced > {p}"], True, "a command that can't be parsed: the plain match, as before"),
    # reads that must not count
    (["cp {p} ."], False, "F1: a copy from the card into the current folder"),
    (["cat {p} > ./2.json"], False, "F1: a read into ./2.json"),
    (["cat > /tmp/w3.py <<'A'\nopen('{p}', 'w')\nA\npython3 - <<'B'\nprint(1)\nB"], False,
     "F8: a script written but never run; only the running line's own here-doc is read"),
    (["git show HEAD:x.json > /tmp/x.json && jq . {p} 2>/dev/null"], False, "a sure reading of readers and redirects"),
]


@pytest.mark.parametrize("cmds,wrote,why", ROUND2, ids=[r[2] for r in ROUND2])
def test_round2_write_and_read_forms(tmp_path, cmds, wrote, why):
    assert writes(tmp_path, cmds) is wrote, why


def test_round2_powershell_keeps_the_plain_match(tmp_path):
    """F3: PowerShell is not parsed as POSIX shell (a backslash is a separator there): the plain match decides."""
    assert writes(tmp_path, ['"{{}}" > {d}\\2.json'], tool="PowerShell")
    assert writes(tmp_path, ["Set-Content -Path {p} -Value '{{}}'"], tool="PowerShell")


def test_round2_a_home_path_is_the_deliverable(tmp_path, monkeypatch):
    """F6: the brief names `~/run/cards/2.json` and the agent writes `~/run/cards/2.json`; resolve() expands `~`."""
    monkeypatch.setenv("HOME", str(tmp_path))
    card = tmp_path / "run" / "cards" / "2.json"
    assert A.shell_writes("cat > ~/run/cards/2.json <<'EOF'\n{}\nEOF", "~/run/cards/2.json", card, tmp_path)
    assert not A.shell_writes("cat > ~/other/2.json <<'EOF'\n{}\nEOF", "~/run/cards/2.json", card, tmp_path)
