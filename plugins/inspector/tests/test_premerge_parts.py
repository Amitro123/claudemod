"""premerge.py reads a diff over its 40k cap in parts, whole files each, instead of cutting it (retro of 2026-12-01, R2).

The invariant (CLAUDE.md: "a review whose input was cut is not a complete review"): the check reads the whole diff, or
says what it did not read. Over the cap it cut the diff and said so, and the author split it by hand: 23 of the eval
table's 65 rows record a cut, and the 2026-12-01 session spent 5 calls splitting two PRs.

Rows, each with its reason: three files that fit only one per part; a yes in one part only; an answer missing in one
part; one file alone over the cap (that part is still cut, and says so); more parts than the cap allows (the files
left out are named); a diff under the cap (one call, the report as before); a part that failed.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "inspect" / "scripts"))
import premerge  # noqa: E402

QS = list(premerge.QUESTIONS)


def section(name: str, size: int) -> str:
    return f"diff --git a/{name} b/{name}\n--- a/{name}\n+++ b/{name}\n@@ -1 +1 @@\n" + "+" + "x" * size + "\n"


def recorder(by_part=None, default=0.1):
    """A fake decision service: answers each request, records the text it was sent. `by_part`: {part number: {q: p}}."""
    sent = []

    def post(url, body, headers):
        sent.append(body["state"])
        k = len(sent)
        p = {q: default for q in QS}
        p.update((by_part or {}).get(k, {}))
        return {"answers": {q: {"type": "noul", "noul": v} for q, v in p.items() if v is not None}, "usage": {"cost": 0.0001}}
    return post, sent


def test_three_files_too_big_together_are_read_in_three_parts_none_cut():
    diff = "".join(section(f"f{i}.py", 25_000) for i in range(3))
    post, sent = recorder()
    r = premerge.check(diff, "t", post=post)
    out = premerge.report(r)
    assert len(sent) == 3 and not any("[diff cut here]" in s for s in sent)
    assert all(s.count("diff --git ") == 1 for s in sent), "whole files, one per part here"
    assert "read in 3 parts" in out and "cut at 40k" not in out and r["meta"]["answered"] == 4


def test_a_yes_in_one_part_is_flagged_and_names_the_part():
    diff = "".join(section(f"f{i}.py", 25_000) for i in range(3))
    post, _ = recorder({2: {"cache-key": 0.8}})
    r = premerge.check(diff, "t", post=post)
    assert [f["id"] for f in r["flagged"]] == ["cache-key"] and r["flagged"][0]["parts"] == [2]
    assert "part 2 of 3" in premerge.report(r)


def test_an_answer_missing_in_one_part_is_not_a_no():
    diff = "".join(section(f"f{i}.py", 25_000) for i in range(2))
    post, _ = recorder({2: {"untrusted-input": None}})
    r = premerge.check(diff, "t", post=post)
    out = premerge.report(r)
    assert "untrusted-input" in r["meta"]["missing"] and "INCOMPLETE" in out and "3 of 4 answered" in out


def test_one_file_over_the_cap_is_its_own_part_and_still_says_cut():
    diff = section("small.py", 1_000) + section("huge.py", premerge.CAP + 5_000)
    post, sent = recorder()
    r = premerge.check(diff, "t", post=post)
    out = premerge.report(r)
    assert len(sent) == 2 and sum("[diff cut here]" in s for s in sent) == 1
    assert "the diff was cut at 40k characters" in out and "huge.py" in out


def test_files_past_the_part_cap_are_named_as_not_read():
    diff = "".join(section(f"f{i}.py", 30_000) for i in range(premerge.MAX_PARTS + 2))
    post, sent = recorder()
    r = premerge.check(diff, "t", post=post)
    out = premerge.report(r)
    assert len(sent) == premerge.MAX_PARTS
    left = [f"f{i}.py" for i in range(premerge.MAX_PARTS, premerge.MAX_PARTS + 2)]
    assert r["meta"]["not_read"] == left and "INCOMPLETE" in out and all(n in out for n in left)


def test_control_a_diff_under_the_cap_is_one_call_and_reads_as_before():
    diff = section("a.py", 1_000)
    post, sent = recorder()
    r = premerge.check(diff, "t", post=post)
    out = premerge.report(r)
    assert len(sent) == 1 and "parts" not in out and out.startswith("premerge: 4 of 4 answered, 0 yes")


def test_a_failed_part_leaves_every_question_unchecked_for_it():
    diff = "".join(section(f"f{i}.py", 25_000) for i in range(2))
    calls = []

    def post(url, body, headers):
        calls.append(1)
        if len(calls) == 2:
            raise OSError("network down")
        return {"answers": {q: {"type": "noul", "noul": 0.1} for q in QS}}
    r = premerge.check(diff, "t", post=post)
    out = premerge.report(r)
    assert r["meta"]["missing"] == QS and "INCOMPLETE" in out and "part 2" in out and "Nothing to look at" not in out
