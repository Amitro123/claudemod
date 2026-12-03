"""Digest a finished agent run so a skill can be written from what it actually did.

    python trace.py --latest [--cwd DIR]        # the newest Claude Code session of this project
    python trace.py PATH [--format text|jsonl|claude-jsonl]
    python trace.py --find [--cwd DIR]          # list transcripts it can read, newest first
    options: --json (machine output) --out FILE --no-mask --steps N (default 80)

Prints: the task, the steps (repeats collapsed), each failure and the call that came after it, things tried 3+
times, calls that were blocked or denied, the skills and sub-agents used, and the final answer. Emails, GUIDs,
tokens, session links and user names in paths are masked unless --no-mask: the digest goes into a skill.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import transcript as T  # noqa: E402

# "classifier gave no verdict": the host's safety check couldn't judge the call, the host not deciding, not a failed
# command (retro of 2026-12-01, R6: 8 such calls were counted as failures only).
BLOCK_RE = re.compile(r"\b(blocked|denied|not allowed|permission|refused|rejected by|requires approval|classifier gave no verdict)\b", re.I)
# A call the host reported as done is a refusal only when its first line says so where a refusal is written: at its
# end (`cat: /x: Permission denied`, `... (publickey).`, git's `returned error: 403`) or at its start after an optional
# `program: ` prefix (`request blocked: ...`, `HTTP 403: ...`, `Permission to o/r.git denied ...`, Claude Code's
# "Permission for this action was denied"). The bare words turn up anywhere in ordinary output (2026-11-25: GitHub's
# `mergeable_state: blocked`; a grep quoting these phrases; a file `forbidden_words.py`; review of #205).
REFUSAL_END_RE = re.compile(r"(?i)(?:permission denied|operation not permitted|access denied|returned error: 40[13])"
                            r"(?: \([^)\n]*\))?\.?\s*$")
REFUSAL_START_RE = re.compile(r"(?i)^\s*(?:[\w.@/-]+:\s+)?(?:request blocked|permission for this action was denied|"
                              r"permission to \S+ denied|access denied|(?:HTTP(?:/[\d.]+)? )?403(?::| forbidden\b)|"
                              r"forbidden\s*$)")


EXIT_LINE_RE = re.compile(r"\AExit code \d+[ \t]*\r?\n")


def said(c: T.Call, width: int = 200) -> str:
    """The first line of what the host answered, after a failed Bash result's leading `Exit code N` line."""
    text = EXIT_LINE_RE.sub("", c.result or "", count=1)
    return first_line(text, width) if text.strip() else ""


def refused(c: T.Call) -> bool:
    """The host refused this call: a failed call on BLOCK_RE's words, a call reported done only on a refusal where one
    is written (REFUSAL_START_RE, REFUSAL_END_RE). A
    text transcript has no exit status (`ok` is None): BLOCK_RE's words are all there is to go on."""
    # Claude Code opens a failed Bash result with an `Exit code N` line; the refusal, if any, is the line after it.
    head = said(c, 400)
    if not head:
        return False
    if c.ok:
        return bool(REFUSAL_START_RE.match(head) or REFUSAL_END_RE.search(head))
    return bool(BLOCK_RE.search(head))


# A command's own output showing that it failed, for a call whose exit status said it did not (`pytest | tail` exits 0
# whatever pytest printed). Anchored at a line start so source text that merely mentions a traceback is not a hit;
# applied to a shell tool's result only, never to a Read or Grep of a file. Shapes seen in real output: pytest's summary
# and short-summary lines and its `E   XError` line, a Python traceback and its last line, npm, go test, tsc.
SHELL_TOOLS = ("Bash", "Shell", "PowerShell", "run_terminal_cmd")
OUTPUT_FAIL_RE = re.compile(
    r"^(?:Traceback \(most recent call last\):|FAILED \S+|ERROR \S+::|E {2,}[\w.]*(?:Error|Exception)\b|"
    r"[A-Z][\w.]*(?:Error|Exception): |npm ERR!|--- FAIL: |.*\berror TS\d+:|[=_ ]*[1-9]\d* (?:failed|errors?)\b)", re.M)


def output_failure(c: T.Call) -> str:
    """The lines of a shell call's result that show a failure, when its exit status did not. Empty if none."""
    if c.tool not in SHELL_TOOLS or c.ok is not True or not c.result:
        return ""
    hits = [ln.strip() for ln in c.result.splitlines() if OUTPUT_FAIL_RE.match(ln)]
    if len(hits) > 3:
        hits = hits[:2] + hits[-1:]       # the first two and the summary line, which comes last
    return " / ".join(h[:160] for h in hits)[:400]


# A look at something is not an attempt at it: `sed -n 1,40p a.py` twelve times is reading twelve ranges.
READ_ONLY = {"sed", "grep", "rg", "cat", "head", "tail", "ls", "find", "wc", "less", "file", "stat", "diff", "tree", "echo", "pwd"}
READ_ONLY_GIT = {"diff", "log", "show", "status", "blame", "ls-files", "ls-tree", "rev-parse", "grep", "branch", "remote", "config", "cat-file"}


def reading(call: T.Call) -> bool:
    if call.tool not in SHELL_TOOLS:
        return False
    toks = norm(str(call.input.get("command", ""))).split()
    if not toks:
        return False
    if toks[0] == "git":
        rest = [t for t in toks[1:] if not t.startswith("-") and t != "-C"]
        return bool(rest) and rest[0] in READ_ONLY_GIT
    return toks[0] in READ_ONLY


def norm(cmd: str) -> str:
    c = " ".join(cmd.split())
    c = re.sub(r"^cd \S+ (&&|;) ", "", c)
    return c


def key(call: T.Call) -> str:
    if call.tool in ("Bash", "Shell", "PowerShell", "run_terminal_cmd"):
        toks = norm(str(call.input.get("command", ""))).split()
        return f"{call.tool}:{' '.join(toks[:2])}"
    return f"{call.tool}:{call.brief(60)}"


def first_line(s: str, width: int = 200) -> str:
    for ln in s.splitlines():
        if ln.strip():
            ln = ln.strip()
            return ln if len(ln) <= width else ln[: width - 1] + "…"
    return ""


def digest(sess: T.Session, steps: int = 80) -> dict:
    calls = sess.calls
    errors = [i for i, c in enumerate(calls) if c.ok is False]
    failures = []
    for i in errors:
        c = calls[i]
        nxt = calls[i + 1] if i + 1 < len(calls) else None
        failures.append({"step": i + 1, "tool": c.tool, "call": c.brief(), "error": first_line(c.result),
                         "next": nxt.brief() if nxt else None, "next_ok": nxt.ok if nxt else None,
                         "same_kind_next": bool(nxt and key(nxt) == key(c))})
    shown = 0
    for i, c in enumerate(calls):
        said_failed = output_failure(c)
        if said_failed:
            shown += 1
            nxt = calls[i + 1] if i + 1 < len(calls) else None
            failures.append({"step": i + 1, "tool": c.tool, "call": c.brief(), "error": said_failed, "kind": "output",
                             "next": nxt.brief() if nxt else None, "next_ok": nxt.ok if nxt else None,
                             "same_kind_next": bool(nxt and key(nxt) == key(c))})
    failures.sort(key=lambda f: f["step"])
    if sess.format == "text":
        for i, c in enumerate(calls):
            hits = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n", c.result) if T.PROBLEM_RE.search(s)]
            if hits:
                nxt = calls[i + 1] if i + 1 < len(calls) else None
                failures.append({"step": i + 1, "tool": c.tool, "call": c.brief(), "error": " / ".join(hits)[:400],
                                 "next": nxt.brief() if nxt else None, "next_ok": None, "same_kind_next": False})
    exact = Counter((c.tool, norm(c.brief(400))) for c in calls)
    kinds = Counter(key(c) for c in calls if not reading(c))
    repeats = [{"what": k, "times": n} for k, n in kinds.most_common() if n >= 3]
    loops = [{"call": f"{t}: {b}", "times": n} for (t, b), n in exact.items() if n >= 2]
    blocked = [{"step": i + 1, "call": c.brief(), "said": said(c)}
               for i, c in enumerate(calls) if refused(c)]
    collapsed, last = [], None
    for i, c in enumerate(calls):
        k = (c.tool, norm(c.brief(400)))
        if collapsed and k == last:
            collapsed[-1]["times"] += 1
            collapsed[-1]["ok"] = c.ok
            continue
        collapsed.append({"step": i + 1, "tool": c.tool, "call": c.brief(), "ok": c.ok, "times": 1,
                          "observed": first_line(c.result, 240) if sess.format == "text" else None})
        last = k
    skills = sorted({str(c.input.get("skill") or c.input.get("name")) for c in calls if c.tool == "Skill"})
    agents = [{"type": a.subagent_type, "description": a.description, "work_calls": len(a.work_calls),
               "reported_tool_uses": a.reported_tool_uses, "status": a.status} for a in sess.agents]
    by_tool = Counter(c.tool for c in calls)
    task = sess.prompts[0] if sess.prompts else ""
    final = sess.texts[-1] if sess.texts else ""
    cut = [name for name, hit in (("steps", len(collapsed) > steps), ("task", len(task) > 3000), ("final answer", len(final) > 4000),
                                  ("later prompts", any(len(p) > 400 for p in sess.prompts[1:]))) if hit]
    text_run = sess.format == "text"
    return {
        "provenance": T.provenance(),
        "coverage": {"steps_shown": min(steps, len(collapsed)), "steps_total": len(collapsed),
                     "agent_transcripts_found": sum(1 for a in sess.agents if a.calls), "agents_launched": len(sess.agents),
                     "skipped_lines": sess.skipped_lines, "truncated": cut},
        # exact: counted from the transcript; approx: read from wording or from a transcript without paired results
        "labels": {"calls": "approx" if text_run else "exact", "failed": "approx" if text_run else "exact",
                   "prompts": "approx" if text_run else "exact", "tried_3_plus": "approx", "same_call_repeats": "exact",
                   "blocked": "approx", "minutes": "exact", "output_failures": "approx"},
        "transcript": sess.path, "format": sess.format, "notes": sess.notes,
        "stats": {"calls": len(calls), "errors": len(errors), "output_failures": shown, "prompts": len(sess.prompts),
                  "seconds": T.seconds_between(sess.start, sess.end), "by_tool": dict(by_tool.most_common())},
        "task": task,
        "followups": sess.prompts[1:],
        "steps": collapsed[:steps], "steps_omitted": max(0, len(collapsed) - steps),
        "failures": failures, "repeats": repeats, "exact_repeats": loops, "blocked": blocked,
        "skills": skills, "agents": agents,
        "final": final,
    }


def mark(ok) -> str:
    return {True: "ok", False: "FAILED", None: "?"}[ok]


def coverage_line(c: dict) -> str:
    cut = ", ".join(c["truncated"])
    return (f"coverage: steps {c['steps_shown']} of {c['steps_total']}; sub-agent transcripts {c['agent_transcripts_found']} of "
            f"{c['agents_launched']}; skipped lines: {c['skipped_lines']}; truncated: " + (f"yes ({cut})" if cut else "no"))


def render(d: dict) -> str:
    s = d["stats"]
    lb = d["labels"]
    out = [f"# Trace digest: {Path(d['transcript']).name}", "", d["provenance"], coverage_line(d["coverage"]), "",
           f"format {d['format']}; {s['calls']} calls ({lb['calls']}), {s['errors']} failed ({lb['failed']})"
           + (f", {s['output_failures']} whose output shows a failure ({lb['output_failures']}: the call exited 0)" if s["output_failures"] else "")
           + f"; "
           f"{s['prompts']} user prompts ({lb['prompts']})"
           + (f"; {s['seconds'] / 60:.0f} min" if s.get("seconds") else "")
           + "; by tool: " + ", ".join(f"{k} {v}" for k, v in s["by_tool"].items())]
    out += [f"note: {n}" for n in d["notes"]]
    out += ["", "## Task", "", d["task"][:3000] or "(none found)"]
    if d["followups"]:
        out += ["", "## Later prompts", ""] + [f"- {p[:400]}" for p in d["followups"]]
    out += ["", "## Steps", ""]
    for st in d["steps"]:
        times = f" ×{st['times']}" if st["times"] > 1 else ""
        out.append(f"{st['step']}. [{st['tool']}] {st['call']} ({mark(st['ok'])}){times}")
        if st.get("observed"):
            out.append(f"   after: {st['observed']}")
    if d["steps_omitted"]:
        out.append(f"... {d['steps_omitted']} more steps (--steps to raise)")
    out += ["", "## Failures and what came next", ""]
    out += [f"- step {f['step']} [{f['tool']}] {f['call']}"
            + ("\n  output shows a failure (approx; the call exited 0)" if f.get("kind") == "output" else "")
            + f"\n  error: {f['error'] or '(no text)'}\n  next: {f['next'] or '(end)'}"
            + (f" ({mark(f['next_ok'])})" if f["next"] else "") for f in d["failures"]] or ["(none)"]
    out += ["", "## Tried 3+ times (same tool and first words; approx)", "", "(reading commands such as sed, grep, cat and git diff are not counted: a new range or file is not a retry)", ""]
    out += [f"- {r['what']}: {r['times']}" for r in d["repeats"]] or ["(none)"]
    if d["exact_repeats"]:
        out += ["", "## The exact same call more than once (exact)", ""] + [f"- {r['call']}: {r['times']}" for r in d["exact_repeats"]]
    out += ["", "## Blocked or denied (approx: read from refusal wording)", ""]
    out += [f"- step {b['step']}: {b['call']} -> {b['said']}" for b in d["blocked"]] or ["(none)"]
    out += ["", "## Skills and sub-agents", "", "skills: " + (", ".join(d["skills"]) or "none")]
    out += [f"- {a['type']}: {a['description']} ({a['work_calls']} calls"
            + (f", reported {a['reported_tool_uses']}" if a["reported_tool_uses"] is not None else "") + ")" for a in d["agents"]]
    out += ["", "## Final answer", "", d["final"][:4000] or "(none)"]
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", nargs="?")
    ap.add_argument("--latest", action="store_true")
    ap.add_argument("--find", action="store_true")
    ap.add_argument("--cwd", default=".")
    ap.add_argument("--everywhere", action="store_true", help="look in every project's transcripts, not only this folder's")
    ap.add_argument("--format", choices=["text", "jsonl", "claude-jsonl"])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--no-mask", action="store_true")
    ap.add_argument("--steps", type=int, default=80)
    a = ap.parse_args(argv)
    if a.find:
        for f in T.candidates(a.cwd, everywhere=a.everywhere)[:20]:
            print(f)
            for part in T.partial_copies(f):
                print(f"  partial copy of the same session: {part}")
        return 0
    path = a.path
    if a.latest or not path:
        found = T.candidates(a.cwd, everywhere=a.everywhere)
        if not found:
            print("No transcript found. Pass its path (a Cursor export or a pasted chat saved as .md works).", file=sys.stderr)
            return 2
        path = str(found[0])
    d = digest(T.load(path, a.format), a.steps)
    # The listing keeps a session's largest copy, assuming it holds the others' steps (seen on one real pair, not
    # documented); every digest names the other copies, so a reader can check the steps they hold.
    for part in T.partial_copies(Path(path)):
        d["notes"].append(f"another copy of this session, which may hold steps this one lacks: {part}")
    if a.json:  # masked value by value, so the JSON stays JSON
        text = json.dumps(d if a.no_mask else T.mask_data(d), ensure_ascii=False, indent=2)
    else:
        text = render(d) if a.no_mask else T.mask(render(d))
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"Saved: {a.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
