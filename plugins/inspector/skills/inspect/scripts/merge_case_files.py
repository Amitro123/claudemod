#!/usr/bin/env python3
"""Merge several investigators' case files into one, with the header counts recomputed. Stdlib only.

    python merge_case_files.py a.md b.md [c.md ...] --out case-file.md [--leads-out leads.json]

Each input follows references/case-file.md. The merged file keeps its sections and their order:

- the title and the date come from the first file; the units read and the fixes (corrected count) describe the collector's run,
  so every file must agree (exit 2 otherwise); every file must end with the same `Investigated through <sha>`;
- `cases worked in depth` is recomputed: the number of distinct case cards (`CASE <unit>: ...` lines) of the merged Cases section;
  `from titles only` is the largest value any file states (they describe the same run; a difference is a warning);
- Verdict, pattern board, hotspots, recommendations, checks and "Not investigated" keep each file's text under `Investigator <k>`
  (an identical line or paragraph that several files share is written once);
- Cases: the cards of all files, a card that two files share word for word once;
- Open leads: the fenced ```json blocks are merged with merge_cards.py's rules (exact duplicates merged, possible duplicates
  flagged, ` [lead N]` suffixes, an `id` on every lead), the table is written again from the merged leads, and the merged block
  follows it. `--leads-out` also writes the merged array for `plan.py --phase verify`.

Nothing is read but the files named; nothing is executed. Exit 0 ok, 1 not saved, 2 invalid input (nothing is written).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import leadsio  # noqa: E402
import merge_cards  # noqa: E402

SECTIONS = ("Verdict", "The brief", "The pattern board", "Hotspots", "Cases", "Open leads", "Recommendations", "Not investigated")
HEADER_RE = re.compile(r"^(?P<date>.+?) · (?P<units>\d+) units read · (?P<fixes>\d+) fixes(?P<fixnote>[^·]*)· (?P<worked>\d+) cases worked in depth"
                       r" · (?P<titles>\d+) from titles only\s*$")
THROUGH_RE = re.compile(r"^Investigated through (\S+)\s*$", re.M)
CARD_RE = re.compile(r"^CASE\s+[^\n]*$", re.M)
JSON_BLOCK_RE = re.compile(r"```json\s*\n(.*?)\n```", re.S)
TABLE_HEAD = ("| # | Level | Where | What breaks | Impact (its own level) | Breaks (promise or sibling of) | Class | Seam | "
              "The change it needs | Test that proves it |")


class Invalid(Exception):
    pass


def split_sections(text: str, name: str) -> dict:
    """{title, header, sections: {name: body}, through}. Raises Invalid naming what the file lacks."""
    lines = text.lstrip("﻿").splitlines()
    if not lines or not lines[0].startswith("# Case file"):
        raise Invalid(f"{name}: no `# Case file: ...` title on the first line")
    header = next((ln for ln in lines[1:6] if ln.strip()), "")
    m = HEADER_RE.match(header)
    if not m:
        raise Invalid(f"{name}: no header line `<date> · <U> units read · <F> fixes ... · <W> cases worked in depth · <I> from titles only`")
    through = THROUGH_RE.findall(text)
    if not through:
        raise Invalid(f"{name}: no final `Investigated through <sha>` line")
    sections: dict[str, str] = {}
    current = None
    for ln in lines:
        h = re.match(r"^## (.+?)\s*$", ln)
        if h:
            current = h.group(1)
            sections[current] = ""
        elif current is not None:
            sections[current] += ln + "\n"
    sections = {k: THROUGH_RE.sub("", v).strip("\n") for k, v in sections.items()}
    return {"title": lines[0], "header": m.groupdict(), "sections": sections, "through": through[-1]}


def cards_of(body: str) -> list[str]:
    """The case cards of a Cases section: a card starts at a `CASE ...` line and runs to the next one or to a heading."""
    marks = [m.start() for m in CARD_RE.finditer(body)]
    cards = []
    for i, start in enumerate(marks):
        end = marks[i + 1] if i + 1 < len(marks) else len(body)
        cards.append(body[start:end].strip("\n"))
    return cards


def card_key(card: str) -> str:
    return " ".join(card.split())


def leads_of_file(body: str, name: str) -> list[dict]:
    blocks = JSON_BLOCK_RE.findall(body)
    out: list[dict] = []
    for b in blocks:
        try:
            data = json.loads(b)
        except ValueError as e:
            raise Invalid(f"{name}: a fenced json block in Open leads is not valid JSON ({e})")
        if isinstance(data, dict):
            data = [data]
        if not isinstance(data, list):
            raise Invalid(f"{name}: a fenced json block in Open leads is not an array of leads")
        try:
            leadsio.validate_leads(data, name)
        except leadsio.LeadsError as e:
            raise Invalid(str(e))
        out += data
    return out


def cell(v: object, cap: int = 160) -> str:
    text = " ".join(str(v if v is not None else "").split())
    if isinstance(v, dict):
        text = " ".join(f"{k}: {x}" for k, x in v.items())
    return text.replace("|", "\\|")[:cap]


def table_of(leads: list[dict]) -> str:
    rows = [TABLE_HEAD, "|" + "---|" * 10]
    for lead in leads:
        flag = " [needs-host-check]" if leadsio.flag_set(lead.get("needs_host_check")) else ""
        rows.append("| " + " | ".join([cell(lead.get("id")), cell(lead.get("level")) + flag, cell(lead.get("where")), cell(lead.get("what")),
                                       cell(lead.get("impact")), cell(lead.get("breaks")), cell(lead.get("class")), cell(lead.get("seam")),
                                       cell(lead.get("change")), cell(lead.get("test"))]) + " |")
    return "\n".join(rows)


def shared_once(parts: list[str]) -> list[str]:
    """Per investigator, the paragraphs not already written for an earlier one (word for word)."""
    seen: set[str] = set()
    out = []
    for p in parts:
        keep = []
        for para in re.split(r"\n\s*\n", p.strip("\n")):
            key = card_key(para)
            if key and key not in seen:
                seen.add(key)
                keep.append(para)
        out.append("\n\n".join(keep))
    return out


def merge(texts: list[tuple[str, str]]) -> tuple[str, list[dict], list[str]]:
    """(merged case file, merged leads, warnings). Raises Invalid."""
    files = [split_sections(t, n) for n, t in texts]
    first = files[0]
    warnings = []
    for name, f in zip((n for n, _ in texts), files):
        for key in ("units", "fixes"):
            if f["header"][key] != first["header"][key]:
                raise Invalid(f"{name}: states {f['header'][key]} {key} against {first['header'][key]} in {texts[0][0]}: "
                              "they describe the collector's one run, so the files are not of the same run")
        if f["through"] != first["through"]:
            raise Invalid(f"{name}: ends `Investigated through {f['through']}`, not {first['through']}: the files are not of the same ref")
    titles = [int(f["header"]["titles"]) for f in files]
    if len(set(titles)) > 1:
        warnings.append(f"`from titles only` differs between the files ({', '.join(map(str, titles))}); the largest is written")

    cards, seen = [], set()
    for f in files:
        for c in cards_of(f["sections"].get("Cases", "")):
            if card_key(c) not in seen:
                seen.add(card_key(c))
                cards.append(c)
    heads = [CARD_RE.match(c).group(0) for c in cards]
    if len(set(h.split("[")[0].strip() for h in heads)) != len(heads):
        warnings.append("two different cards name the same case; both are kept (one may be an earlier draft of the other)")

    raw: list[dict] = []
    for k, (name, _) in enumerate(texts, 1):
        for lead in leads_of_file(files[k - 1]["sections"].get("Open leads", ""), name):
            raw.append({**lead, "found_by": f"investigator-{k}"})
    final, _, possible = merge_cards.dedupe(raw)
    leadsio.assign_ids(final)
    if possible:
        warnings.append(f"{len(possible)} possible duplicate lead pair(s) kept as two leads (`possible_duplicate_of`); a person decides")

    h = first["header"]
    out = [first["title"], "", f"{h['date']} · {h['units']} units read · {h['fixes']} fixes{h['fixnote']}· {len(cards)} cases worked in depth"
           f" · {max(titles)} from titles only", ""]
    for sec in SECTIONS:
        bodies = [f["sections"].get(sec, "") for f in files]
        out += [f"## {sec}", ""]
        if sec == "Cases":
            out += ["\n\n".join(cards) if cards else "none"]
        elif sec == "Open leads":
            out += [table_of(final) if final else "none", ""]
            if final:
                out += ["```json", json.dumps(final, ensure_ascii=False, indent=2), "```"]
        elif sec == "The brief":
            out += [bodies[0].strip("\n") or "none"]
        else:
            per = shared_once(bodies)
            parts = [f"**Investigator {k}**\n\n{b}" for k, b in enumerate(per, 1) if b.strip() and b.strip().lower() != "none"]
            out += ["\n\n".join(parts) if parts else "none"]
        out.append("")
    out += [f"Investigated through {first['through']}", ""]
    return "\n".join(out), final, warnings


def main(argv=None) -> int:
    leadsio.utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", help="the investigators' case files (two or more)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--leads-out", help="also write the merged leads array here")
    a = ap.parse_args(argv)
    if len(a.files) < 2:
        print("merge_case_files.py: give two or more case files", file=sys.stderr)
        return 2
    texts = []
    for p in a.files:
        try:
            with open(p, encoding="utf-8-sig") as f:
                texts.append((p, f.read()))
        except OSError as e:
            print(f"merge_case_files.py: cannot read {p} ({e})", file=sys.stderr)
            return 2
    try:
        merged, leads, warnings = merge(texts)
    except Invalid as e:
        print(f"merge_case_files.py: {e}", file=sys.stderr)
        return 2
    from evidence import write                  # temp file + os.replace: a failed run never leaves a truncated file
    try:
        write(a.out, merged)
        if a.leads_out:
            write(a.leads_out, json.dumps(leads, ensure_ascii=False, indent=2))
    except OSError as e:
        print(f"merge_case_files.py: not saved ({e})", file=sys.stderr)
        return 1
    for w in warnings:
        print(f"merge_case_files.py: warning: {w}", file=sys.stderr)
    print(f"merged {len(texts)} case files: {len(cards_of(merged))} cases, {len(leads)} open leads")
    return 0


if __name__ == "__main__":
    sys.exit(main())
