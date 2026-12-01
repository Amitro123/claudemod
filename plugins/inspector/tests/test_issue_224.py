"""Issue #224: a leads preflight, a --path that scopes the cases it works, and an investigator held to its scope.

The invariants the report shows false: (1) a documented step, `plan.py --check-leads`, exists; (2) with --path, the
cases worked are about that path, not about whatever else a unit that touched it also changed, and a path that matches
nothing says so instead of saying the history has no fix; (3) a read outside the scope the brief named is declared,
where the verifier can check it.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from test_evidence import commit, new_repo, evidence  # noqa: F401  (puts the scripts on the path)
from test_plan import PLAN, make_run

SCRIPTS = Path(__file__).resolve().parent.parent / "skills" / "inspect" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import lint_leads  # noqa: E402
import plan as P  # noqa: E402


def plan_cli(*args: str):
    p = subprocess.run([sys.executable, str(PLAN), *args], capture_output=True, text=True, encoding="utf-8")
    return p.returncode, p.stdout, p.stderr


LEAD = {"where": "src/a.py:3", "what": "x", "breaks": "y", "level": "read"}


# ---- 1. plan.py --check-leads ---------------------------------------------------------------------------------

def test_check_leads_accepts_a_good_file_and_writes_nothing(tmp_path):
    run = make_run(tmp_path, 1)
    (run / "leads.json").write_text(json.dumps([LEAD, {**LEAD, "where": "src/b.py:9"}]), encoding="utf-8")
    rc, out, err = plan_cli("--run", str(run), "--check-leads")
    assert rc == 0 and "2 leads" in out, (out, err)
    assert not (run / "plan").exists(), "a preflight writes no plan"


def test_check_leads_reads_a_bom_as_the_verify_phase_does(tmp_path):
    run = make_run(tmp_path, 1)
    (run / "leads.json").write_bytes(b"\xef\xbb\xbf" + json.dumps([LEAD]).encode())
    assert plan_cli("--run", str(run), "--check-leads")[0] == 0


@pytest.mark.parametrize("body,says", [
    (json.dumps(LEAD) + "\n" + json.dumps(LEAD), "opening `[`"),             # an array whose [ was eaten (issue #200)
    ('[{"where": "a:1"', "invalid JSON"),                                       # a cut-off file
    (json.dumps({"where": "a:1"}), "expected a JSON array"),                    # one object, not an array
    (json.dumps([LEAD, "text"]), "not an object"),                              # a scalar among the leads
    (json.dumps([{**LEAD, "where": ""}]), "non-empty string `where`"),          # no where
    (json.dumps([{**LEAD, "complete": 5}]), "complete"),                        # a shape the merge scripts refuse
], ids=["missing bracket", "cut off", "object", "scalar item", "empty where", "bad complete"])
def test_check_leads_refuses_what_verify_would_refuse(tmp_path, body, says):
    run = make_run(tmp_path, 1)
    (run / "leads.json").write_text(body, encoding="utf-8")
    rc, out, err = plan_cli("--run", str(run), "--check-leads")
    assert rc == 2 and says in (out + err), (rc, out, err)
    assert plan_cli("--run", str(run), "--phase", "verify")[0] == 2, "the verify phase refuses the same file"


def test_check_leads_names_a_missing_file_and_the_step_that_writes_it(tmp_path):
    run = make_run(tmp_path, 1)
    rc, out, err = plan_cli("--run", str(run), "--check-leads")
    assert rc == 2 and "leads.json" in (out + err) and "merge_cards.py" in (out + err)


def test_check_leads_is_in_the_docs_where_the_step_is_named():
    text = (SCRIPTS.parent / "references" / "verify.md").read_text(encoding="utf-8")
    assert "plan.py" in text and "--check-leads" in text


# ---- 2. --path scopes the cases -----------------------------------------------------------------------------

A_OLD = "def x(items):\n    total = 0\n    for i in range(1, len(items)):\n        total += items[i]\n    return total\n"
A_NEW = A_OLD.replace("range(1, len", "range(0, len")
C_OLD = "def w(s):\n    return s.strip()[0]\n"
C_NEW = "def w(s):\n    s = s.strip()\n    if not s:\n        return ''\n    first = s[0]\n    return first\n"


@pytest.fixture(scope="module")
def scoped(tmp_path_factory):
    r = new_repo(tmp_path_factory.mktemp("scoped") / "r")
    commit(r, {"a/x.py": A_OLD, "b/y.py": "def y(v):\n    return v / len(v)\n", "c/w.py": C_OLD, "spec.md": "# spec\n"}, "initial")
    commit(r, {"a/x.py": A_NEW}, "fix: a sums the first item")
    commit(r, {"b/y.py": "def y(v):\n    return v / max(1, len(v))\n"}, "fix: b no longer divides by zero")
    # the real fix is in c; it touches a/ with one comment-sized file
    commit(r, {"c/w.py": C_NEW, "a/note.py": "NOTE = 1\n"}, "fix: c handles an empty string")
    return r


def fixes(ev):
    """The units worked as fixes: what the collector turns into cases."""
    return [u["title"] for u in ev["timeline"] if u["is_fix"]]


# The window holds 4 units: the initial commit (every file in it) and three fixes. Under --path a, the initial commit and
# "fix: a" are about it (a/x.py is half of the initial commit's lines, all of the fix's); "fix: c" touches a/note.py with
# 1 of its 7 changed code lines (14%, under the default 20%): in passing.
def test_a_unit_that_only_touches_the_path_in_passing_is_not_worked(scoped):
    ev = evidence.investigate(str(scoped), path="a")
    assert fixes(ev) == ["fix: a sums the first item"], "the real fix of c is not a case about a"
    s = ev["path_scope"]
    assert (s["units"], s["touch"], s["worked"]) == (4, 3, 2)
    assert [(x["title"], x["share"]) for x in s["in_passing"]] == [("fix: c handles an empty string", 0.14)]


def test_a_unit_named_with_unit_is_worked_even_when_it_touches_the_path_in_passing(scoped):
    label = evidence.investigate(str(scoped), path="a")["path_scope"]["in_passing"][0]["unit"]
    ev = evidence.investigate(str(scoped), path="a", unit=label)
    assert fixes(ev) == ["fix: c handles an empty string"] and ev["path_scope"]["in_passing"] == []


def test_path_share_zero_keeps_every_unit_that_touches_the_path(scoped):
    ev = evidence.investigate(str(scoped), path="a", path_share=0)
    assert "fix: c handles an empty string" in fixes(ev) and ev["path_scope"]["in_passing"] == []


def test_a_fix_that_spans_components_stays_when_a_third_of_it_is_under_the_path(tmp_path):
    """The seam a --path names is the reason for the run: 1 of 3 changed lines under b/ is about b."""
    r = new_repo(tmp_path / "r")
    commit(r, {"a/s.py": "x = 1\ny = 2\n", "b/u.py": "z = 0\n"}, "initial")
    commit(r, {"a/s.py": "x = 2\ny = 3\n", "b/u.py": "z = 1\n"}, "fix: a, b: the crash")
    ev = evidence.investigate(str(r), path="b")
    assert "fix: a, b: the crash" in fixes(ev) and ev["path_scope"]["in_passing"] == []


@pytest.mark.parametrize("share,kept", [(0.2, True), (0.5, False)], ids=["at the default floor", "stricter"])
def test_the_floor_is_inclusive(tmp_path, share, kept):
    r = new_repo(tmp_path / "r")
    commit(r, {"a/s.py": "1\n2\n3\n4\n", "b/u.py": "0\n"}, "initial")
    commit(r, {"a/s.py": "1x\n2x\n3x\n4x\n", "b/u.py": "0x\n"}, "fix: mostly a")      # 2 of 10 changed lines under b: 20%
    ev = evidence.investigate(str(r), path="b", path_share=share)
    assert ("fix: mostly a" in fixes(ev)) is kept


def test_a_file_path_and_a_folder_path_together(scoped):
    ev = evidence.investigate(str(scoped), path=["a/x.py", "spec.md"])
    assert fixes(ev) == ["fix: a sums the first item"]
    assert (ev["path_scope"]["touch"], ev["path_scope"]["worked"]) == (2, 2), "the initial commit touches both, and fix: a"


def test_a_path_nothing_touches_says_zero_in_scope_not_that_no_unit_says_fix(scoped):
    ev = evidence.investigate(str(scoped), path="nowhere")
    assert fixes(ev) == [] and ev["path_scope"] == {"units": 4, "touch": 0, "worked": 0, "in_passing": [], "min_share": 0.2}
    md = evidence.markdown(ev)
    assert "0 of 4 units touch --path nowhere" in md
    assert "no unit says fix" not in md, "the history has fixes; the path matched none of them"


def test_the_markdown_lists_what_was_left_in_passing(scoped):
    md = evidence.markdown(evidence.investigate(str(scoped), path="a"))
    assert "3 of 4 units in the window touch --path a; 2 worked" in md
    assert "only in passing" in md and "fix: c handles an empty string" in md and "14% under it" in md


def test_without_path_nothing_changes(scoped):
    ev = evidence.investigate(str(scoped))
    assert len(fixes(ev)) == 3 and ev.get("path_scope") is None


def test_a_unit_with_no_line_counts_is_not_dropped_for_it(tmp_path):
    """A rename or a mode change carries 0 lines: the share is undefined, and a unit that touches the path stays in."""
    r = new_repo(tmp_path / "r")
    commit(r, {"a/x.py": A_OLD}, "initial")
    commit(r, {"a/x.py": A_NEW}, "fix: first item")
    subprocess.run(["git", "-C", str(r), "mv", "a/x.py", "a/y.py"], check=True)
    subprocess.run(["git", "-C", str(r), "commit", "-qm", "fix: rename"], check=True)
    ev = evidence.investigate(str(r), path="a")
    assert ev["path_scope"]["in_passing"] == [] and "fix: rename" in fixes(ev) + [u["title"] for u in ev["timeline"]]


# ---- 3. the investigator and its scope ------------------------------------------------------------------------

def test_the_investigator_brief_carries_the_allowed_paths(tmp_path):
    run = make_run(tmp_path, 1)
    ev = json.loads((run / "evidence.json").read_text())
    ev["path"] = ["ingest/", "pipeline.yml"]
    (run / "evidence.json").write_text(json.dumps(ev), encoding="utf-8")
    assert plan_cli("--run", str(run))[0] == 0
    prompt = (run / "plan" / "investigator.prompt.md").read_text(encoding="utf-8")
    assert "Allowed paths: ingest, pipeline.yml" in prompt and "Out of scope reads" in prompt


def test_without_a_path_the_brief_names_no_scope(tmp_path):
    run = make_run(tmp_path, 1)
    assert plan_cli("--run", str(run))[0] == 0
    assert "Allowed paths" not in (run / "plan" / "investigator.prompt.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("rel", ["agents/investigator.md", "agents/verifier.md", "skills/inspect/references/case-file.md"])
def test_the_agents_and_the_case_file_say_where_an_out_of_scope_read_goes(rel):
    text = (SCRIPTS.parent.parent.parent / rel).read_text(encoding="utf-8")
    assert "Out of scope reads" in text, rel


@pytest.mark.parametrize("where,flagged", [
    ("ingest/a.py:3", False), ("ingest/sub/b.py", False), ("pipeline.yml:10", False),
    ("infra/template.json:4", True), ("dashboards/main.json", True), ("ingest2/a.py:1", True),
], ids=["inside", "nested", "named file", "outside", "outside json", "prefix is not a folder match"])
def test_lint_l11_flags_a_lead_whose_evidence_is_outside_the_path(where, flagged):
    found = lint_leads.lint({**LEAD, "where": where}, paths=["ingest", "pipeline.yml"])
    assert bool([f for f in found if f[0] == "L11"]) is flagged


def test_lint_l11_is_off_without_paths_and_off_for_a_declared_out_of_scope_lead():
    assert [f for f in lint_leads.lint({**LEAD, "where": "infra/t.json:1"}) if f[0] == "L11"] == []
    declared = {**LEAD, "where": "infra/t.json:1", "out_of_scope": True}
    assert [f for f in lint_leads.lint(declared, paths=["ingest"]) if f[0] == "L11"] == []


# ---- #217 follow-up comment: a stale plugin copy must be recognisable from a run --------------------------

def test_the_plugin_identity_counts_the_files_it_hashed():
    import snapshot
    ident = snapshot.plugin_identity()
    assert isinstance(ident["files"], int) and ident["files"] > 30, ident


def test_a_copy_with_one_file_less_has_another_fingerprint_and_count(tmp_path):
    import shutil
    import snapshot
    root = tmp_path / "copy"
    shutil.copytree(snapshot.PLUGIN_ROOT, root, ignore=shutil.ignore_patterns("__pycache__", "tests", "evals", "docs"))
    full = snapshot.plugin_identity(root)
    (root / "skills" / "inspect" / "scripts" / "merge_case_files.py").unlink()
    stale = snapshot.plugin_identity(root)
    assert stale["files"] == full["files"] - 1 and stale["fingerprint"] != full["fingerprint"]


def test_the_evidence_header_shows_the_file_count(scoped, tmp_path):
    import re
    assert evidence.main(["--repo", str(scoped), "--out", str(tmp_path / "out")]) == 0
    md = (tmp_path / "out" / "evidence.md").read_text(encoding="utf-8")
    assert re.search(r"^Inspector \S+ · fingerprint [0-9a-f]{12} · \d+ files$", md, re.M), md[:400]
