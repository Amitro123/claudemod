"""Issue #218: the skill lint resolves relative paths and links, the digest and the audit say how much of the run they
covered and which retro produced them, derived counts carry an exact/approx label, and requester hypotheses have a place."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
# The version the outputs name, read where they read it: a release bump must not break these tests.
VERSION = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "skills" / "distill" / "scripts"))
sys.path.insert(0, str(ROOT / "skills" / "agent-audit" / "scripts"))

import agents as A  # noqa: E402
import lint_skill as L  # noqa: E402
import trace as TR  # noqa: E402
import transcript as T  # noqa: E402
from test_retro import Writer, build_session, write_skill  # noqa: E402

COMPLETE = "## Procedure\n\n1. Run it.\n\n## Gotchas\n\n- x\n\n## Output\n\nA table.\n\nBudget: 10 tool calls.\n"


# ---- R1: dangling references -------------------------------------------------------------------------------------------

def lint_text(tmp_path, extra, **kw):
    d = tmp_path / "my-skill"
    write_skill(d, COMPLETE + extra)
    (d / "references").mkdir()
    (d / "references" / "a.md").write_text("a\n", encoding="utf-8")
    return d, L.lint(d, **kw)[0]


def test_a_sibling_plugin_path_in_a_draft_is_an_error(tmp_path):
    # Before: distill told drafts to cite ../agent-audit/references/brief-contract.md, which dangles once installed alone.
    _, errors = lint_text(tmp_path, "\nBriefs follow `../agent-audit/references/brief-contract.md`.\n")
    assert any("leaves the skill folder" in e and "brief-contract.md" in e for e in errors), errors


@pytest.mark.parametrize("text, why", [
    ("See `<skill_root>/../agent-audit/scripts/agents.py`.", "a path after the <skill_root> placeholder escapes too"),
    ("See `references/../../x.md`.", "a path that climbs out after a legitimate prefix"),
    ("See [brief](../agent-audit/references/brief-contract.md).", "a Markdown link to a sibling"),
    ("See [brief](<../agent-audit/references/b.md>).", "an angle-bracketed link target"),
    ("See [brief](../x.md \"title\").", "a link with a title"),
])
def test_escaping_forms_are_errors(tmp_path, text, why):
    _, errors = lint_text(tmp_path, "\n" + text + "\n")
    assert any("leaves the skill folder" in e for e in errors), (why, errors)


@pytest.mark.parametrize("text, why", [
    ("See [x](missing.md).", "a Markdown link to a file the folder lacks"),
    ("See [x](./references/gone.md).", "a ./ link to a missing file"),
    ("Read `./nothing.md`.", "a ./ path in prose"),
    ("See [x](references/a.md#frag) and [y](references/none.md#frag).", "the fragment is stripped before the check"),
])
def test_missing_relative_targets_are_errors(tmp_path, text, why):
    _, errors = lint_text(tmp_path, "\n" + text + "\n")
    assert any("is not in the folder" in e for e in errors), (why, errors)


@pytest.mark.parametrize("text, why", [
    ("See [x](references/a.md).", "an existing link"),
    ("See [x](./references/a.md) and `./references/a.md`.", "an existing ./ path"),
    ("See [x](#anchor), [y](https://example.com/a.md), [z](mailto:a@example.com).", "anchors and URLs are not files"),
    ("Run `cd ../repo && ls` from the project, not the skill. See references/a.md.", "a directory in a shell command is not a file the skill ships"),
    ("Use `git -C ../other log` and `pip install -e ../lib`.", "directories without an extension are left alone"),
    ("See [x]({{path}}) and `../<name>/x`.", "placeholders cannot be resolved"),
    ("```\ncurl https://example.com/../a\n```", "a URL with dots inside a fence"),
])
def test_resolvable_and_non_file_references_pass(tmp_path, text, why):
    _, errors = lint_text(tmp_path, "\n" + text + "\n")
    relative = [e for e in errors if "leaves the skill folder" in e or "is not in the folder" in e]
    assert relative == [], (why, relative)


def test_a_draft_that_links_only_its_own_files_lints_clean(tmp_path):
    d, errors = lint_text(tmp_path, "\nSee [a](references/a.md).\n")
    assert errors == [] and L.lint(d)[1] == []


def test_siblings_are_allowed_only_for_shipped_skills_and_only_when_they_exist(tmp_path):
    plugin = tmp_path / "plugin" / "skills"
    (plugin / "other" / "references").mkdir(parents=True)
    (plugin / "other" / "references" / "contract.md").write_text("c\n", encoding="utf-8")
    d = plugin / "mine"
    write_skill(d, COMPLETE + "\nBriefs follow `../other/references/contract.md`; also `../other/references/none.md`.\n")
    draft = L.lint(d)[0]
    shipped = L.lint(d, allow_siblings=True)[0]
    assert len([e for e in draft if "leaves the skill folder" in e]) == 2
    assert len([e for e in shipped if "leaves the skill folder" in e]) == 1 and "none.md" in " ".join(shipped)


def test_a_path_outside_even_the_plugin_is_an_error_for_shipped_skills(tmp_path):
    d = tmp_path / "skills" / "mine"
    write_skill(d, COMPLETE + "\nSee `../../../etc/hosts.conf`.\n")
    assert any("leaves the skill folder" in e for e in L.lint(d, allow_siblings=True)[0])


def test_cli_exposes_the_sibling_switch(tmp_path):
    d = tmp_path / "skills" / "mine"
    write_skill(d, COMPLETE + "\nSee `../mine/references/x.md`.\n")
    (d.parent / "other").mkdir()
    (d.parent / "other" / "x.md").write_text("x\n", encoding="utf-8")
    d.joinpath("SKILL.md").write_text(d.joinpath("SKILL.md").read_text(encoding="utf-8").replace("../mine/references/x.md", "../other/x.md"), encoding="utf-8")
    lint = [sys.executable, str(ROOT / "skills" / "distill" / "scripts" / "lint_skill.py"), str(d)]
    plain = subprocess.run(lint, capture_output=True, text=True, encoding="utf-8")
    shipped = subprocess.run(lint + ["--allow-siblings"], capture_output=True, text=True, encoding="utf-8")
    assert plain.returncode == 1 and "leaves the skill folder" in plain.stdout
    assert "leaves the skill folder" not in shipped.stdout


def test_the_distill_template_no_longer_hands_drafts_a_dangling_path():
    text = (ROOT / "skills" / "distill" / "SKILL.md").read_text(encoding="utf-8")
    assert "placed in the\n     draft's `references/`" in text or "draft's `references/`" in text
    assert "briefs in the shape of `../agent-audit" not in text


# ---- R2 / R4 / R5: coverage, provenance and labels ---------------------------------------------------------------------

def cut_session(tmp_path):
    """build_session's three agents, with one agent transcript removed and one malformed line in another."""
    path = build_session(tmp_path)
    sub = path.with_suffix("") / "subagents"
    (sub / "agent-ccc.jsonl").unlink()
    with open(sub / "agent-aaa.jsonl", "a", encoding="utf-8") as f:
        f.write("{not json\n")
    return path


def test_digest_header_says_how_much_of_the_run_it_covered(tmp_path):
    d = TR.digest(T.load(cut_session(tmp_path)))
    c = d["coverage"]
    assert (c["agent_transcripts_found"], c["agents_launched"], c["skipped_lines"]) == (2, 3, 1)
    text = TR.render(d)
    assert "coverage: steps " in text and "sub-agent transcripts 2 of 3" in text and "skipped lines: 1" in text
    assert "truncated: no" in text


def test_a_complete_session_reports_all_found_and_nothing_skipped(tmp_path):
    d = TR.digest(T.load(build_session(tmp_path)))
    assert (d["coverage"]["agent_transcripts_found"], d["coverage"]["agents_launched"], d["coverage"]["skipped_lines"]) == (3, 3, 0)


def test_every_silent_cut_is_named(tmp_path):
    w = Writer()
    w.user("T" * 3500)
    w.user("later " + "x" * 500)
    for i in range(6):
        w.call(f"c{i}", "Bash", {"command": f"echo {i}"}, "ok")
    w.text("F" * 4500)
    p = tmp_path / "s.jsonl"
    w.save(p)
    d = TR.digest(T.load(p), steps=4)
    assert d["coverage"]["truncated"] == ["steps", "task", "final answer", "later prompts"]
    assert d["coverage"]["steps_shown"] == 4 and d["coverage"]["steps_total"] == 6
    assert "truncated: yes (steps, task, final answer, later prompts)" in TR.render(d)


def test_skipped_lines_count_non_objects_too_and_reset_per_load(tmp_path):
    w = Writer()
    w.user("go")
    p = tmp_path / "s.jsonl"
    w.save(p)
    with open(p, "a", encoding="utf-8") as f:
        f.write("[1, 2]\n\"text\"\nbroken{\n")
    assert T.load(p).skipped_lines == 3
    assert T.load(p).skipped_lines == 3  # not 6: the count restarts with each load


def test_json_output_carries_coverage_provenance_and_labels(tmp_path):
    out = subprocess.run([sys.executable, str(ROOT / "skills" / "distill" / "scripts" / "trace.py"), str(cut_session(tmp_path)), "--json"],
                         capture_output=True, text=True, encoding="utf-8")
    data = json.loads(out.stdout)
    assert data["coverage"]["skipped_lines"] == 1 and data["provenance"].startswith("retro ")
    assert data["labels"]["calls"] == "exact" and data["labels"]["blocked"] == "approx"


def test_audit_header_has_coverage_provenance_and_counts_label(tmp_path):
    path = cut_session(tmp_path)
    out = subprocess.run([sys.executable, str(ROOT / "skills" / "agent-audit" / "scripts" / "agents.py"), str(path)],
                         capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    assert f"retro {VERSION} (content " in out.stdout
    assert "sub-agent transcripts 2 of 3" in out.stdout and "skipped lines: 1" in out.stdout
    assert "counts: calls, failed and failure rate are exact" in out.stdout
    data = json.loads(subprocess.run([sys.executable, str(ROOT / "skills" / "agent-audit" / "scripts" / "agents.py"), str(path), "--json"],
                                     capture_output=True, text=True, encoding="utf-8").stdout)
    assert data["coverage"]["agents_launched"] == 3 and data["labels"]["suggested_budget"] == "approx"


def test_provenance_names_the_version_and_changes_with_a_script(tmp_path):
    copy = tmp_path / "retro"
    shutil.copytree(ROOT / "skills", copy / "skills", ignore=shutil.ignore_patterns("__pycache__"))
    (copy / ".claude-plugin").mkdir()
    shutil.copy(ROOT / ".claude-plugin" / "plugin.json", copy / ".claude-plugin" / "plugin.json")
    first = T.provenance(copy)
    assert first.startswith(f"retro {VERSION} (content ") and len(first.split("content ")[1].rstrip(")")) == 12
    assert T.provenance(copy) == first
    script = copy / "skills" / "distill" / "scripts" / "trace.py"
    script.write_text(script.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
    assert T.provenance(copy) != first
    (copy / ".claude-plugin" / "plugin.json").write_text('{"version": "9.9.9"}', encoding="utf-8")
    assert T.provenance(copy).startswith("retro 9.9.9 (")


def test_provenance_never_raises_without_the_plugin_files(tmp_path):
    assert T.provenance(tmp_path / "nowhere") == "retro unknown (content unknown)"
    (tmp_path / "bad" / ".claude-plugin").mkdir(parents=True)
    (tmp_path / "bad" / ".claude-plugin" / "plugin.json").write_text("{", encoding="utf-8")
    assert T.provenance(tmp_path / "bad").startswith("retro unknown (")


def test_the_digest_marks_exact_and_approx_counts(tmp_path):
    text = TR.render(TR.digest(T.load(build_session(tmp_path))))
    assert "calls (exact)" in text and "failed (exact)" in text and "user prompts (exact)" in text
    assert "## Blocked or denied (approx: read from refusal wording)" in text
    assert "## Tried 3+ times (same tool and first words; approx)" in text


def test_a_text_transcript_marks_result_derived_counts_approx(tmp_path):
    f = tmp_path / "run.md"
    f.write_text("Do it.\n\n`git status`\n\nIt failed: error: not a git repository.\n", encoding="utf-8")
    d = TR.digest(T.load(f))
    assert d["labels"]["calls"] == "approx" and d["labels"]["failed"] == "approx" and d["labels"]["same_call_repeats"] == "exact"
    assert "calls (approx)" in TR.render(d)


def test_the_recommendations_guidance_keeps_the_label_with_a_count():
    text = (ROOT / "skills" / "distill" / "references" / "recommendations.md").read_text(encoding="utf-8")
    assert "exact" in text and "approx" in text and "Keep the digest's label" in text


# ---- R3: requester hypotheses ------------------------------------------------------------------------------------------

REC = """## R1: the brief omitted the path
- Destination: guidance
- Observed: three failed calls (evidence: steps 4-6 of the digest)
- Measured: 3 failed calls (exact)
- Existing: the brief had no path
- Change: name the path -> the brief template
- Why: hypothesis: the agent guessed
- Verify: the next run's failed-call count
"""
SECTION = "\n## Rejected or downgraded hypotheses\n"


def lint_rec(tmp_path, extra, hypotheses=True):
    f = tmp_path / "recommendations.md"
    f.write_text(REC + extra, encoding="utf-8")
    return L.lint_recommendations(f, hypotheses)


def test_a_section_with_well_formed_entries_lints_clean(tmp_path):
    errors, warnings = lint_rec(tmp_path, SECTION + "- the model was too small | evidence against: step 5 failed on the path, not the model | status: rejected\n"
                                "- auth expired | evidence against: steps 2-3 ran with the same token | status: downgraded\n")
    assert (errors, warnings) == ([], [])


@pytest.mark.parametrize("entry, why", [
    ("- the model was too small | status: rejected", "no evidence against"),
    ("- the model was too small | evidence against: step 5 | status: maybe", "a status that is neither rejected nor downgraded"),
    ("- the model was too small | evidence against: ( ) | status: rejected", "an empty evidence field"),
    ("- the model was too small", "a bare hypothesis"),
])
def test_a_malformed_entry_warns(tmp_path, entry, why):
    errors, warnings = lint_rec(tmp_path, SECTION + entry + "\n")
    assert errors == [] and any("malformed entry" in w for w in warnings), (why, warnings)


def test_none_is_a_valid_answer_and_a_missing_section_warns_only_when_asked(tmp_path):
    assert lint_rec(tmp_path, SECTION + "none\n") == ([], [])
    errors, warnings = lint_rec(tmp_path, "", hypotheses=True)
    assert errors == [] and any("Rejected or downgraded hypotheses" in w for w in warnings)
    assert lint_rec(tmp_path, "", hypotheses=False) == ([], [])


def test_an_empty_section_warns(tmp_path):
    _, warnings = lint_rec(tmp_path, SECTION + "\nSome prose.\n")
    assert any("no entry" in w for w in warnings)


def test_the_hypotheses_section_is_not_read_as_a_recommendation_block(tmp_path):
    errors, _ = lint_rec(tmp_path, SECTION + "- h | evidence against: step 1 | status: rejected\n")
    assert errors == []


def test_cli_flag_and_skill_text(tmp_path):
    f = tmp_path / "r.md"
    f.write_text(REC, encoding="utf-8")
    base = [sys.executable, str(ROOT / "skills" / "distill" / "scripts" / "lint_skill.py"), "--recommendations", str(f)]
    assert "hypotheses" not in subprocess.run(base, capture_output=True, text=True, encoding="utf-8").stdout
    assert "Rejected or downgraded hypotheses" in subprocess.run(base + ["--hypotheses"], capture_output=True, text=True, encoding="utf-8").stdout
    skill = (ROOT / "skills" / "distill" / "SKILL.md").read_text(encoding="utf-8")
    assert "run steps 2-4 blind" in skill and "Rejected or downgraded hypotheses" in skill
