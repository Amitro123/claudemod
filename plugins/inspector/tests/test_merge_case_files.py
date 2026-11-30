"""#217 G10: several investigators' case files merge into one, with the header counts recomputed."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parent.parent / "skills" / "inspect" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import merge_case_files as M  # noqa: E402

SHA = "0632e9aaa3174689c1312d5b84e4b3e4b44c2eca"
CARD_1 = "CASE #1: the retry loop never resets                          [read]\nSymptom      the third upload gives up early\nClass        state"
CARD_2 = "CASE #2: settings are rewritten on a bad key                  [reproduced]\nSymptom      the file is replaced\nClass        contract"
CARD_3 = "CASE #3: the cache keys ignore the tenant                     [read]\nSymptom      one tenant sees another's rows\nClass        scope"


def lead(where, what, level="read", **kw):
    return {"where": where, "what": what, "level": level, "category": "broken-flow", "reach": "default-on", "breaks": "P1",
            "change": "reset the counter", "test": "tests/test_retry.py", **kw}


def case_file(cards, leads, *, units=12, fixes=5, titles=4, verdict="A small project.", brief="P1: uploads retry.",
              recs="- add a test per seam", skipped="#20 and #21 (past the budget)", sha=SHA, extra_header=" (corrected count)") -> str:
    block = ("\n```json\n" + json.dumps(leads, indent=2) + "\n```\n") if leads else ""
    return (f"# Case file: demo, since v1\n\n2026-11-26 · {units} units read · {fixes} fixes{extra_header} · {len(cards)} cases worked in depth · "
            f"{titles} from titles only\n\n## Verdict\n\n{verdict}\n\n## The brief\n\n{brief}\n\n## The pattern board\n\n| Class | Worked |\n|---|---|\n| state | {len(cards)} |\n\n"
            f"## Hotspots\n\nsrc/retry.py: two fixes.\n\n## Cases\n\n" + "\n\n".join(cards) + "\n\n## Open leads\n\n| # | Level |\n|---|---|\n| 1 | read |\n"
            + block + f"\n## Recommendations\n\n{recs}\n\n## Not investigated\n\n{skipped}\n\nInvestigated through {sha}\n")


A = case_file([CARD_1, CARD_2], [lead("src/retry.py:10", "the counter never resets after a success", id="L1"),
                                 lead("src/store.py:3", "the settings file is replaced on a bad key", "reproduced")])
B = case_file([CARD_3], [lead("src/cache.py:8", "cache keys ignore the tenant so rows leak between tenants"),
                         lead("src/retry.py:10", "the counter never resets after a success")], verdict="A cache problem.")


def merge(*texts, names=None):
    return M.merge([(names[i] if names else f"{chr(97 + i)}.md", t) for i, t in enumerate(texts)])


def test_header_counts_are_recomputed_from_the_merged_cards() -> None:
    text, leads, warnings = merge(A, B)
    header = text.splitlines()[2]
    assert header == "2026-11-26 · 12 units read · 5 fixes (corrected count) · 3 cases worked in depth · 4 from titles only"
    assert warnings == []


def test_a_card_two_files_share_is_written_once() -> None:
    text, _, _ = merge(A, case_file([CARD_1, CARD_3], []))
    assert text.count("CASE #1:") == 1 and text.count("CASE #3:") == 1
    assert text.splitlines()[2].count("3 cases worked in depth") == 1


def test_open_leads_merge_with_ids_a_rebuilt_table_and_a_json_block() -> None:
    text, leads, _ = merge(A, B)
    assert [x["where"] for x in leads] == ["src/retry.py:10", "src/store.py:3", "src/cache.py:8"]
    assert [x["id"] for x in leads] == ["L1", "L2", "L3"]
    assert leads[0]["found_by"] == "investigator-1" and leads[0]["also_found_by"] == ["investigator-2"]
    section = text.split("## Open leads")[1].split("## Recommendations")[0]
    assert "| L1 | read | src/retry.py:10 |" in section and "| L3 | read | src/cache.py:8 |" in section
    block = json.loads(section.split("```json")[1].split("```")[0])
    assert block == leads
    assert "| 1 | read |" not in section                               # the investigators' own tables are replaced, not kept


def test_free_text_sections_name_each_investigator_and_share_identical_paragraphs_once() -> None:
    text, _, _ = merge(A, B)
    verdict = text.split("## Verdict")[1].split("## The brief")[0]
    assert "**Investigator 1**\n\nA small project." in verdict and "**Investigator 2**\n\nA cache problem." in verdict
    recs = text.split("## Recommendations")[1].split("## Not investigated")[0]
    assert recs.count("add a test per seam") == 1 and "**Investigator 2**" not in recs      # identical in both: written once
    assert text.split("## The brief")[1].split("##")[0].strip() == "P1: uploads retry."     # the brief: the first file's


def test_the_ref_and_title_come_through_and_the_last_line_is_the_ref() -> None:
    text, _, _ = merge(A, B)
    assert text.startswith("# Case file: demo, since v1\n") and text.rstrip().endswith(f"Investigated through {SHA}")


@pytest.mark.parametrize("other, message", [
    (case_file([CARD_3], [], units=13), "states 13 units"),
    (case_file([CARD_3], [], fixes=9), "states 9 fixes"),
    (case_file([CARD_3], [], sha="a" * 40), "the files are not of the same ref"),
])
def test_files_of_different_runs_are_refused(other, message) -> None:
    with pytest.raises(M.Invalid, match=message):
        merge(A, other, names=["a.md", "b.md"])


def test_a_different_titles_only_count_warns_and_the_largest_is_written() -> None:
    text, _, warnings = merge(A, case_file([CARD_3], [], titles=7))
    assert "7 from titles only" in text.splitlines()[2] and any("from titles only" in w for w in warnings)


@pytest.mark.parametrize("broken, message", [
    ("# Not a case file\n", "no `# Case file"),
    ("# Case file: x\n\nsome text\n\n## Cases\n", "no header line"),
    (A.replace(f"Investigated through {SHA}", ""), "no final `Investigated through"),
])
def test_a_malformed_file_is_refused_naming_it(broken, message) -> None:
    with pytest.raises(M.Invalid, match=message):
        merge(A, broken, names=["a.md", "bad.md"])


def test_a_json_block_that_is_not_json_or_not_leads_is_refused() -> None:
    bad_json = A.replace("```json", "```json\n{not json}\n```\n```json", 1)
    with pytest.raises(M.Invalid, match="not valid JSON"):
        merge(bad_json, B, names=["a.md", "b.md"])
    not_objects = case_file([CARD_1], []).replace("## Recommendations", "```json\n[1, 2]\n```\n\n## Recommendations")
    with pytest.raises(M.Invalid):
        merge(not_objects, B)


def test_a_file_with_no_leads_or_no_cards_or_none_sections_merges() -> None:
    quiet = case_file([], [], recs="none", skipped="none", verdict="none")
    text, leads, _ = merge(A, quiet)
    assert [x["id"] for x in leads] == ["L1", "L2"] and "**Investigator 2**" not in text.split("## Verdict")[1].split("## The brief")[0]
    text, leads, _ = merge(quiet, quiet)
    assert "## Open leads\n\nnone" in text and leads == [] and "## Cases\n\nnone" in text
    assert text.splitlines()[2].count("0 cases worked in depth") == 1


def test_a_possible_duplicate_is_kept_flagged_and_reported() -> None:
    near = case_file([CARD_3], [lead("src/retry.py:12", "the retry counter never resets after a successful upload so later uploads give up")])
    _, leads, warnings = merge(A, near)
    assert any("possible duplicate" in w for w in warnings)
    assert any("possible_duplicate_of" in x for x in leads)


def test_cli_writes_both_files_and_refuses_one_file(tmp_path) -> None:
    a, b = tmp_path / "a.md", tmp_path / "b.md"
    a.write_text(A, encoding="utf-8")
    b.write_text(B, encoding="utf-8")
    out, leads = tmp_path / "case-file.md", tmp_path / "leads.json"
    run = lambda *args: subprocess.run([sys.executable, str(SCRIPTS / "merge_case_files.py"), *args], capture_output=True, text=True, encoding="utf-8")
    done = run(str(a), str(b), "--out", str(out), "--leads-out", str(leads))
    assert done.returncode == 0 and "merged 2 case files: 3 cases, 3 open leads" in done.stdout, done.stderr
    assert json.loads(leads.read_text(encoding="utf-8"))[0]["id"] == "L1" and "3 cases worked in depth" in out.read_text(encoding="utf-8")
    one = run(str(a), "--out", str(tmp_path / "o.md"))
    assert one.returncode == 2 and "two or more" in one.stderr and not (tmp_path / "o.md").exists()
    missing = run(str(a), str(tmp_path / "nope.md"), "--out", str(tmp_path / "o2.md"))
    assert missing.returncode == 2 and "cannot read" in missing.stderr and not (tmp_path / "o2.md").exists()


def test_the_help_and_the_docs_name_the_script() -> None:
    plugin = Path(__file__).parent.parent
    assert "merge_case_files.py" in (plugin / "skills" / "inspect" / "references" / "parallel.md").read_text(encoding="utf-8")
    assert "merge_case_files.py" in (plugin / "skills" / "inspect" / "references" / "case-file.md").read_text(encoding="utf-8")
