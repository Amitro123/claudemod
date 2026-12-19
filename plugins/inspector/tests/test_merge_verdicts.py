"""Tests for merge_verdicts.py: the verifier's verdicts are merged into the leads by `where`."""
from __future__ import annotations

import json

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "inspect" / "scripts"))

import merge_verdicts  # noqa: E402


def lead(where, **kw):
    return {"where": where, "what": "w", "category": "hardening", "reach": "default-on", **kw}


def verdict(where, v="REAL", **kw):
    return {"where": where, "verdict": v, "evidence": "probe", "corrected": {}, "false_claims": [], **kw}


def run(tmp_path, capsys, leads, verdicts, *args):
    lf, vf, out = tmp_path / "l.json", tmp_path / "v.json", tmp_path / "o.json"
    out.unlink(missing_ok=True)
    lf.write_text(leads if isinstance(leads, str) else json.dumps(leads), encoding="utf-8")
    vf.write_text(verdicts if isinstance(verdicts, str) else json.dumps(verdicts), encoding="utf-8")
    code = merge_verdicts.main(["--leads", str(lf), "--verdicts", str(vf), "--out", str(out), *args])
    merged = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
    return code, merged, capsys.readouterr().err


def test_match_and_merge(tmp_path, capsys) -> None:
    code, m, err = run(tmp_path, capsys, [lead("a.py:1", not_verified=["x"])],
                       [verdict("a.py:1", false_claims=["claim 2"], unverifiable=["host format"])])
    assert code == 0
    assert m[0]["verdict"] == "REAL" and m[0]["verified_by"] == "verifier"
    assert m[0]["false_claims"] == ["claim 2"] and m[0]["not_verified"] == ["x", "host format"]
    assert "REAL: 1" in err


def test_relabel_keeps_original(tmp_path, capsys) -> None:
    code, m, err = run(tmp_path, capsys, [lead("a.py:1")],
                       [verdict("a.py:1", corrected={"category": "broken-flow", "reach": "opt-in", "test_kind": "behavioral"})])
    assert m[0]["category"] == "broken-flow" and m[0]["original_category"] == "hardening"
    assert m[0]["reach"] == "opt-in" and m[0]["original_reach"] == "default-on"
    assert m[0]["test_kind"] == "behavioral"
    assert "relabelled: 1" in err


def test_same_label_is_not_a_relabel(tmp_path, capsys) -> None:
    _, m, err = run(tmp_path, capsys, [lead("a.py:1")], [verdict("a.py:1", corrected={"category": "hardening"})])
    assert "original_category" not in m[0] and "relabelled: 0" in err


def test_drop_not_real_option(tmp_path, capsys) -> None:
    leads, vs = [lead("a.py:1"), lead("b.py:2")], [verdict("a.py:1", "NOT REAL"), verdict("b.py:2")]
    _, kept, _ = run(tmp_path, capsys, leads, vs)
    assert [x["verdict"] for x in kept] == ["NOT REAL", "REAL"]
    _, dropped, _ = run(tmp_path, capsys, leads, vs, "--drop-not-real")
    assert [x["where"] for x in dropped] == ["b.py:2"]


def test_unmatched_verdict_exits_2(tmp_path, capsys) -> None:
    code, m, err = run(tmp_path, capsys, [lead("a.py:1")], [verdict("zzz.py:9")])
    assert code == 2 and m is None and "zzz.py:9" in err


def test_missing_verdict_is_unverified(tmp_path, capsys) -> None:
    code, m, err = run(tmp_path, capsys, [lead("a.py:1"), lead("b.py:2")], [verdict("a.py:1")])
    assert code == 0 and m[1]["verdict"] == "unverified" and "verified_by" not in m[1]
    assert "unverified: 1" in err


def test_invalid_json_exits_2(tmp_path, capsys) -> None:
    code, m, err = run(tmp_path, capsys, [lead("a.py:1")], "{not json")
    assert code == 2 and m is None and "JSON" in err
    code, m, err = run(tmp_path, capsys, '{"a": 1}', [verdict("a.py:1")])
    assert code == 2 and "array" in err


def test_duplicate_where_in_leads_is_an_error(tmp_path, capsys):
    code, merged, err = run(tmp_path, capsys, [lead("a.py:1"), lead("a.py:1")], [verdict("a.py:1", "NOT REAL")], "--drop-not-real")
    assert code == 2 and merged is None
    assert "a.py:1" in err and "unique" in err


def test_conflicting_verdicts_for_one_where_is_an_error(tmp_path, capsys):
    vs = [verdict("a.py:1", "REAL"), verdict("a.py:1", "NOT REAL")]
    code, merged, err = run(tmp_path, capsys, [lead("a.py:1")], vs)
    assert code == 2 and merged is None and "a.py:1" in err and "disagree" in err
    code, _, _ = run(tmp_path, capsys, [lead("a.py:1")], vs[::-1])
    assert code == 2


def test_identical_duplicate_verdicts_are_allowed(tmp_path, capsys):
    code, merged, _ = run(tmp_path, capsys, [lead("a.py:1")], [verdict("a.py:1"), verdict("a.py:1")])
    assert code == 0 and [m["verdict"] for m in merged] == ["REAL"]


def test_unique_locations_unchanged_and_drop_only_the_verdict_holder(tmp_path, capsys):
    code, merged, _ = run(tmp_path, capsys, [lead("a.py:1"), lead("a.py:2"), lead("a.py:3")],
                          [verdict("a.py:2", "NOT REAL")], "--drop-not-real")
    assert code == 0
    assert [(m["where"], m["verdict"]) for m in merged] == [("a.py:1", "unverified"), ("a.py:3", "unverified")]


def test_verdict_matching_no_lead_still_errors(tmp_path, capsys):
    code, _, err = run(tmp_path, capsys, [lead("a.py:1")], [verdict("zzz:9")])
    assert code == 2 and "zzz:9" in err


def test_repeated_verdicts_flags_all_honoured_and_counted(tmp_path, capsys) -> None:
    lf, out = tmp_path / "l.json", tmp_path / "o.json"
    lf.write_text(json.dumps([lead("a.py:1"), lead("b.py:2")]), encoding="utf-8")
    v1, v2 = tmp_path / "v1.json", tmp_path / "v2.json"
    v1.write_text(json.dumps([verdict("a.py:1", "REAL")]), encoding="utf-8")
    v2.write_text(json.dumps([verdict("b.py:2", "NOT REAL")]), encoding="utf-8")
    code = merge_verdicts.main(["--leads", str(lf), "--verdicts", str(v1), "--verdicts", str(v2), "--out", str(out)])
    err = capsys.readouterr().err
    merged = json.loads(out.read_text(encoding="utf-8"))
    assert code == 0 and [m["verdict"] for m in merged] == ["REAL", "NOT REAL"]
    assert f"verdicts file {v1}: 1 verdicts" in err and f"verdicts file {v2}: 1 verdicts" in err


def test_output_is_written_atomically(tmp_path, capsys, monkeypatch) -> None:
    """A write that fails part-way leaves the previous output intact and no stray temp file behind."""
    import os
    lf, vf, out = tmp_path / "l.json", tmp_path / "v.json", tmp_path / "o.json"
    lf.write_text(json.dumps([lead("a.py:1")]), encoding="utf-8")
    vf.write_text(json.dumps([verdict("a.py:1")]), encoding="utf-8")
    out.write_text("previous run", encoding="utf-8")

    def broken(src, dst):
        raise OSError("disk full")
    monkeypatch.setattr(os, "replace", broken)
    try:
        merge_verdicts.main(["--leads", str(lf), "--verdicts", str(vf), "--out", str(out)])
    except OSError:
        pass
    assert out.read_text(encoding="utf-8") == "previous run"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["l.json", "o.json", "v.json"]


def test_output_keeps_unix_newlines(tmp_path, capsys) -> None:
    run(tmp_path, capsys, [lead("a.py:1")], [verdict("a.py:1")])
    assert b"\r\n" not in (tmp_path / "o.json").read_bytes()


def test_empty_leads_need_no_verdict_file_and_write_an_empty_array(tmp_path) -> None:
    """R062-03: a run with no lead to verify still gets merged.json."""
    import subprocess
    import sys
    script = Path(__file__).parent.parent / "skills" / "inspect" / "scripts" / "merge_verdicts.py"
    (tmp_path / "leads.json").write_text("[]", encoding="utf-8")
    p = subprocess.run([sys.executable, str(script), "--leads", str(tmp_path / "leads.json"), "--out", str(tmp_path / "merged.json")],
                       capture_output=True, text=True, encoding="utf-8")
    assert p.returncode == 0, p.stderr
    assert json.loads((tmp_path / "merged.json").read_text(encoding="utf-8")) == []


def test_leads_without_any_verdict_file_are_still_refused(tmp_path) -> None:
    import subprocess
    import sys
    script = Path(__file__).parent.parent / "skills" / "inspect" / "scripts" / "merge_verdicts.py"
    (tmp_path / "leads.json").write_text(json.dumps([{"where": "a.py:1", "what": "x y z w", "level": "read"}]), encoding="utf-8")
    p = subprocess.run([sys.executable, str(script), "--leads", str(tmp_path / "leads.json"), "--out", str(tmp_path / "merged.json")],
                       capture_output=True, text=True, encoding="utf-8")
    assert p.returncode == 2 and not (tmp_path / "merged.json").exists()


def test_malformed_verdict_entries_exit_2_naming_each(tmp_path, capsys) -> None:
    """Second 2026-11-14 inspection: ["oops"], [null] or a string `corrected` ended in an AttributeError (exit 1)."""
    for bad, needle in (('["oops"]', "expected an object, got str"), ("[null]", "got NoneType"),
                        (json.dumps([verdict("a.py:1", corrected="x")]), "`corrected` must be an object"),
                        (json.dumps([{"verdict": "REAL"}]), "no `where`")):
        code, m, err = run(tmp_path, capsys, [lead("a.py:1")], bad)
        assert code == 2 and m is None and needle in err, (bad, err)


def test_repair_escapes_fixes_a_windows_path_written_raw(tmp_path, capsys) -> None:
    """2026-11-15: a verifier on Windows wrote C:\\Users raw; \\U is no JSON escape and the merge stopped."""
    raw = '[{"where": "a.py:1", "verdict": "REAL", "evidence": "read C:\\Users\\amit\\a.py and C:\\x", "corrected": {}}]'
    code, m, err = run(tmp_path, capsys, [lead("a.py:1")], raw)
    assert code == 2 and m is None and "escape" in err, "without the flag a bad file still stops the merge"
    code, m, err = run(tmp_path, capsys, [lead("a.py:1")], raw, "--repair-escapes")
    assert code == 0 and m[0]["verdict"] == "REAL" and "C:\\Users\\amit\\a.py" in m[0]["verifier_evidence"]
    assert "repaired stray backslashes" in err and (tmp_path / "v.json.orig").read_text(encoding="utf-8") == raw


# ---- #217 G5: verdicts join on `id` first, `where` second ----------------------------------------------------------------

def test_two_leads_with_one_where_are_told_apart_by_id(tmp_path, capsys) -> None:
    leads = [lead("a.py:5", id="L1", what="one"), lead("a.py:5", id="L2", what="two")]
    code, m, err = run(tmp_path, capsys, leads, [verdict("a.py:5", "REAL", id="L2"), verdict("a.py:5", "NOT REAL", id="L1")])
    assert code == 0 and [(x["id"], x["verdict"]) for x in m] == [("L1", "NOT REAL"), ("L2", "REAL")]


def test_an_unmatched_id_or_where_is_named(tmp_path, capsys) -> None:
    code, m, err = run(tmp_path, capsys, [lead("a.py:5", id="L1")], [verdict("a.py:5", id="L7")])
    assert code == 2 and m is None and "verdicts match no lead: id L7 (a.py:5)" in err
    code, _, err = run(tmp_path, capsys, [lead("a.py:5", id="L1")], [verdict("zzz.py:1")])
    assert code == 2 and "verdicts match no lead: zzz.py:1" in err


def test_a_verdict_with_no_id_joins_on_where_as_before(tmp_path, capsys) -> None:
    code, m, _ = run(tmp_path, capsys, [lead("a.py:5", id="L1"), lead("b.py:1", id="L2")], [verdict("b.py:1", "REAL-LOW")])
    assert code == 0 and [x["verdict"] for x in m] == ["unverified", "REAL-LOW"]


def test_a_verdict_with_no_id_is_refused_when_leads_share_its_where(tmp_path, capsys) -> None:
    code, m, err = run(tmp_path, capsys, [lead("a.py:5", id="L1"), lead("a.py:5", id="L2")], [verdict("a.py:5")])
    assert code == 2 and m is None and "names no `id`" in err and "L1, L2" in err


def test_a_shared_where_is_still_refused_when_a_lead_has_no_id(tmp_path, capsys) -> None:
    code, _, err = run(tmp_path, capsys, [lead("a.py:5", id="L1"), lead("a.py:5")], [verdict("a.py:5", id="L1")])
    assert code == 2 and "two leads share the same where: a.py:5" in err and "give each lead an `id`" in err


def test_a_leads_file_with_no_ids_is_named_by_position(tmp_path, capsys) -> None:
    code, m, _ = run(tmp_path, capsys, [lead("a.py:5"), lead("b.py:1")], [verdict("b.py:1", id="L2"), verdict("a.py:5", "NOT REAL", id="L1")])
    assert code == 0 and [x["verdict"] for x in m] == ["NOT REAL", "REAL"]
    code, _, err = run(tmp_path, capsys, [lead("a.py:5"), lead("b.py:1")], [verdict("a.py:5", id="L9")])
    assert code == 2 and "id L9" in err


def test_an_id_and_a_where_that_name_two_leads_are_refused(tmp_path, capsys) -> None:
    code, _, err = run(tmp_path, capsys, [lead("a.py:5", id="L1"), lead("b.py:1", id="L2")], [verdict("b.py:1", id="L1")])
    assert code == 2 and "they name two different leads" in err


def test_two_different_verdicts_for_one_id_disagree_and_identical_ones_are_fine(tmp_path, capsys) -> None:
    leads = [lead("a.py:5", id="L1")]
    code, _, err = run(tmp_path, capsys, leads, [verdict("a.py:5", "REAL", id="L1"), verdict("a.py:5", "NOT REAL", id="L1")])
    assert code == 2 and "disagree" in err
    code, m, _ = run(tmp_path, capsys, leads, [verdict("a.py:5", "REAL", id="L1"), verdict("a.py:5", "REAL", id="L1")])
    assert code == 0 and len(m) == 1


def test_two_leads_with_the_same_id_are_refused(tmp_path, capsys) -> None:
    code, _, err = run(tmp_path, capsys, [lead("a.py:5", id="L1"), lead("b.py:1", id="L1")], [verdict("a.py:5", id="L1")])
    assert code == 2 and "two leads share the same id: L1" in err


# Review of 2026-12-15, I1: `corrected` was copied key by key into the merged lead, after the verdict and its
# provenance were set, so a verifier's malformed `corrected` could overwrite them. Each row: what `corrected` held,
# and the text the refusal names. Chosen: the verdict itself, the identity (id, where), each provenance field the
# merge writes, the reader's probe, and a key no producer writes.
PROTECTED_ROWS = [
    ({"verdict": "REAL"}, "verdict"),
    ({"id": "L9"}, "id"),
    ({"where": "z.py:9"}, "where"),
    ({"verified_by": "reader"}, "verified_by"),
    ({"verdict_basis": ""}, None),  # empty: skipped, as before; the merge writes nothing for it
    ({"verdict_basis": "independent"}, "verdict_basis"),
    ({"verifier_evidence": "made up"}, "verifier_evidence"),
    ({"probe_file": None}, None),  # an empty value was skipped before and still is: no write, no refusal
    ({"probe_file": "other.py"}, "probe_file"),
    ({"not_verified": []}, "not_verified"),  # an empty list would have erased the lead's doubts
    ({"not_verified": ["x"]}, "not_verified"),
    ({"severity": "high"}, "severity"),
]


def test_corrected_cannot_write_protected_or_unknown_fields(tmp_path, capsys) -> None:
    for corrected, named in PROTECTED_ROWS:
        leads = [lead("a.py:1", id="L1", probe_file="probe.py")]
        code, m, err = run(tmp_path, capsys, leads, [verdict("a.py:1", "NOT REAL", id="L1", corrected=corrected)])
        if named is None:
            assert code == 0 and m[0]["verdict"] == "NOT REAL" and m[0]["probe_file"] == "probe.py", (corrected, err)
            continue
        assert code == 2 and m is None, (corrected, code, m)
        assert f"`corrected` may not set `{named}`" in err, (corrected, err)


def test_corrected_cannot_clear_the_independent_check_warning(tmp_path, capsys) -> None:
    leads = [lead("a.py:1", id="L1", probe_file="probe.py")]
    code, m, err = run(tmp_path, capsys, leads, [verdict("a.py:1", "REAL", id="L1", corrected={"verdict_basis": "own probe"})])
    assert code == 2 and m is None and "`corrected` may not set `verdict_basis`" in err
    # Without the attempt, the warning stands.
    code, m, _ = run(tmp_path, capsys, leads, [verdict("a.py:1", "REAL", id="L1")])
    assert code == 0 and m[0]["verdict_basis"] == merge_verdicts.NOT_RECORDED_BASIS


# Each legal key with a value of its type is kept; a wrong type is refused.
def test_corrected_legal_keys_and_types(tmp_path, capsys) -> None:
    ok = {"category": "broken-flow", "reach": "conditional", "reach_when": "a flag is on", "test_kind": "behavioral",
          "query_run": {"mode": "read-only", "status": "executed", "observed": "3 rows"}}
    code, m, err = run(tmp_path, capsys, [lead("a.py:1")], [verdict("a.py:1", corrected=ok)])
    assert code == 0, err
    for k, v in ok.items():
        assert m[0][k] == v, k
    for bad, named in (({"category": ["x"]}, "category"), ({"reach_when": 3}, "reach_when"),
                       ({"test_kind": {"a": 1}}, "test_kind"), ({"query_run": "ran it"}, "query_run")):
        code, m, err = run(tmp_path, capsys, [lead("a.py:1")], [verdict("a.py:1", corrected=bad)])
        assert code == 2 and m is None and f"`corrected.{named}` must be" in err, (bad, err)


# A verdict outside the four values was merged as it was (`verified_by: verifier`), or as `unverified` with
# `verified_by: verifier` when missing. Case and spacing as the verifiers write them are accepted.
def test_verdict_values(tmp_path, capsys) -> None:
    for v in ("REAL", "REAL-LOW", "NOT REAL", "UNVERIFIABLE", "real-low", " Not Real "):
        code, m, err = run(tmp_path, capsys, [lead("a.py:1")], [verdict("a.py:1", v)])
        assert code == 0, (v, err)
    for v in ("REALISH", "", None, "unverified", 1):
        code, m, err = run(tmp_path, capsys, [lead("a.py:1")], [verdict("a.py:1", v)])
        assert code == 2 and m is None and "`verdict` must be one of" in err, (v, err)


# Review of 2026-12-15, I3: a plan beside the leads that could not be read (bad JSON, not an object, chunks of the
# wrong shape) read as "no plan", so the check that every planned verdict file is merged was skipped. Each row: what
# plan/expect.json holds, and whether the merge may write merged.json without --partial.
def _plan_run(tmp_path, plan):
    run = tmp_path / "run"
    (run / "plan").mkdir(parents=True)
    if plan is not None:
        (run / "plan" / "expect.json").write_text(plan if isinstance(plan, str) else json.dumps(plan), encoding="utf-8")
    (run / "leads.json").write_text(json.dumps([lead("a.py:1")]), encoding="utf-8")
    (run / "verdicts-1.json").write_text(json.dumps([verdict("a.py:1")]), encoding="utf-8")
    return run


def _merge(run, capsys, *extra):
    out = run / "merged.json"
    code = merge_verdicts.main(["--leads", str(run / "leads.json"), "--verdicts", str(run / "verdicts-1.json"), "--out", str(out), *extra])
    return code, out.exists(), capsys.readouterr().err


PLAN_ROWS = [
    # (name, plan, may merge without --partial)
    ("no plan (a legacy run)", None, True),
    ("a valid plan, complete", {"verifier_chunks": [{"verdicts": "verdicts-1.json"}]}, True),
    ("a valid plan with no chunks", {"verifier_chunks": []}, True),
    ("a valid plan, a chunk not passed", {"verifier_chunks": [{"verdicts": "verdicts-1.json"}, {"verdicts": "verdicts-2.json"}]}, False),
    ("invalid JSON", "{not json", False),
    ("not an object", "[]", False),
    ("no verifier_chunks", {"phases": []}, False),
    ("verifier_chunks not a list", {"verifier_chunks": "verdicts-1.json"}, False),
    ("a chunk that is not an object", {"verifier_chunks": ["verdicts-1.json"]}, False),
    ("a chunk with no verdicts file", {"verifier_chunks": [{"lines": 3}]}, False),
    ("a chunk outside the run folder", {"verifier_chunks": [{"verdicts": "../verdicts-1.json"}]}, False),
    ("a chunk with an absolute path", {"verifier_chunks": [{"verdicts": "/tmp/verdicts-1.json"}]}, False),
]


@pytest.mark.parametrize("name,plan,ok", PLAN_ROWS, ids=[r[0] for r in PLAN_ROWS])
def test_plan_completeness(tmp_path, capsys, name, plan, ok):
    run = _plan_run(tmp_path, plan)
    code, wrote, err = _merge(run, capsys)
    assert (code == 0 and wrote) if ok else (code == 2 and not wrote), (name, code, err)


@pytest.mark.parametrize("plan", ["{not json", {"verifier_chunks": "x"}])
def test_invalid_plan_with_partial_merges_and_says_completeness_is_unknown(tmp_path, capsys, plan):
    code, wrote, err = _merge(_plan_run(tmp_path, plan), capsys, "--partial")
    assert code == 0 and wrote and "completeness unknown" in err


def test_unreadable_plan_is_not_read_as_no_plan(tmp_path, capsys, monkeypatch):
    run = _plan_run(tmp_path, {"verifier_chunks": []})
    real = open

    def fake(path, *a, **kw):
        if str(path).endswith("expect.json"):
            raise PermissionError("denied")
        return real(path, *a, **kw)

    monkeypatch.setattr("builtins.open", fake)
    code, wrote, err = _merge(run, capsys)
    assert code == 2 and not wrote and "denied" in err


# The review of #294 (F3): a verifier's correction must not leave the pair default-on + reach_when, which the merge's
# normalization removes from the leads. Rows: the reach corrected to default-on on a lead that names a condition (the
# finding); a condition added to a default-on lead; both corrected at once; another spelling with a tail; then the
# corrections that must stay as they are: default-on with no condition anywhere, a blank condition, conditional.
CORRECTION_CASES = [
    ("reach corrected onto a lead with a condition", {"reach": "conditional", "reach_when": "on Windows"},
     {"reach": "default-on"}, "conditional", True),
    ("condition added to a default-on lead", {"reach": "default-on"}, {"reach_when": "only with --deep"}, "conditional", True),
    ("both corrected at once", {"reach": "opt-in"}, {"reach": "default-on", "reach_when": "on Windows"}, "conditional", True),
    ("another spelling with a tail", {"reach": "conditional", "reach_when": "on Windows"},
     {"reach": "Default_On: every run"}, "conditional", True),
    ("default-on with no condition anywhere", {"reach": "conditional"}, {"reach": "default-on"}, "default-on", False),
    ("a blank condition", {"reach": "conditional", "reach_when": "  "}, {"reach": "default-on"}, "default-on", False),
    ("corrected to conditional", {"reach": "default-on", "reach_when": "on Windows"}, {"reach": "conditional"}, "conditional", False),
]


@pytest.mark.parametrize("name,labels,corrected,reach,noted", CORRECTION_CASES, ids=[c[0] for c in CORRECTION_CASES])
def test_a_verifiers_correction_cannot_leave_default_on_with_a_condition(tmp_path, capsys, name, labels, corrected, reach, noted):
    code, m, err = run(tmp_path, capsys, [{"where": "a.py:1", "what": "w", "category": "hardening", **labels}],
                       [verdict("a.py:1", corrected=corrected)])
    assert code == 0 and m[0]["reach"] == reach, name
    assert ("corrected label normalized" in err and "set to conditional" in err) == noted, (name, err)
    if noted and "reach" in corrected:
        assert m[0]["verifier_reach_as_written"] == corrected["reach"], name
    elif noted:
        assert m[0]["reach_as_written"] == labels["reach"] and "verifier_reach_as_written" not in m[0], name


# Round 2 of the review of #294. F2: a lead no reach correction touched is left as it came, though it holds the pair
# (a leads file merge_cards never normalized, edited by hand). F3: a verifier's reach that is no label still moves its
# sentence into reach_when, as before round 1.
@pytest.mark.parametrize("corrected,why", [({}, "no correction"), ({"category": "broken-flow"}, "a category correction only")])
def test_a_lead_no_reach_correction_touched_is_left_as_it_came(tmp_path, capsys, corrected, why):
    code, m, err = run(tmp_path, capsys, [lead("a.py:1", reach_when="on Windows")], [verdict("a.py:1", corrected=corrected)])
    assert code == 0 and m[0]["reach"] == "default-on" and "original_reach" not in m[0], why


def test_a_verifiers_sentence_for_reach_still_becomes_the_condition(tmp_path, capsys):
    code, m, err = run(tmp_path, capsys, [lead("a.py:1", reach="conditional", reach_when="on Windows")],
                       [verdict("a.py:1", corrected={"reach": "only when the cache is cold"})])
    assert code == 0 and m[0]["reach"] == "unknown" and m[0]["reach_when"] == "only when the cache is cold"
    assert m[0]["verifier_reach_as_written"] == "only when the cache is cold"
