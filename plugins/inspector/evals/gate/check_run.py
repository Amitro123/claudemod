#!/usr/bin/env python3
"""Check the artifacts of a finished run against a profile. Stdlib only, read-only on the run folder.

    python check_run.py RUN_FOLDER [--profile profile.json] [--override file.json] [--expect 1,2,3] [--report out.json]

Reads profile.json (default: next to this script) and checks every invariant it lists. It imports nothing
from the plugin: file names, fields and log formats come from the profile. Prints one JSON report on
stdout: {"run", "profile", "ok", "invariants": [{"id", "status": pass|fail|skipped, "evidence"}]}.
`--override` deep-merges a JSON object onto the profile (use it when a run folder names files differently).
When `<run>/plan/expect.json` exists (written by the plugin's plan.py) it replaces the command line: the reader ids,
the sweeper files and the verifier verdict files come from it, and the extra invariant `plan.phases` fails when a
planned phase left its outputs missing or invalid (the model skipped the phase), or when no verify phase was planned.
`--report` writes the same JSON elsewhere; a path inside the run folder is refused (exit 2).
`--skip-reason ID=WHY` records why an invariant may be skipped; with `--release`, a skipped invariant without one
fails the check (the release checklist runs it this way, so "a skip needs a written reason" is enforced, not prose).
Exit 0 all invariants pass or are skipped (with --release: skipped with a reason), 1 at least one fails, 2 invalid input (no run folder, unreadable
or invalid profile or override, unknown invariant id, bad --report path).
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from collections import Counter

CHECKS: dict = {}
LEAD_SUFFIX = re.compile(r" \[lead \d+\]$")


class Invalid(Exception):
    pass


def _bad_const(name):
    raise ValueError(f"non-standard JSON constant {name}")


def load_json(path: str):
    with open(path, encoding="utf-8-sig") as f:
        return json.loads(f.read(), parse_constant=_bad_const)


def deep_merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def dig(obj, dotted: str):
    if dotted == "$":
        return obj
    for part in dotted.split("."):
        if not isinstance(obj, dict):
            return None
        obj = obj.get(part)
    return obj


def read_text(path: str):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


class Run:
    """Everything read from the run folder, once. Problems are recorded, never raised."""

    def __init__(self, folder: str, prof: dict, expect: list[str] | None, plan: dict | None = None):
        self.folder, self.p, self.plan = folder, prof, plan
        self.F = prof.get("fields", {})
        self.expect = expect
        self.paths: dict[str, list[str]] = {}
        self.missing: list[str] = []
        self.invalid: list[str] = []
        self.data: dict[str, object] = {}
        self.ids: list[str] = []
        self._discover()

    def f(self, key: str) -> str:
        return self.F.get(key, key)

    def _glob(self, pattern: str) -> list[str]:
        return sorted(glob.glob(os.path.join(self.folder, *pattern.split("/"))))

    def _discover(self) -> None:
        for name, a in self.p["artifacts"].items():
            pat = a["path"]
            if a.get("per_id"):
                found = self._glob(pat.replace("{id}", "*"))
                found_ids = [self._id_of(pat, x) for x in found]
                ids = self.expect if self.expect else found_ids
                self.ids = list(ids)
                self.paths[name] = [os.path.join(self.folder, *pat.replace("{id}", i).split("/")) for i in ids]
                for i, pth in zip(ids, self.paths[name]):
                    if not os.path.isfile(pth):
                        self.missing.append(pat.replace("{id}", i))
            elif isinstance(a.get("files"), list):
                self.paths[name] = [os.path.join(self.folder, *f.split("/")) for f in a["files"]]
                for f, pth in zip(a["files"], self.paths[name]):
                    if not os.path.isfile(pth):
                        self.missing.append(f)
            else:
                self.paths[name] = self._glob(pat)
                if not self.paths[name]:
                    if a.get("required"):
                        self.missing.append(pat)
                    elif a.get("min", 0) > 0:
                        self.missing.append(f"{pat} (at least {a['min']})")
                elif len(self.paths[name]) < a.get("min", 0):
                    self.missing.append(f"{pat} (found {len(self.paths[name])}, need {a['min']})")
        for name, a in self.p["artifacts"].items():
            for pth in self.paths[name]:
                if not os.path.isfile(pth):
                    continue
                rel = os.path.relpath(pth, self.folder).replace("\\", "/")
                kind = a.get("kind", "json")
                if kind == "text":
                    t = read_text(pth)
                    if t is None:
                        self.invalid.append(f"{rel}: unreadable text")
                    else:
                        self.data[rel] = t
                    continue
                try:
                    d = load_json(pth)
                except (OSError, ValueError) as exc:
                    self.invalid.append(f"{rel}: {str(exc)[:80]}")
                    continue
                if kind == "json-array" and not isinstance(d, list):
                    self.invalid.append(f"{rel}: expected an array")
                    continue
                if kind == "json" and not isinstance(d, (dict, list)):
                    self.invalid.append(f"{rel}: expected an object or array")
                    continue
                self.data[rel] = d

    @staticmethod
    def _id_of(pattern: str, path: str) -> str:
        pre, post = pattern.split("{id}")
        base = os.path.basename(path)
        return base[len(os.path.basename(pre)):len(base) - len(post)] if post else base

    def rel(self, pth: str) -> str:
        return os.path.relpath(pth, self.folder).replace("\\", "/")

    def items(self, name: str):
        """[(relative file, parsed)] for the readable files of an artifact."""
        out = []
        for pth in self.paths.get(name, []):
            r = self.rel(pth)
            if r in self.data:
                out.append((r, self.data[r]))
        return out

    def leads_of(self, name: str, rel: str, d) -> list:
        at = self.p["artifacts"][name].get("leads_at", "$")
        items = d if isinstance(d, list) else [d]
        out = []
        for it in items:
            v = dig(it, at) if at != "$" else it
            if at == "$":
                out.append(it)
            elif isinstance(v, list):
                out += v
        return out

    def input_leads(self):
        """{file: [lead objects]} for every lead input (artifacts with leads_at)."""
        res = {}
        for name, a in self.p["artifacts"].items():
            if "leads_at" not in a:
                continue
            for rel, d in self.items(name):
                res[rel] = [x for x in self.leads_of(name, rel, d) if isinstance(x, dict)]
        return res

    def one(self, name: str):
        its = self.items(name)
        return its[0] if its else (None, None)

    def where(self, lead: dict) -> str:
        return str(lead.get(self.f("where")))


def check(cid):
    def deco(fn):
        CHECKS[cid] = fn
        return fn
    return deco


def res(status: str, evidence: str):
    return status, evidence


def short(xs, n=5):
    xs = list(xs)
    return ", ".join(map(str, xs[:n])) + (f" (+{len(xs) - n} more)" if len(xs) > n else "")


def log_counts(r: Run):
    """(raw, merges) from the dedupe log per the profile, or None."""
    rel, text = r.one("dedupe_log")
    if text is None:
        return None
    cfg = r.p.get("dedupe_log", {})
    m = re.search(cfg.get("raw_count", r"^- raw: (\d+)\s*$"), text, re.M)
    if not m:
        return None
    heading, none = cfg.get("merges_heading", "## Merges"), cfg.get("none_marker", "- none")
    merges, inside = 0, False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.strip() == heading
        elif inside and line.startswith("- ") and line.strip() != none:
            merges += 1
    return int(m.group(1)), merges


@check("artifacts.present")
def _present(r: Run):
    if r.expect is None and not r.p.get("expect_ids") and not r.ids and r.p["artifacts"].get("cards", {}).get("required"):
        return res("fail", "no cards found and no expected ids given")
    if r.missing:
        return res("fail", "missing: " + short(r.missing, 12))
    return res("pass", f"{sum(len(v) for v in r.paths.values())} files found; {len(r.ids)} reader ids")


@check("artifacts.valid_json")
def _valid(r: Run):
    if r.invalid:
        return res("fail", "invalid: " + short(r.invalid, 12))
    return res("pass", f"{len(r.data)} files parsed")


@check("inputs.match_log_raw")
def _inputs(r: Run):
    """Silent-drop detector: every lead of every input file must be in the raw count of the dedupe log and in leads.json."""
    ins = r.input_leads()
    lc = log_counts(r)
    lrel, leads = r.one("leads")
    if not ins or lc is None or leads is None:
        return res("skipped", "needs input files, a dedupe log with a raw count and leads.json")
    total = sum(len(v) for v in ins.values())
    # supply: leads.json winners plus the losers recorded in merged_from
    supply = Counter(LEAD_SUFFIX.sub("", r.where(x)) for x in leads if isinstance(x, dict))  # merge_cards suffixes shared wheres
    for x in leads:
        if isinstance(x, dict) and isinstance(x.get(r.f("merged_from")), list):
            supply.update(str(w) for w in x[r.f("merged_from")])
    lost: dict[str, int] = {}
    for rel, items in ins.items():
        for x in items:
            w = r.where(x)
            if supply[w] > 0:
                supply[w] -= 1
            else:
                lost[rel] = lost.get(rel, 0) + 1
    problems = []
    if total != lc[0]:
        problems.append(f"inputs hold {total} leads ({', '.join(f'{k}: {len(v)}' for k, v in ins.items())}) but the dedupe log says raw {lc[0]}")
    if lost:
        problems.append("leads missing from " + lrel + ": " + ", ".join(f"{k} ({n} of {len(ins[k])})" for k, n in lost.items()))
    if problems:
        return res("fail", "; ".join(problems))
    return res("pass", f"{total} input leads in {len(ins)} files equal raw {lc[0]}")


@check("leads.source")
def _source(r: Run):
    ins = r.input_leads()
    lrel, leads = r.one("leads")
    if leads is None or not ins:
        return res("skipped", "needs leads.json and input files")
    known = {r.where(x) for items in ins.values() for x in items}
    ok_by = set(r.ids) | {i for i in r.ids} | {"sweeper"}
    fb = r.f("found_by")
    bad = []
    for x in leads:
        if not isinstance(x, dict):
            bad.append("non-object lead")
            continue
        origin = {LEAD_SUFFIX.sub("", r.where(x))} | {str(w) for w in (x.get(r.f("merged_from")) or [])}
        by = str(x.get(fb))
        if not (origin & known) or (fb in x and by not in ok_by):
            bad.append(r.where(x))
    if bad:
        return res("fail", f"{len(bad)} of {len(leads)} leads without a source in the inputs: " + short(bad))
    return res("pass", f"{len(leads)} leads, each traced to a card or sweep file")


@check("leads.count")
def _count(r: Run):
    ins = r.input_leads()
    lc = log_counts(r)
    lrel, leads = r.one("leads")
    if not ins or lc is None or leads is None:
        return res("skipped", "needs input files, a dedupe log with a raw count and leads.json")
    total = sum(len(v) for v in ins.values())
    want = total - lc[1]
    if len(leads) != want:
        return res("fail", f"{lrel} has {len(leads)} leads; inputs {total} minus {lc[1]} exact-duplicate merges in the log = {want}")
    return res("pass", f"{len(leads)} = {total} - {lc[1]}")


class Leads:
    """Which lead a verdict or a merged row names (review of 2026-12-15, I2). A lead's id is its own `id`, else
    `L<position>` (1-based), as the plugin's merge numbers them; the gate keeps its own copy of that rule. A row names
    a lead by its `id` when it has one, else by its exact `where`, else by its `where` without a ` [lead N]` suffix,
    each only when exactly one lead has it. Rows of a legacy run whose suffixed `where` fits several leads stay
    ambiguous: never guessed, checked by count only. In a run whose leads all have ids, a merged row must carry its
    lead's id."""

    def __init__(self, r: Run, leads: list):
        self.r = r
        self.leads = [x for x in leads if isinstance(x, dict)]
        self.ids = [self.own_id(x) or f"L{n}" for n, x in enumerate(leads, 1) if isinstance(x, dict)]
        self.by_id = {i: k for k, i in enumerate(self.ids)}
        self.exact: dict[str, list[int]] = {}
        self.bare: dict[str, list[int]] = {}
        # Every lead numbered by a merge: a row without an id is no legacy row to count, it lost its id.
        self.numbered = bool(self.leads) and all(self.own_id(x) for x in self.leads)
        for k, x in enumerate(self.leads):
            self.exact.setdefault(r.where(x), []).append(k)
            self.bare.setdefault(self.base(x), []).append(k)

    def own_id(self, x: dict) -> str:
        v = x.get(self.r.f("id"))
        return v.strip() if isinstance(v, str) else ""

    def base(self, x: dict) -> str:
        return LEAD_SUFFIX.sub("", self.r.where(x))

    def resolve(self, x: dict, strict: bool = False) -> tuple[str, int | None, str]:
        """("ok", lead, "") | ("ambiguous", None, base where) | ("unknown", None, why). `strict` (a merged row, which the
        merge copies from its lead): a row with an `id` must keep that lead's `where`. A verdict may name its lead by `id`
        with another `where`, as merge_verdicts.py accepts, unless that `where` is another lead's."""
        i = self.own_id(x)
        if i:
            if i not in self.by_id:
                return "unknown", None, f"id {i} names no lead"
            k = self.by_id[i]
            if strict and self.base(x) != self.base(self.leads[k]):
                return "unknown", None, f"id {i} names the lead at {self.r.where(self.leads[k])}, but the row's where is {self.r.where(x)}"
            other = self.exact.get(self.r.where(x)) or self.bare.get(self.base(x)) or []
            if self.base(x) != self.base(self.leads[k]) and other and k not in other:
                return "unknown", None, f"id {i} names the lead at {self.r.where(self.leads[k])}, its where {self.r.where(x)} another lead"
            return "ok", k, ""
        if strict and self.numbered:
            return "unknown", None, f"{self.r.where(x)} has no id, and every lead has one (merge_verdicts.py copies it)"
        for table, key in ((self.exact, self.r.where(x)), (self.bare, self.base(x))):
            at = table.get(key, [])
            if len(at) == 1:
                return "ok", at[0], ""
            if len(at) > 1 and table is self.bare:
                return "ambiguous", None, key
        return "unknown", None, f"{self.r.where(x)} is absent from leads"


def norm_verdict(v: object) -> str:
    return " ".join(str(v or "").split()).upper()


def verdicts_by_lead(r: Run, L: Leads) -> tuple[dict[int, str], list[str], list[str]]:
    """({lead: verdict}, orphans, conflicts) from every verdict file."""
    got: dict[int, str] = {}
    orphans, conflicts = [], []
    for rel, d in r.items("verdicts"):
        for v in d:
            if not isinstance(v, dict):
                continue
            how, k, why = L.resolve(v)
            if how == "unknown":
                orphans.append(f"{rel}:{why}")
            elif how == "ok":
                val = norm_verdict(v.get(r.f("verdict")))
                if k in got and got[k] != val:
                    conflicts.append(f"{L.ids[k]} ({got[k]} vs {val})")
                got[k] = val
    return got, orphans, conflicts


@check("verdicts.no_orphans")
def _orph(r: Run):
    lrel, leads = r.one("leads")
    vs = r.items("verdicts")
    if leads is None:
        return res("skipped", "needs leads.json")
    if not vs:
        return res("skipped", "no verdict files")
    # a verdict names its lead by `id` first; one with no `id` by `where`, with or without the ` [lead N]` suffix
    _, orphans, conflicts = verdicts_by_lead(r, Leads(r, leads))
    n = sum(len(d) for _, d in vs)
    if orphans or conflicts:
        return res("fail", "; ".join(([f"{len(orphans)} verdicts name no lead: " + short(orphans)] if orphans else [])
                                     + ([f"{len(conflicts)} leads have two different verdicts: " + short(conflicts)] if conflicts else [])))
    return res("pass", f"{n} verdicts in {len(vs)} files all match a lead")


def unverified(r: Run, merged: list) -> list[str]:
    vf = r.f("verdict")
    vals = {v.lower() for v in r.p.get("unverified_values", ["unverified"])}
    return [r.where(x) for x in merged if isinstance(x, dict) and str(x.get(vf) or "unverified").lower() in vals]


@check("verdicts.coverage")
def _cov(r: Run):
    mrel, merged = r.one("merged")
    if merged is None:
        return res("skipped", "needs merged.json")
    un = unverified(r, merged)
    if not un:
        return res("pass", f"all {len(merged)} leads have a verdict")
    hrel, text = r.one("handoff")
    if text is None:
        return res("fail", f"{len(un)} leads have no verdict and there is no handoff to carry a banner")
    first = next((line for line in text.splitlines() if line.strip()), "")
    m = re.search(r.p.get("handoff", {}).get("banner", r"^UNVERIFIED: (\d+) of (\d+)"), first)
    if not m:
        return res("fail", f"{len(un)} of {len(merged)} leads have no verdict and the handoff's first line is not the UNVERIFIED banner")
    if int(m.group(1)) != len(un):
        return res("fail", f"banner says {m.group(1)} unverified, merged.json has {len(un)}")
    return res("pass", f"{len(un)} unverified leads and the handoff banner says {m.group(1)}")


@check("merged.matches_leads")
def _merged(r: Run):
    lrel, leads = r.one("leads")
    mrel, merged = r.one("merged")
    if leads is None or merged is None:
        return res("skipped", "needs leads.json and merged.json")
    # merge_verdicts.py refuses two leads with one `where` and tells the user to add a suffix; the run then
    # carries ` [lead N]` on the disambiguated wheres. Compare on the base `where`, but the suffixes must be unique.
    suffixed = [r.where(x) for x in merged if isinstance(x, dict) and LEAD_SUFFIX.search(r.where(x))]
    dup_suffix = sorted(w for w, n in Counter(suffixed).items() if n > 1)
    # Each merged row is bound to its lead (by id, else by where), and to that lead's own verdict: a count per
    # `where` let two leads at one where swap verdicts, a row repeat, or a NOT REAL of one lead excuse the drop
    # of another (review of 2026-12-15, I2).
    L = Leads(r, leads)
    dropped = {norm_verdict(v) for v in r.p.get("dropped_verdicts", [])}
    unver = {norm_verdict(v) for v in r.p.get("unverified_values", ["unverified"])}
    allowed = {norm_verdict(v) for v in r.p.get("verdict_values", ["REAL", "REAL-LOW", "NOT REAL", "UNVERIFIABLE"])}
    given, _, _ = verdicts_by_lead(r, L)
    vf = r.f("verdict")
    rows: dict[int, int] = Counter()
    extra, mismatch, bad_value, ambiguous = [], [], [], Counter()
    for x in merged:
        if not isinstance(x, dict):
            continue
        how, k, why = L.resolve(x, strict=True)
        if how == "unknown":
            extra.append(why)
            continue
        if how == "ambiguous":
            ambiguous[why] += 1
            continue
        rows[k] += 1
        val = norm_verdict(x.get(vf) or "unverified")
        if val not in allowed | unver:
            bad_value.append(f"{L.ids[k]}: {val or '(empty)'}")
        elif k in given and val != given[k]:
            mismatch.append(f"{L.ids[k]} ({r.where(x)}): merged {val}, verdict {given[k]}")
        elif k not in given and val not in unver:
            mismatch.append(f"{L.ids[k]} ({r.where(x)}): merged {val}, no verdict for it")
    repeated = [f"{L.ids[k]} x{n}" for k, n in rows.items() if n > 1]
    # A legacy run's ambiguous rows: at most as many as the leads of that where not bound by another row.
    over = [f"{w} ({n} rows)" for w, n in ambiguous.items() if n + sum(rows[k] for k in L.bare.get(w, [])) > len(L.bare.get(w, []))]
    free = {w: n for w, n in ambiguous.items()}
    gone = []
    for k in range(len(L.leads)):
        if rows[k]:
            continue
        w = L.base(L.leads[k])
        if free.get(w):
            free[w] -= 1
            continue
        if given.get(k) not in dropped:
            gone.append(f"{L.ids[k]} ({r.where(L.leads[k])})")
    problems = []
    if dup_suffix:
        problems.append(f"{len(dup_suffix)} suffixed wheres repeat in merged.json: " + short(dup_suffix))
    if extra:
        problems.append(f"{len(extra)} merged leads not in leads.json: " + short(extra))
    if repeated or over:
        problems.append(f"{len(repeated) + len(over)} leads appear more than once in merged.json: " + short(repeated + over))
    if gone:
        problems.append(f"{len(gone)} leads missing from merged.json without a dropped verdict: " + short(gone))
    if bad_value:
        problems.append(f"{len(bad_value)} merged verdicts outside the allowed values: " + short(bad_value))
    if mismatch:
        problems.append(f"{len(mismatch)} merged verdicts differ from their lead's verdict: " + short(mismatch))
    if problems:
        return res("fail", "; ".join(problems))
    return res("pass", f"merged {sum(rows.values()) + sum(ambiguous.values())} leads from {len(L.leads)}, each with its own verdict")


@check("handoff.counts")
def _handoff(r: Run):
    mrel, merged = r.one("merged")
    hrel, text = r.one("handoff")
    if merged is None or text is None:
        return res("skipped", "needs merged.json and the handoff")
    rows, after_sep = 0, False
    rej = r.p.get("handoff", {}).get("rejected_prefix", "- `")
    rejected = 0
    for line in text.splitlines():
        if re.match(r"^\|[\s\-:|]+\|\s*$", line):
            after_sep = True
        elif after_sep and line.startswith("|"):
            rows += 1
        elif line.startswith(rej):
            rejected += 1
    placeholder = rows == 1 and re.search(r"no leads", text)
    shown = 0 if placeholder else rows
    if shown + rejected != len(merged):
        return res("fail", f"handoff shows {shown} rows + {rejected} rejected entries; merged.json has {len(merged)} leads")
    return res("pass", f"{shown} rows + {rejected} rejected = {len(merged)}")


def safe_rel(f) -> bool:
    return isinstance(f, str) and bool(f) and not os.path.isabs(f) and ".." not in f.replace("\\", "/").split("/")


def load_plan(folder: str):
    """The parsed `plan/expect.json`, or None when the run has no plan. Raises Invalid for an unreadable or malformed plan."""
    path = os.path.join(folder, "plan", "expect.json")
    if not os.path.isfile(path):
        return None
    try:
        d = load_json(path)
    except (OSError, ValueError) as exc:
        raise Invalid(f"plan/expect.json unreadable: {exc}")
    if not isinstance(d, dict) or d.get("plan_version") != 1 or d.get("mode") not in ("none", "single", "parallel"):
        raise Invalid("plan/expect.json: needs plan_version 1 and a mode (none, single, parallel)")
    for key in ("reader_ids", "sweeper_files", "phases", "verifier_chunks"):
        if not isinstance(d.get(key), list):
            raise Invalid(f"plan/expect.json: `{key}` must be a list")
    for ph in d["phases"]:
        if not (isinstance(ph, dict) and isinstance(ph.get("name"), str) and isinstance(ph.get("min_agents"), int)
                and isinstance(ph.get("outputs"), list) and all(safe_rel(o) for o in ph["outputs"])):
            raise Invalid("plan/expect.json: every phase needs a name, an integer min_agents and relative `outputs`")
    if not all(isinstance(x, str) and re.fullmatch(r"[\w.\-]+", x) for x in d["reader_ids"]):
        raise Invalid("plan/expect.json: reader ids must be plain names")
    if not all(safe_rel(f) for f in d["sweeper_files"]) or not all(
            isinstance(c, dict) and safe_rel(c.get("verdicts")) for c in d["verifier_chunks"]):
        raise Invalid("plan/expect.json: file names must be relative and stay in the run folder")
    return d


def apply_plan(prof: dict, plan: dict) -> list[str] | None:
    """Make the profile follow the plan; returns the expected reader ids (None when there are no readers)."""
    arts = prof["artifacts"]
    if plan["mode"] == "parallel":
        if "sweeps" in arts:
            arts["sweeps"] = {**arts["sweeps"], "files": list(plan["sweeper_files"])}
        if "verdicts" in arts:
            arts["verdicts"] = {**arts["verdicts"], "files": [c["verdicts"] for c in plan["verifier_chunks"]]}
    else:
        for k in ("cards", "sweeps", "dedupe_log"):
            arts.pop(k, None)
        if "verdicts" in arts:
            arts["verdicts"] = {**arts["verdicts"], "files": [c["verdicts"] for c in plan["verifier_chunks"]]}
    if "plan.phases" not in prof["invariants"]:
        prof["invariants"] = [*prof["invariants"], "plan.phases"]
    return list(plan["reader_ids"]) if plan["mode"] == "parallel" else None


@check("plan.phases")
def _phases(r: Run):
    plan = r.plan
    if plan is None:
        return res("skipped", "the run has no plan/expect.json")
    if plan["mode"] == "none":
        return res("pass", "the plan had no case to work")
    names = [ph["name"] for ph in plan["phases"]]
    problems = []
    if "verify" not in names:
        problems.append("no verify phase was planned (plan.py --phase verify was not run): verification is required")
    for ph in plan["phases"]:
        absent, broken, stubs = [], [], []
        for o in ph["outputs"]:
            pth = os.path.join(r.folder, *o.split("/"))
            if not os.path.isfile(pth):
                absent.append(o)
            elif o.endswith(".json"):
                try:
                    data = load_json(pth)
                    if not isinstance(data, (dict, list)):
                        broken.append(o)
                    elif o.startswith("cards/") and isinstance(data, dict) and data.get("status") == "in-progress":
                        stubs.append(o)
                except (OSError, ValueError):
                    broken.append(o)
            elif os.path.getsize(pth) == 0:
                broken.append(o)
        if absent:
            problems.append(f"phase {ph['name']!r} skipped or unfinished: missing {short(absent, 8)} (planned {ph['min_agents']} agents)")
        if broken:
            problems.append(f"phase {ph['name']!r}: invalid or empty {short(broken, 8)}")
        if stubs:
            problems.append(f"phase {ph['name']!r} unfinished: stub cards (the reader stopped) {short(stubs, 8)}; "
                            "resume them (plan.py --status) or report the run as partial")
    if problems:
        return res("fail", "; ".join(problems))
    n = sum(ph["min_agents"] for ph in plan["phases"])
    return res("pass", f"{len(plan['phases'])} phases ({', '.join(names)}), {n} planned agents, every planned output present and valid")


def validate_profile(p) -> None:
    if not isinstance(p, dict) or not isinstance(p.get("artifacts"), dict) or not isinstance(p.get("invariants"), list):
        raise Invalid("profile needs an `artifacts` object and an `invariants` list")
    for k, a in p["artifacts"].items():
        if not isinstance(a, dict) or not isinstance(a.get("path"), str):
            raise Invalid(f"artifact {k!r} needs a string `path`")
    for cid in p["invariants"]:
        if cid not in CHECKS:
            raise Invalid(f"unknown invariant id {cid!r}; known: {', '.join(sorted(CHECKS))}")


def inside(path: str, folder: str) -> bool:
    a, b = os.path.realpath(path), os.path.realpath(folder)
    return a == b or a.startswith(b + os.sep)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run")
    ap.add_argument("--profile", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "profile.json"))
    ap.add_argument("--override")
    ap.add_argument("--expect")
    ap.add_argument("--report")
    ap.add_argument("--skip-reason", action="append", default=[], metavar="ID=WHY",
                    help="why invariant ID may be skipped in this run; recorded in the report (repeatable)")
    ap.add_argument("--release", action="store_true",
                    help="release mode: a skipped invariant without --skip-reason fails the check (exit 1)")
    a = ap.parse_args(argv)
    try:
        if not os.path.isdir(a.run):
            raise Invalid(f"{a.run}: not a folder")
        if a.report and inside(a.report, a.run):
            raise Invalid("--report must not be inside the run folder")
        try:
            prof = load_json(a.profile)
            if a.override:
                ov = load_json(a.override)
                if not isinstance(ov, dict):
                    raise Invalid("override must be a JSON object")
                prof = deep_merge(prof, ov)
        except (OSError, ValueError) as exc:
            raise Invalid(f"profile or override unreadable: {exc}")
        validate_profile(prof)
        reasons: dict[str, str] = {}
        for item in a.skip_reason:
            cid, sep, why = item.partition("=")
            cid, why = cid.strip(), why.strip()
            if not sep or not why:
                raise Invalid(f"--skip-reason {item!r}: use ID=WHY with a non-empty reason")
            if cid not in CHECKS:
                raise Invalid(f"--skip-reason {cid!r}: unknown invariant id")
            reasons[cid] = why
        plan = load_plan(a.run)
        planned = apply_plan(prof, plan) if plan else None
        expect = None
        raw = a.expect if a.expect is not None else prof.get("expect_ids")
        if isinstance(raw, list):
            raw = ",".join(map(str, raw))
        if raw:
            expect = [x.strip() for x in str(raw).split(",") if x.strip()]
            if len(set(expect)) != len(expect):
                raise Invalid("expected ids must be distinct")
        if plan and plan["mode"] == "parallel":
            expect = planned  # the plan, not the command line, says which readers were started
        for bad_re in (prof.get("dedupe_log", {}).get("raw_count"), prof.get("handoff", {}).get("banner")):
            if bad_re:
                try:
                    re.compile(bad_re)
                except re.error as exc:
                    raise Invalid(f"bad regex in profile: {exc}")
    except Invalid as exc:
        print(f"check_run.py: {exc}", file=sys.stderr)
        return 2
    run = Run(a.run, prof, expect, plan)
    out = []
    for cid in prof["invariants"]:
        status, ev = CHECKS[cid](run)
        item = {"id": cid, "status": status, "evidence": ev}
        if status == "skipped" and cid in reasons:
            item["skip_reason"] = reasons[cid]
        out.append(item)
    unexplained = [x["id"] for x in out if x["status"] == "skipped" and "skip_reason" not in x]
    report = {"run": os.path.abspath(a.run), "profile": prof.get("name", ""),
              "ok": not any(x["status"] == "fail" for x in out) and not (a.release and unexplained),
              "release": a.release, "unexplained_skips": unexplained, "invariants": out}
    text = json.dumps(report, indent=2, ensure_ascii=False)
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
