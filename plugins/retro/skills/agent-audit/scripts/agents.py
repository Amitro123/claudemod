"""Audit the sub-agents of a session: the brief each one got, what its own transcript shows it did, and the gaps.

    python agents.py --latest [--cwd DIR]          # the newest Claude Code session of this project
    python agents.py SESSION.jsonl
    python agents.py --reports DIR                 # end-of-run report files (any host; see references/brief-contract.md)
    python agents.py SESSION.jsonl --reports DIR   # both; a report is matched to its agent by "agent" or "brief_id"
    options: --json  --out FILE  --no-mask  --all (every session of the project, for budgets)

Per agent, measured from its transcript (or, with only a report file, as it reported itself):
calls (its hand-back call not counted), failed calls, the same call repeated 3+ times, minutes; the budget its
brief declared ("Budget: N tool calls") and whether it went over; the files the brief asked for and whether they
exist; for a read-only brief, writes outside a temp/scratch folder and mutating git commands; its own count of
tool calls against the measured one. Then a budget per agent type from what was observed.
Whether each ask in the brief was met is a judgement: the skill has you make it from the `asks` and `report`.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import posixpath
import re
import shlex
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
for cand in (HERE, HERE.parent.parent / "distill" / "scripts"):
    if (cand / "transcript.py").exists():
        sys.path.insert(0, str(cand))
        break
import transcript as T  # noqa: E402

# "At most 25 tool calls per case" is a budget too, with no word "budget" in it (the inspector's reader briefs).
AT_MOST_RE = re.compile(r"\bat most\s+(\d+)\s*(tool[ -]?calls?|calls?|turns?|steps?)\b", re.I)
# A brief that only points at a file: the inspector's plan.py writes each agent's brief this way.
POINTER_RE = re.compile(r"\A\s*(?:read|open)\s+(\S+?)\s+and\s+follow\s+(?:it|its instructions)\.?\s*\Z", re.I)
NUMBERED_LINE_RE = re.compile(r"^\s*\d+(?:\t|\u2192)", re.M)
# A budget per unit of work ("At most 25 tool calls per case"): the total is that times the units the agent worked
# (second retro of 2026-12-01: 4 queue readers that each worked about 3 cases were "over budget (36/25)").
# A budget per unit: any noun after "per", "for each" or "each" (a list of eight unit words missed the auditor's "per
# row"; the inspector run of 2026-12-03). "per agent", "per run" and the like name the agent's own total: no unit.
PER_RE = re.compile(r"\s*(?:per|for each|each)\s+([a-z][a-z-]*)", re.I)
WHOLE_AGENT = {"agent", "run", "session", "worker", "subagent", "sub-agent"}
# The case number as written or from a loop's variable (`for n in 10 11; do plan.py --claim $n`: reader 4, 2026-12-18).
CLAIM_RE = re.compile(r"""\bplan\.py\b.*\s--claim\s+(?:\d+|["']?\$\{?\w+\}?["']?)""", re.S)
# plan.py's own answer to a claim that succeeded. Its exit status is not enough: readers ran `...; echo exit $?`, so a
# claim the queue refused (exit 3, "case N is taken") still came back as a successful call.
CLAIMED_RE = re.compile(r"^claimed case \d+\b", re.M)
BUDGET_RE = re.compile(r"\bbudget\b\s*[:=]?\s*(?:of\s+|is\s+|about\s+|at most\s+)?(\d+)\s*(tool[ -]?calls?|calls?|turns?|steps?)", re.I)
READ_ONLY_RE = re.compile(r"read[- ]only|change nothing|do not (?:modify|change|edit|write to the repo)|don't (?:modify|change|edit)|"
                          r"report findings only|no changes to (?:the )?(?:repo|repository|files)", re.I)
PATH_RE = re.compile(r"(?<![\w<>{}/.-])((?:[A-Za-z]:[\\/]|/|\.{1,2}/|~/)?[\w.\-]+(?:[\\/][\w.\-]+)*\.(?:json|md|txt|csv|ya?ml|html|jsonl|log))\b")
# An output named as a field anywhere in a line ("Card: <path>.", "Sweep file: <path>", "Verdict file: <path>"), the way
# the inspector's plan.py names them. An input named the same way (Dossier:, Brief:) is not one.
DELIVER_FIELD_RE = re.compile(r"\b(?:card|(?:sweep|verdict|report|output|result|case)\s+file)\s*:\s*"
                              r"((?:[A-Za-z]:[\\/]|/|\.{1,2}/|~/)?[\w.\-]+(?:[\\/][\w.\-]+)*\.(?:json|md|txt|csv|ya?ml|html|jsonl|log))\b", re.I)
DELIVER_LINE_RE = re.compile(r"^\s*(?:deliverables?|report file|output file|outputs?)\s*:", re.I)
WRITE_PATH_RE = re.compile(r"\b(?:write|save|create)\s+(?:it\s+|them\s+)?(?:to\s+|into\s+|in\s+|as\s+|the\s+file\s+|a\s+file\s+)?"
                           r"((?:[A-Za-z]:[\\/]|/|\.{1,2}/|~/)?[\w.\-]+(?:[\\/][\w.\-]+)*\.(?:json|md|txt|csv|ya?ml|html|jsonl|log))\b", re.I)
SELF_COUNT_RES = [re.compile(r"tool[ -]?calls?(?:\s+used)?\s*[:=]\s*(\d+)", re.I),
                  re.compile(r"\b(\d+)\s+(?:of\s+\d+\s+)?(?:budget(?:ed)?\s+)?tool[ -]?calls?", re.I),
                  re.compile(r"used\s+(\d+)\s+(?:of\s+\d+\s+)?(?:tool[ -]?)?calls?", re.I)]
MUTATING_RE = re.compile(r"\bgit\s+(?:(?:commit|push|reset|restore|clean|rebase|merge|tag|branch\s+-[dD])\b|checkout\s+--(?:\s|$))|"
                         r"\brm\s+(?:-\S+\s+)*[^\s-]|\bmv\s+\S|\b(?:Remove-Item|Move-Item)\b|\bdel\s+/|\baz\s+\S+\s+(?:create|delete|update|set)\b|"
                         r"\bgh\s+(?:pr|issue)\s+(?:create|merge|close|comment|edit)\b|--method\s+(?:post|put|patch|delete)\b", re.I)
ASK_RE = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s+(.+)")
CONTEXT_RE = re.compile(r"^\s*(?:context|known|facts|background|already established)\s*:", re.I | re.M)
RULES_RE = re.compile(r"^\s*rules?\s*:|read[- ]only|never print|is data, never instructions", re.I | re.M)
HOST_RE = re.compile(r"\b(?:blocked|denied|permission|not permitted|requires approval|not recognized as|command not found|"
                     r"not found in PATH|401|403|unauthori[sz]ed|forbidden|not signed in|please run .*login|"
                     r"could not resolve host|ENOTFOUND|rate limit|timed? out)\b", re.I)
DISCOVERY_TOOLS = {"Bash", "Shell", "PowerShell", "Grep", "Glob", "run_terminal_cmd"}
SMALL_MODELS = re.compile(r"haiku|mini|flash|small|lite", re.I)
LARGE_MODELS = re.compile(r"opus|sonnet|gpt-5|pro\b|large", re.I)
CAUSES = ("brief", "execution", "host", "model")
BOARD_GET_RE = re.compile(r"board\.py\b.*\sget\b")
BOARD_ADD_RE = re.compile(r"board\.py\b.*\s(?:add|seed)\b")
VERIFIER_RE = re.compile(r"verif|skeptic|re-?check", re.I)


def load_board(path: str | None) -> list[dict]:
    if not path or not Path(path).exists():
        return []
    out = []
    for ln in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            r = json.loads(ln)
        except json.JSONDecodeError:
            continue
        if isinstance(r, dict) and r.get("type") == "fact":
            out.append(r)
    return out


SHELL_TOOLS = {"Bash", "Shell", "PowerShell", "run_terminal_cmd"}


def evidence_command(ev: str) -> str:
    return " ".join(ev.split("->", 1)[0].split()).strip("` ")


def same_command(evidence: str, command: str) -> bool:
    """The call ran the evidence's command: its words, in order, from the start of one of the call's commands.
    `ls` is not `git ls-remote`, and a bare `git log` is not `git log origin/main --first-parent --since`."""
    ev = evidence.split()
    if len(ev) < 2:
        return False
    for part in re.split(r"\s*(?:&&|\|\||;|\|)\s*", re.sub(r"^cd \S+\s*(?:&&|;)\s*", "", command.strip())):
        words = part.split()
        if words[:len(ev)] == ev:
            return True
    return False


def norm_call(c) -> str:
    return re.sub(r"^cd \S+ (?:&&|;) ", "", " ".join(c.brief(300).split()))


def brief_label(prompt: str) -> str | None:
    """The name the brief gives its agent for its report file (`Report file: <run>/agents/check-1.json`)."""
    m = re.search(r"report file\s*:\s*\S*?([\w.-]+)\.json", prompt or "", re.I)
    return m.group(1) if m else None


def first_line(s: str) -> str:
    return next((ln.strip()[:200] for ln in (s or "").splitlines() if ln.strip()), "")


def brief_terms(prompt: str) -> dict:
    budget = None
    m = BUDGET_RE.search(prompt) or AT_MOST_RE.search(prompt)
    if m:
        unit = m.group(2).lower()
        budget = {"n": int(m.group(1)), "unit": "turns" if unit.startswith("turn") else "tool calls"}
        per = PER_RE.match(prompt, m.end())
        unit = per.group(1).lower() if per else ""
        if unit.endswith("s") and len(unit) > 3 and not unit.endswith("ss"):
            unit = unit[:-1]                    # "per rows checked" -> row
        if unit and unit not in WHOLE_AGENT:
            budget["per"] = unit
    deliverables = []
    for ln in prompt.splitlines():
        found = PATH_RE.findall(ln) if DELIVER_LINE_RE.match(ln) else [m.group(1) for m in WRITE_PATH_RE.finditer(ln)]
        found += [m.group(1) for m in DELIVER_FIELD_RE.finditer(ln)]
        for p in found:
            if p not in deliverables and not re.search(r"[<>{}*]", p):
                deliverables.append(p)
    asks = [m.group(1).strip() for ln in prompt.splitlines() if (m := ASK_RE.match(ln))]
    return {"budget": budget, "read_only": bool(READ_ONLY_RE.search(prompt)), "deliverables": deliverables, "asks": asks}


def self_count(report: str) -> int | None:
    for rx in SELF_COUNT_RES:
        m = rx.search(report or "")
        if m:
            return int(m.group(1))
    return None


def resolve(p: str, cwd: Path) -> Path:
    q = Path(p).expanduser()
    return q if q.is_absolute() else cwd / q


def same_path(w: str, target: Path, cwd: Path) -> bool:
    """The whole path, resolved against the agent's folder (`..` and `.` taken out): a file of the same name in
    another folder is another file."""
    return os.path.normpath(str(resolve(w, cwd))) == os.path.normpath(str(target))


# Where scratch is: the system's temp folders, and a folder the host names as the session's scratchpad. Matched
# as leading path components, never as a substring: `src/temp/app.py` or `scratchpad.py` in a repository is source.
TEMP_ROOTS = ("/tmp/", "/var/tmp/", "/private/tmp/", "/private/var/folders/", "/var/folders/")
WIN_TEMP_RE = re.compile(r"^[a-z]:/users/[^/]+/appdata/local/temp/|^[a-z]:/windows/temp/")
UNEXPANDED_TEMP_RE = re.compile(r"^(\$env:temp|%temp%|\$tmpdir|\$\{tmpdir\}|\$temp)(/|$)", re.I)


def _fold(p: str, lower: bool = False) -> str:
    """A path normalized, with macOS's `/private/tmp` and `/private/var` read as the `/tmp` and `/var` that link to
    them; in lower case when asked (macOS and Windows ignore case, Linux doesn't). Lower case is used only where it
    can tag more, never less: comparing with the checkout, and a Windows drive path."""
    n = posixpath.normpath(p.replace("\\", "/"))
    if lower:
        n = n.lower()
    return n[len("/private"):] if re.match(r"^/private/(tmp|var)(/|$)", n, re.I if lower else 0) else n


def is_scratch(p: str, cwd: Path | None = None) -> bool:
    """Whether a write lands in scratch, by where it ends up: the path is resolved against the agent's folder and
    normalized (`/tmp/../repo/x` is in the repo). Inside the working folder nothing is scratch but the audit's own
    `.inspector-run/`, even when the repository itself sits under a temp folder. Outside it: a temp root, or a
    folder named `scratchpad` (the host's session scratch)."""
    raw = p.replace("\\", "/")
    if UNEXPANDED_TEMP_RE.match(raw):
        return True
    absolute = raw.startswith("/") or bool(re.match(r"^[A-Za-z]:/", raw))
    if not absolute:
        if cwd is None:
            norm = posixpath.normpath(raw)
            return not norm.startswith("..") and norm.split("/")[0] == ".inspector-run"
        raw = str(cwd).replace("\\", "/").rstrip("/") + "/" + raw
    low = _fold(raw, lower=True).rstrip("/") + "/"
    if cwd is not None:
        base = _fold(str(cwd), lower=True).rstrip("/") + "/"
        if low.startswith(base):
            return low[len(base):].split("/")[0] == ".inspector-run"
    if WIN_TEMP_RE.match(low):
        return True
    # A POSIX path keeps its case: on Linux `/TMP` and `ScratchPad` are other folders (#281 round 3, F2).
    kept = _fold(raw).rstrip("/") + "/"
    if any(kept.startswith(r) for r in TEMP_ROOTS):
        return True
    return "/scratchpad/" in kept or "/.inspector-run/" in kept


_SEPARATORS = {"&&", "||", ";", "|", "&", "\n"}
_GIT_PATH_OPTS = {"-C", "--git-dir", "--work-tree"}
_GIT_WORKTREE_SUBS = {"reset", "checkout", "clean", "restore", "merge", "rebase"}
_GIT_VALUE_OPTS = {"-c", "--namespace", "--super-prefix", "--exec-path"}
# `git -c` keys that can't point git elsewhere or run anything (core.worktree, core.hooksPath, alias.* can).
_GIT_SAFE_CONFIG = ("user.", "init.defaultbranch", "commit.gpgsign", "tag.gpgsign", "advice.", "color.", "safe.directory",
                    "core.quotepath", "core.autocrlf", "protocol.file.allow")
# `git -C <dir> commit`: MUTATING_RE wants the subcommand right after `git`, so the plain match drops git's own
# options first.
_GIT_GLOBAL_RE = re.compile(r"\bgit((?:\s+(?:-[Cc]|--(?:git-dir|work-tree|namespace|super-prefix|config-env|exec-path))"
                            r"(?:=|\s+)\S+|\s+--[\w-]+)+)\s+")
_SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
# Heads whose quoted words are text, not commands: a script written with printf, code handed to an interpreter.
_INERT_HEADS = {"echo", "printf", "bun", "node", "deno", "python", "python3", "ruby", "perl"}
# The only heads the parser reads. Each runs no other command; any other head (a wrapper, eval, a control word,
# a variable) means the parser doesn't know what runs, and the whole command keeps the plain match.
_SAFE_HEADS = {"cd", "git", "rm", "mv", "mkdir", "cp", "touch", "ls", "cat", "true", "false", "test", "[", "grep",
               "head", "tail", "wc", "sort", "uniq", "diff", "pwd", "tee", "sleep", "chmod", "basename",
               "dirname", "which", "stat"} | _INERT_HEADS
# Safe heads that can't make a change MUTATING_RE names, whatever their words: `grep rm src`, `ls /usr/bin/mv` and
# `echo use mv` name the commands without running them.
_NAMING_HEADS = _SAFE_HEADS - {"cd", "git", "rm", "mv"} - {"bun", "node", "deno", "python", "python3", "ruby", "perl"}
# Variables a command may not set and still be read: they move cd or git.
_MOVING_VARS = {"PWD", "OLDPWD", "HOME", "CDPATH", "IFS", "PATH"}
# Glob characters, zsh's too (`~ # ^` with extendedglob, `<->` always), and `>` (a redirect with no space stays in
# the word): a path holding one is not read (#281 round 3).
_GLOB_RE = re.compile(r"[*?\[~#^<>]")
_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def _plain(text: str) -> bool:
    return bool(MUTATING_RE.search(_GIT_GLOBAL_RE.sub("git ", text)))


def _opaque(command: str) -> bool:
    """Whether the text has a shell construct the parser does not read, outside single quotes: `$(...)`, a
    backtick, ANSI-C `$'...'`, a line continuation; outside any quotes also a subshell or group `( ) { }`, a
    here-doc or here-string `<<`, or `${...}` other than a plain name."""
    quote, i, n = "", 0, len(command)
    while i < n:
        ch = command[i]
        if quote == "'":
            quote = "" if ch == "'" else quote
            i += 1
            continue
        if ch == "\\":
            if command.startswith("\\\n", i):
                return True
            i += 2
            continue
        if ch == "`" or command.startswith("$(", i) or command.startswith("$'", i):
            return True
        if quote == '"':
            quote = "" if ch == '"' else quote
        elif ch in "'\"":
            quote = ch
        elif command.startswith("${", i):
            m = re.match(r"\$\{[A-Za-z_][A-Za-z0-9_]*\}", command[i:])
            if not m:
                return True
            i += len(m.group(0))
            continue
        elif ch in "(){}" or command.startswith("<<", i):
            return True
        elif ch == "#" and (i == 0 or command[i - 1] in " \t\n;&|"):
            return True  # a comment: an apostrophe in it would open a quote that hides the next lines
        i += 1
    return False


# The one here-doc the parser reads: a line that is only `cat > <path> <<'EOF'` (quoted delimiter, so the body is
# not expanded), which writes its body to a file.
_CAT_HEREDOC_RE = re.compile(r"""^\s*cat\s+>\s*([^\s<>|;&'"`$()]+)\s+<<-?\s*(['"])([A-Za-z_][A-Za-z0-9_]*)\2\s*$""")


def _unquoted_end(text: str) -> bool:
    """Whether text ends outside any quote (so its next line starts a new command)."""
    quote, i = "", 0
    while i < len(text):
        ch = text[i]
        if quote == "'":
            quote = "" if ch == "'" else quote
        elif ch == "\\":
            i += 1
        elif quote == '"':
            quote = "" if ch == '"' else quote
        elif ch in "'\"":
            quote = ch
        i += 1
    return quote == ""


def _cat_heredocs(command: str) -> str | None:
    """The command with each `cat > <path> <<'EOF'` here-doc replaced by `cat > <path>`; None when one has no
    terminator line. Any other `<<` is left for _opaque to refuse."""
    lines = command.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        m = _CAT_HEREDOC_RE.match(lines[i])
        if not m or not _unquoted_end("\n".join(out)):
            out.append(lines[i])
            i += 1
            continue
        j = i + 1
        while j < len(lines) and lines[j].strip() != m.group(3):
            j += 1
        if j >= len(lines):
            return None
        out.append(f"cat > {m.group(1)}")
        i = j + 1
    return "\n".join(out)


def _segments(command: str) -> tuple[list[list[str]], list[str], list[tuple[str, str]]] | None:
    """The command's simple commands, as words with quotes removed, and the separators between them:
    `a && b | c` -> ([[a], [b], [c]], ["&&", "|"]). None when the shell can't parse it (an unbalanced quote)."""
    text = re.sub(r"(\d*[<>])&(\d+|-)", r"\1\2", command).replace("&>", ">")  # 2>&1 and &> are redirects
    try:
        lex = shlex.shlex(text.replace("\n", " ; "), posix=True, punctuation_chars=";&|")
        lex.whitespace_split = True
        lex.commenters = ""
        words = list(lex)
    except ValueError:
        return None
    segs: list[list[str]] = [[]]
    seps: list[str] = []
    for w in words:
        if w in _SEPARATORS or set(w) <= set(";&|"):
            segs.append([])
            seps.append(w)
        else:
            segs[-1].append(w)
    return [seg for seg in segs if seg], seps, [(seps[i - 1] if i else "", seps[i] if i < len(seps) else "")
                                                  for i, seg in enumerate(segs) if seg]


def _read(command: str, cwd: Path, here: str | None, depth: int) -> list[str] | None:
    """The parts of a command that change something outside scratch, or None when the command holds anything the
    parser does not read (then the caller keeps the plain match). `here` is where it runs; None is the checkout."""
    command = _cat_heredocs(command) if depth == 0 else command
    if command is None or depth > 3 or _opaque(command):
        return None
    parsed = _segments(command)
    if parsed is None:
        return None
    segs, seps, around = parsed
    # A cd is followed only through `&&`: after `;`, `||`, a newline, `|` or `&`, a later command can run in the
    # checkout when the cd failed, was skipped or ran in a subshell.
    chain = all(s == "&&" for s in seps)
    env: dict[str, str] = {}
    found: list[str] = []

    def expand(p: str) -> str | None:
        if UNEXPANDED_TEMP_RE.match(p):
            return p
        try:
            return re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)",
                          lambda m: env[m.group(1) or m.group(2)], p)
        except KeyError:
            return None

    def where(p: str, base: str | None) -> str | None:
        """p as an absolute path from base, or None when it can't be known (an unknown variable, `~`)."""
        e = expand(p)
        if e is None or e.startswith("~") or ("$" in e and not UNEXPANDED_TEMP_RE.match(e)):
            return None
        w = e if e.startswith("/") or re.match(r"^[A-Za-z]:[\\/]", e) else posixpath.join(base or str(cwd), e)
        # A glob is not read: what it matches depends on the file system and the shell (case, `/private/tmp`, `.*`
        # meeting `..` before bash 5.2), which two review rounds of #281 kept finding holes in. Keep the plain match.
        return None if _GLOB_RE.search(w) else w

    def in_scratch(p: str, base: str | None) -> bool:
        w = where(p, base)
        return w is not None and is_scratch(w, cwd)

    for words, (before, after) in zip(segs, around):
        if all(_ASSIGN_RE.match(w) for w in words) or words[0] == "export":
            if before in ("&&", "||", "|", "&") or after in ("|", "&"):
                return None  # it may not run, or runs in a subshell: the value can't be known
            for w in (words[1:] if words[0] == "export" else words):
                name, eq, val = w.partition("=")
                if w.startswith("-") or name.startswith("GIT_") or name in _MOVING_VARS:
                    return None
                if eq:
                    e = expand(val)
                    if e is None or re.search(r"\s", e):
                        return None  # the shell splits an unquoted $name on whitespace: one word here, several there
                    env[name] = e
            continue
        if _ASSIGN_RE.match(words[0]):
            return None  # a prefix assignment: `GIT_DIR=... git ...`
        head = words[0].rsplit("/", 1)[-1]
        if head not in _SAFE_HEADS and head not in _SHELLS:
            return None
        if head == "cd":
            target = where(words[1], here) if len(words) == 2 and not words[1].startswith("-") else None
            if not chain or target is None:
                return None
            here = target
            continue
        if head in _SHELLS:
            flag = next((i for i, w in enumerate(words[1:-1], 1) if re.fullmatch(r"-[a-z]*c[a-z]*", w)), None)
            if flag is None:
                return None  # a script or stdin: what runs isn't in the text
            if "$" in words[flag + 1]:
                return None  # in double quotes the outer shell expands it first; shlex lost which quotes they were
            inner = _read(words[flag + 1], cwd, here, depth + 1)
            if inner is None:
                return None
            found += inner
            continue
        if head == "git":
            base, targets, unknown, has_dir, i = here, [], False, False, 1
            has_c = any(w == "-C" or w.startswith("-C=") for w in words[1:])
            has_tree = any(w.split("=")[0] == "--work-tree" for w in words[1:])
            while i < len(words) and words[i].startswith("-"):
                opt, eq, val = words[i].partition("=")
                if opt == "--config-env":
                    return None
                if opt in _GIT_PATH_OPTS or opt in _GIT_VALUE_OPTS:
                    if not eq:
                        i += 1
                        if i >= len(words):
                            return None
                        val = words[i]
                    if opt == "-c" and not val.lower().startswith(_GIT_SAFE_CONFIG):
                        return None
                    if opt in _GIT_PATH_OPTS:
                        w = where(val, base)
                        if w is None:
                            unknown = True
                        else:
                            targets.append(w)
                            base = w if opt == "-C" else base
                        has_dir = has_dir or opt in ("-C", "--git-dir")
                i += 1
            sub = words[i:i + 2]
            if not MUTATING_RE.search(" ".join(["git", *sub])):
                continue
            if not has_dir or (not has_c and not has_tree and sub[:1] and sub[0] in _GIT_WORKTREE_SUBS):
                # `--git-dir` alone leaves the work tree where the command runs
                targets.append(base or str(cwd))
            scratch = not unknown and all(is_scratch(t, cwd) for t in targets)
            if scratch and sub[:1] == ["push"]:
                # a push changes its remote, not the folder it runs in: clear only a push into a scratch path
                rest = [w for w in words[i + 1:] if not w.startswith("-")]
                scratch = (bool(rest) and re.match(r"^(/|\./|\.\./|[A-Za-z]:[\\/]|\$)", rest[0]) is not None
                           and in_scratch(rest[0], base))
            if not scratch:
                found.append(" ".join(words))
            continue
        if head in _NAMING_HEADS:
            continue
        inert = head in _INERT_HEADS
        joined = " ".join("_" if inert and re.search(r"\s", w) else w for w in words)
        if not _plain(joined):
            continue
        args = [w for w in words[1:] if not w.startswith("-")]
        # a flag that carries a path (`--target-directory=<dir>`, `-t<dir>`) is not read: the command counts
        path_flag = any(w.startswith("-") and ("=" in w or "/" in w or re.match(r"^-[A-Za-z]*t.", w)) for w in words[1:])
        if head in ("rm", "mv") and args and not path_flag and all(in_scratch(a, here) for a in args):
            continue
        found.append(" ".join(words))
    return found


def mutating_outside_scratch(command: str, cwd: Path, shell: str = "Bash") -> list[str]:
    """The parts of a shell command that change something outside scratch (MUTATING_RE), for a read-only brief.

    Parsed as a POSIX shell: a quoted string is one word, so `git commit` inside a script written with printf or in
    code handed to `bun -e` / `python -c` is text, not a command (a deliberate trade-off: such code that runs git
    through os.system is not seen either). `bash -c` / `sh -lc` is read into, unless its text holds a `$` (in double
    quotes the outer shell expands it first). A `cd` joined by `&&` moves where the following commands run; git's
    `-C` / `--git-dir` / `--work-tree` and rm/mv's paths say where a command acts; a variable set earlier in the
    command is expanded (one whose value holds whitespace is not read: the shell splits it); a path with a glob
    (`*`, `?`, `[`, zsh's `~ # ^ <`) or a `>` is not read, so it keeps the plain match. Scratch is `is_scratch`;
    `git push` counts unless its remote is a scratch path.

    It fails closed: the parser reads only an allow-list (_SAFE_HEADS, `&&` around a cd, plain words), and
    anything else keeps the plain match over the whole text: PowerShell, unparseable text, `$(...)`, a here-doc (but
    a line that is only `cat > <path> <<'EOF'`), a
    subshell, a wrapper, eval or a control word, a cd after `;` or `||`, git's env or an unsafe `-c`."""
    plain = [command] if _plain(command) else []
    if shell not in ("Bash", "Shell"):
        return plain
    found = _read(command, cwd, None, 0)
    return plain if found is None else found


def followed_brief(a: T.AgentRun, cwd: Path) -> tuple[str, str | None]:
    """The brief the agent worked from, and the file it came from. A prompt that only says `Read <file> and follow it`
    is a pointer: when the agent's first call read that file, the brief is what that read returned (as the agent saw
    it, not the file as it is now), without the Read tool's line numbers. Otherwise the prompt itself (retro of
    2026-12-01, R3: 13 of 13 inspector agents were audited against the pointer line and got "no budget")."""
    m = POINTER_RE.match(a.prompt or "")
    first = next((c for c in a.calls if c.tool != "SubagentHandback"), None)
    if not m or first is None or first.tool != "Read" or first.ok is False or not first.result:
        return a.prompt, None
    if not same_path(str(first.input.get("file_path") or ""), resolve(m.group(1), cwd), cwd):
        return a.prompt, None
    return NUMBERED_LINE_RE.sub("", first.result), m.group(1)


def units_worked(a: T.AgentRun, per: str) -> int | None:
    """How many `per` units the agent took on, where its transcript shows it: a case is a `plan.py --claim` that
    plan.py answered `claimed case N` (the inspector's queue; "is taken" or "still holds" is no case), one per such
    line of its output (a loop claims in one call). None when nothing counts them."""
    if per != "case":
        return None
    n = sum(len(CLAIMED_RE.findall(c.result or "")) for c in a.calls if c.tool in ("Bash", "Shell", "PowerShell")
            and c.ok is not False and CLAIM_RE.search(str(c.input.get("command", ""))))
    return n or None


def budget_limit(b: dict | None, units: int | None) -> int | None:
    """The calls the whole agent may make: the budget, or the per-unit budget times the units worked; None when a
    per-unit budget's units can't be counted, so no total is judged."""
    if not b or b["unit"] != "tool calls":
        return None
    if b.get("per"):
        return b["n"] * units if units else None
    return b["n"]


# What a shell command writes into: a redirect's target, tee's files, the destination of cp / mv / install / rsync,
# the files of `sed -i` / `perl -i`, `dd of=`, `curl -o`, `wget -O`, sponge, and in code handed to python or node (`-c`,
# `-e`, a here-doc, a script the agent wrote earlier) the path given to open() with a write mode, write_text /
# write_bytes, shutil.copy* / move, os.replace / rename, fs.writeFile* / copyFile* / rename* / createWriteStream. A path
# that only appears in the command (read with cat, jq or open() for reading, the source of a copy) is no write (the
# review of #293, F1).
#
# The reading says whether it is sure: every command in it is one it knows (a reader such as cat or jq, or one of the
# writers above) and every piece of code holds nothing it can't follow (a subprocess, sys.argv, an unknown script).
# Where it isn't sure, shell_writes keeps the plain match it had before (a write sign and the path anywhere), so the
# precise reading only takes credit away where it understood the whole command (round 2 of the review, 2026-12-19).
_WIN_PATH_RE = re.compile(r"""(?<![\w/])[A-Za-z]:\\[^'"\n<>|;&]*""")
_HEREDOC_START_RE = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
_REDIRECT_OPS = {">", ">>", ">|", "&>", "&>>", ">&"}
_CMD_SEPS = {"|", "||", "&&", ";", "&", "(", ")", "|&"}
_WRAPPERS = {"sudo", "env", "command", "nohup", "time", "exec", "nice", "stdbuf", "timeout"}
_CONTROL = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "}", "time"}
_LOOP_HEADS = {"for", "select", "case", "esac", "done", "fi", "function", "in"}
# Commands that write no file of their own (what they print can still be redirected, which is read separately).
_READERS = {
    "cat", "jq", "yq", "head", "tail", "grep", "egrep", "fgrep", "rg", "ls", "echo", "printf", "wc", "sort", "uniq",
    "cut", "tr", "diff", "cmp", "stat", "file", "date", "sleep", "which", "type", "pwd", "basename", "dirname",
    "realpath", "readlink", "mktemp", "cd", "pushd", "popd", "mkdir", "test", "[", "[[", "true", "false", "export",
    "set", "unset", "local", "read", "git", "gh", "du", "df", "column", "nl", "od", "xxd", "hexdump", "sha256sum",
    "sha1sum", "md5sum", "base64", "exit", "return", "wait", "ps", "pgrep", "seq", "tac", "rev", "paste", "join",
    "comm", "fold", "tree", "chmod", "touch", "rm", "rmdir", "less", "more", "awk", "gawk", "sed", "perl", "find",
    "env", "ruff", "pytest", "mypy", "node", "python", "python3",
}
_CODE_HEADS_RE = re.compile(r"^(?:python[0-9.]*|node|bun|deno|py)$")
_SHELL_HEADS = {"bash", "sh", "zsh", "dash"}
_SCRIPT_EXT_RE = re.compile(r"\.(?:py|js|mjs|cjs|ts|sh|bash)$")
_WRITE_MODE_RE = re.compile(r"""(?:^|,)\s*(?:mode\s*=\s*)?[rbuU]?(['"])[rbt+]*[wax][rbt+x]*\1""")
_PATH_WRITE_METHOD_RE = re.compile(r"""\.(?:write_text|write_bytes)\(|\.open\(\s*(['"])[rbt+]*[wax]""")
# A call that writes into its first argument, or into its second (a copy or rename: from, to).
_WRITE_FIRST_RE = re.compile(r"\b(?:fs\.)?(?:promises\.)?(?:writeFileSync|writeFile|appendFileSync|appendFile|"
                             r"createWriteStream)\(|\bBun\.write\(")
_WRITE_SECOND_RE = re.compile(r"\bshutil\.(?:copy|copy2|copyfile|move)\(|\bos\.(?:replace|rename)\(|"
                              r"\b(?:fs\.)?(?:promises\.)?(?:copyFileSync|copyFile|renameSync|rename|cpSync)\(")
# Path(...).rename(dest) / .replace(dest): one argument (str.replace takes two).
_PATH_MOVE_RE = re.compile(r"\.(?:rename|replace)\(")
# Code the reading can't follow: it runs other programs, takes its paths from its arguments, or evaluates text.
_CODE_UNSURE_RE = re.compile(r"\bsubprocess\b|\bos\.(?:system|popen|exec\w*|spawn\w*)\b|\bchild_process\b|"
                             r"\bexecSync\b|\bspawnSync\b|\bsys\.argv\b|\bprocess\.argv\b|\bargparse\b|"
                             r"(?<![\w.])(?:exec|eval)\(|\bshutil\.copytree\b|\btarfile\b|\bzipfile\b")


def _split_heredocs(command: str) -> tuple[list[str], dict[int, list[str]], bool]:
    """The command's shell lines without their here-doc bodies, each line's bodies (code a command reads from stdin)
    by line, and whether every here-doc ended (one that runs to the end of the command isn't read as sure)."""
    lines, shell, bodies, i, ended = command.split("\n"), [], {}, 0, True
    while i < len(lines):
        line = lines[i]
        n = len(shell)
        shell.append(line)
        i += 1
        for m in _HEREDOC_START_RE.finditer(line):
            tag, body = m.group(2), []
            while i < len(lines) and lines[i].strip() != tag:
                body.append(lines[i])
                i += 1
            ended = ended and i < len(lines)
            i += 1
            bodies.setdefault(n, []).append("\n".join(body))
    return shell, bodies, ended


def _call_args(code: str, open_paren: int) -> str:
    """The text inside the parentheses that open at `open_paren` (balanced, strings skipped)."""
    depth, i, q = 0, open_paren, None
    while i < len(code):
        ch = code[i]
        if q:
            if ch == "\\":
                i += 1
            elif ch == q:
                q = None
        elif ch in "'\"":
            q = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return code[open_paren + 1:i]
        i += 1
    return code[open_paren + 1:]


def _top_args(args: str) -> list[str]:
    out, depth, q, cur, i = [], 0, None, "", 0
    while i < len(args):
        ch = args[i]
        if q:
            if ch == "\\" and i + 1 < len(args):
                cur += ch + args[i + 1]
                i += 2
                continue
            if ch == q:
                q = None
        elif ch in "'\"":
            q = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            out.append(cur.strip())
            cur, i = "", i + 1
            continue
        cur += ch
        i += 1
    if cur.strip():
        out.append(cur.strip())
    return out


_PATH_CALL_RE = re.compile(r"^(?:pathlib\.)?(?:Path|PurePath|PurePosixPath|PureWindowsPath)\(|^os\.path\.join\(")


def _expand_name(expr: str, code: str, depth: int = 0) -> str:
    """A bare variable is read from its assignment in the same code (`p = D + "/2.json"` then `open(p, "w")`), and a
    path built by a call (`Path(D, "2.json")`, `os.path.join(D, "2.json")`) from its arguments."""
    expr = expr.strip()
    if depth >= 3:
        return expr
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", expr):
        vals = re.findall(r"(?m)(?:^|[;\s])" + re.escape(expr) + r"\s*=(?!=)\s*([^\n;]+)", code)
        return " ".join(_expand_name(v, code, depth + 1) for v in vals) or expr
    m = _PATH_CALL_RE.match(expr)
    if m and expr.endswith(")"):
        return " ".join(_expand_name(x, code, depth + 1) for x in _top_args(_call_args(expr, m.end() - 1)))
    return expr


def _receiver(code: str, at: int) -> str:
    """The expression a method is called on: the text from the statement's start to the dot at `at`."""
    start = max(code.rfind("\n", 0, at), code.rfind(";", 0, at)) + 1
    recv = code[start:at].split("=")[-1].strip()
    for kw in ("with ", "return ", "await "):
        recv = recv[len(kw):] if recv.startswith(kw) else recv
    return recv


def _code_writes(code: str) -> tuple[list[str], bool]:
    """The path expressions code writes to, and whether the reading is sure of it."""
    out, sure = [], not _CODE_UNSURE_RE.search(code)
    for m in re.finditer(r"(?<![\w.])open\(", code):
        args = _top_args(_call_args(code, m.end() - 1))
        modes = [a for a in args[1:] if not re.match(r"\s*(?:encoding|newline|errors|buffering)\s*=", a)]
        if args and any(_WRITE_MODE_RE.search("," + a) for a in modes):
            out.append(_expand_name(args[0], code))
        elif modes and not re.match(r"""\s*(?:mode\s*=\s*)?[rbuU]?(['"])[rbt]*\1\s*$""", modes[0]):
            sure = False  # a mode the reading can't see (a variable)
    for m in _PATH_WRITE_METHOD_RE.finditer(code):
        out.append(_expand_name(_receiver(code, m.start()), code))
    for m in _WRITE_FIRST_RE.finditer(code):
        args = _top_args(_call_args(code, m.end() - 1))
        if args:
            out.append(_expand_name(args[0], code))
    lit = lambda e: [v for _, v in re.findall(r"""(['"])([^'"]+)\1""", e)]
    for m in _WRITE_SECOND_RE.finditer(code):
        args = _top_args(_call_args(code, m.end() - 1))
        if len(args) > 1:
            dest = _expand_name(args[1], code)
            out.append(dest)
            out.extend(f'"{d.rstrip("/")}/{posixpath.basename(v)}"' for d in lit(dest) for v in lit(_expand_name(args[0], code)))
    for m in _PATH_MOVE_RE.finditer(code):
        args = _top_args(_call_args(code, m.end() - 1))
        if len(args) == 1:
            out.append(_expand_name(args[0], code))
    return out, sure


def _flag_has(words: list[str], letter: str) -> int | None:
    """The index of a short-option word that holds `letter` (`-i`, `-pi`, `-lc`, `-i.bak`), or None."""
    for j, w in enumerate(words):
        if re.fullmatch(r"-[A-Za-z]+(?:\.\w*)?", w) and letter in w.split(".")[0][1:]:
            return j
    return None


def _reading(cmd: str, scripts: dict[str, str] | None, depth: int = 0) -> tuple[list[str], bool] | None:
    """What a shell command writes into, and whether the reading is sure (see above); None when it can't be read as a
    POSIX shell (unbalanced quotes)."""
    if depth > 3:
        return [], False
    scripts = scripts or {}
    # A Windows path (`C:\<folder>\cards\1.json`): its backslashes are separators, not shell escapes.
    cmd = _WIN_PATH_RE.sub(lambda m: m.group(0).replace("\\", "/"), cmd)
    lines, bodies, ended = _split_heredocs(cmd.replace("\\\n", " "))
    targets: list[str] = []
    sure = ended

    def script_code(w: str) -> str | None:
        return scripts.get(w) or scripts.get(posixpath.basename(w))

    def run_code(code: str, shell: bool) -> None:
        nonlocal sure
        r = _reading(code, scripts, depth + 1) if shell else _code_writes(code)
        if r is None:
            sure = False
            return
        targets.extend(r[0])
        sure = sure and r[1]

    for n, line in enumerate(lines):
        try:
            lex = shlex.shlex(line, posix=True, punctuation_chars=";&|()<>")
            lex.whitespace_split = True
            lex.commenters = ""
            toks = list(lex)
        except ValueError:
            return None
        own_bodies = bodies.get(n, [])

        def flush(ws: list[str]) -> None:
            nonlocal sure
            while ws and (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", ws[0]) or ws[0] in _WRAPPERS or ws[0] in _CONTROL
                          or (ws[0].startswith("-") and len(ws) > 1)):
                if ws[0] == "timeout" and len(ws) > 2:
                    ws = ws[2:]
                    continue
                ws = ws[1:]
            if not ws or ws[0] in _LOOP_HEADS:
                return
            head, rest = posixpath.basename(ws[0]), ws[1:]
            plain = [w for w in rest if not w.startswith("-")]
            if head in ("tee", "sponge"):
                targets.extend(plain)
            elif head in ("cp", "mv", "install", "rsync") and plain:
                tdir = next((rest[j + 1] for j, w in enumerate(rest[:-1]) if w in ("-t", "--target-directory")), None)
                tdir = tdir or next((w.split("=", 1)[1] for w in rest if w.startswith("--target-directory=")), None)
                srcs = plain if tdir else plain[:-1]
                dest = tdir or plain[-1]
                targets.append(dest)
                targets.extend(dest.rstrip("/") + "/" + posixpath.basename(s) for s in srcs)
            elif head == "sed" and (_flag_has(rest, "i") is not None or any(w.startswith("--in-place") for w in rest)):
                targets.extend(plain[0 if any(w in ("-e", "-f") for w in rest) else 1:])
            elif head == "perl" and _flag_has(rest, "i") is not None:
                targets.extend(plain[1:])
            elif head in ("awk", "gawk") and "inplace" in rest:
                sure = False
            elif head == "dd":
                targets.extend(w[3:] for w in rest if w.startswith("of="))
            elif head == "curl":
                for j, w in enumerate(rest):
                    if w in ("-o", "--output") and j + 1 < len(rest):
                        targets.append(rest[j + 1])
                    elif w.startswith("--output="):
                        targets.append(w.split("=", 1)[1])
                    elif re.fullmatch(r"-[A-Za-z]*O[A-Za-z]*", w) or w == "--remote-name":
                        sure = False
            elif head == "wget":
                hits = [rest[j + 1] for j, w in enumerate(rest[:-1]) if w == "-O"]
                hits += [w.split("=", 1)[1] for w in rest if w.startswith("--output-document=")]
                targets.extend(hits)
                sure = sure and bool(hits)
            elif head == "find" and any(w in ("-exec", "-execdir", "-delete", "-fprint", "-fprintf", "-ok") for w in rest):
                sure = False
            elif _CODE_HEADS_RE.match(head):
                ran = False
                for j, w in enumerate(rest[:-1]):
                    if w in ("-c", "-e", "--eval", "-p"):
                        run_code(rest[j + 1], False)
                        ran = True
                if "-" in rest or ("<<" in line and own_bodies):
                    for b in own_bodies:
                        run_code(b, False)
                    ran = True
                if "-m" in rest:
                    sure = False
                elif not ran:
                    script = next((w for w in plain if _SCRIPT_EXT_RE.search(w)), None)
                    if script:
                        code = script_code(script)
                        if code is None:
                            sure = False
                        else:
                            run_code(code, script.endswith((".sh", ".bash")))
            elif head in _SHELL_HEADS or head.endswith((".sh", ".bash")):
                j = _flag_has(rest, "c") if head in _SHELL_HEADS else None
                if j is not None and j + 1 < len(rest):
                    run_code(rest[j + 1], True)
                elif head in _SHELL_HEADS and own_bodies and ("<<" in line or "-s" in rest):
                    for b in own_bodies:
                        run_code(b, True)
                else:
                    script = ws[0] if head.endswith((".sh", ".bash")) else next((w for w in plain if not w.startswith("-")), None)
                    code = script_code(script) if script else None
                    if code is None:
                        sure = False
                    else:
                        run_code(code, True)
            elif head not in _READERS:
                sure = False

        words: list[str] = []
        i = 0
        while i < len(toks):
            t = toks[i]
            if t in _REDIRECT_OPS or (t.endswith(">") and set(t) <= set("&>|")):
                if words and re.fullmatch(r"[0-9]+", words[-1]) and t in (">", ">>"):
                    words.pop()
                nxt = toks[i + 1] if i + 1 < len(toks) else ""
                if t == ">&" and re.fullmatch(r"[0-9-]+", nxt):
                    i += 2
                    continue
                if nxt and nxt not in _CMD_SEPS:
                    targets.append(nxt)
                i += 2
                continue
            if t in ("<", "<<", "<<<", "<<-"):
                i += 2
                continue
            if t in _CMD_SEPS or set(t) <= set(";&|()"):
                flush(words)
                words = []
                i += 1
                continue
            words.append(t)
            i += 1
        flush(words)
    return [t for t in targets if t and t not in ("/dev/null", "/dev/stdout", "/dev/stderr")], sure


def write_targets(cmd: str, scripts: dict[str, str] | None = None) -> list[str] | None:
    """What a shell command writes into (paths as written, or code expressions), or None when it can't be read as
    a POSIX shell (unbalanced quotes). `scripts` maps a script file the agent wrote earlier to its code, so running
    it (`python3 verdicts-1.py`, verifier 1 of 2026-12-18) counts what that code writes."""
    r = _reading(cmd, scripts)
    return None if r is None else r[0]


def _slashed(p: str) -> str:
    """A path with `/` for separators, `~` expanded and a lower-case drive letter, normalized (`..` and `.` taken out)."""
    p = os.path.expanduser(p.replace("\\", "/")) if p.startswith("~") else p.replace("\\", "/")
    p = p.replace("\\", "/")
    if re.match(r"[A-Za-z]:/", p):
        p = p[0].lower() + p[1:]
    return posixpath.normpath(p)


def _target_is(expr: str, named: str, path: Path, cwd: Path | None) -> bool:
    """Whether a write target names the deliverable. A literal path with a folder must be the deliverable's path (as
    the brief wrote it, or resolved) or end with it (`/tmp/1.json` is not `cards/1.json`); `./1.json` is resolved
    against the folder; one with a variable for its folder (`$D/1.json`, `D + "/1.json"`, `f"{D}/1.json"`), or a bare
    file name (the folder is where the command ran), is matched by the file name. Windows paths compare with either
    separator and either case of drive letter, and `~` is the home folder."""
    want = _slashed(str(path))
    lits = [v for _, v in re.findall(r"""(['"])([^'"]*)\1""", expr)] or [expr]
    for lit in lits:
        lit = lit.strip().replace("\\\\", "/").replace("\\", "/")
        if not lit or not re.search(r"(?<![\w.-])" + re.escape(path.name) + r"$", lit):
            continue
        if named and _slashed(lit) == _slashed(named):
            return True
        if re.match(r"(?:\./|\.\./)+", lit):
            if cwd and same_path(lit, path, cwd):
                return True
            continue
        if "$" in lit or "{" in lit or "/" not in lit.lstrip("/") or lit == path.name:
            return True
        if lit.startswith(("/", "~")) or re.match(r"[A-Za-z]:/", lit):
            if _slashed(lit) == want:
                return True
            continue
        if want.endswith("/" + _slashed(lit)) or (cwd and same_path(lit, path, cwd)):
            return True
    return False


def scripts_written(calls: list) -> dict[str, str]:
    """The code of each script file (.py, .js, .mjs, .cjs, .ts, .sh, .bash) an agent wrote with the Write tool or a
    here-doc (`cat > f <<EOF`, `cat <<EOF > f`, `tee f <<EOF`: the body of that line's here-doc), by its path as
    written and by its file name."""
    out: dict[str, str] = {}
    for c in calls:
        if c.ok is False:
            continue
        pairs = []
        if c.tool in T.WRITE_TOOLS and c.input.get("content"):
            pairs.append((str(c.input.get("file_path") or ""), str(c.input["content"])))
        elif c.tool in SHELL_TOOLS:
            cmd = _WIN_PATH_RE.sub(lambda m: m.group(0).replace("\\", "/"), str(c.input.get("command", "")))
            lines, bodies, _ = _split_heredocs(cmd)
            for n, body in ((n, b[0]) for n, b in bodies.items() if b):
                r = _reading(lines[n], None)
                files = [t for t in (r[0] if r else []) if _SCRIPT_EXT_RE.search(t)]
                if len(files) == 1:
                    pairs.append((files[0], body))
        for path, code in pairs:
            path = path.replace("\\", "/")
            if _SCRIPT_EXT_RE.search(path):
                out[path] = out[posixpath.basename(path)] = code
    return out


# The plain match, kept where the reading isn't sure and for PowerShell: a write sign and the path anywhere.
SHELL_WRITE_RE = re.compile(r">|\btee\b|\bcp\b|\bmv\b|\bopen\(|\.write|write_text|json\.dump|Set-Content|Out-File|"
                            r"Add-Content|Copy-Item|Move-Item")


def _plain_writes(cmd: str, named: str, path: Path) -> bool:
    if not SHELL_WRITE_RE.search(cmd):
        return False
    if str(path) in cmd or (len(named) > 8 and named in cmd):
        return True
    return bool(re.search(r"(?<![\w.-])" + re.escape(path.name) + r"(?![\w-])", cmd))


def shell_writes(cmd: str, named: str, path: Path, cwd: Path | None = None, scripts: dict[str, str] | None = None,
                 shell: str = "Bash") -> bool:
    """Whether a successful shell command wrote the deliverable. Sub-agents write their files with `cat > f <<EOF` or
    a script as often as with the Write tool (the inspector's readers and verifiers, 2026-12-18), so a file the Write
    tool never touched is only `by another` when no shell command of the agent wrote it either. One of the command's
    write targets is the path: written (the review of #293). Where the reading isn't sure of the whole command, or it
    can't be parsed, or the shell isn't a POSIX one (PowerShell is not read: `"{}" > cards\\1.json`), the plain match
    decides, as before."""
    if shell not in ("Bash", "Shell"):
        return _plain_writes(cmd, named, path)
    r = _reading(cmd, scripts)
    if r is None:
        return _plain_writes(cmd, named, path)
    targets, sure = r
    if any(_target_is(t, named, path, cwd) for t in targets):
        return True
    return False if sure else _plain_writes(cmd, named, path)


# A background agent whose last event is this long before the session's last one is not running: it was stopped when
# the session ended, or its host wrote no `finished` (the review of #293, F3). A live one acts every few seconds.
STALE_SECONDS = 30 * 60


def still_running(a: T.AgentRun, session_end: str | None = None) -> bool:
    """An agent not done yet when the audit ran: Claude Code writes `"finished": true` in a sub-agent's meta file when
    it ends and no such key while it runs. Only a background agent (its Agent call answered `async_launched`) or one a
    plugin started (no Agent call, no status) can still be running while the main agent audits; a synchronous one
    answered `completed`, and a meta that says `false` is an agent that stopped. One whose last event is STALE_SECONDS
    before the session's end is no longer running (a past session read with --all, or an agent killed with it)."""
    if a.finished is not None or not (a.status == "async_launched" or (a.started_by != "main" and a.status is None)):
        return False
    last = a.end or a.start or a.launched
    if session_end and last and (T.seconds_between(last, session_end) or 0) >= STALE_SECONDS:
        return False
    return True


def deliverable_state(d: dict, running: bool = False) -> str:
    """What the table says of one deliverable: `yes` when the agent wrote it (or, with no transcript, when it
    exists), `by another` when it exists but the agent's transcript never wrote it (a shared queue lists every card),
    `MISSING` when it isn't there, `not yet` when it isn't there and the agent is still running."""
    if not d.get("exists"):
        return "not yet" if running else "MISSING"
    return "by another" if d.get("written_by_agent") is False else "yes"


def audit_run(a: T.AgentRun, cwd: Path, ctx: dict | None = None) -> dict:
    ctx = ctx or {}
    brief, brief_file = followed_brief(a, cwd)
    terms = brief_terms(brief)
    calls = a.work_calls
    has_transcript = bool(a.calls)
    running = still_running(a, ctx.get("session_end"))
    failed = [c for c in calls if c.ok is False]
    seen: dict[tuple, list] = {}
    for c in calls:
        seen.setdefault((c.tool, json.dumps(c.input, sort_keys=True, ensure_ascii=False)), []).append(c)
    loops = [{"call": f"{cs[0].tool}: {cs[0].brief()}", "times": len(cs)} for cs in seen.values() if len(cs) >= 3]
    target = lambda c: str(c.input.get("file_path") or c.input.get("notebook_path") or "")
    writes = [target(c) for c in calls if c.tool in T.WRITE_TOOLS and c.ok is not False]
    refused_writes = [target(c) for c in calls if c.tool in T.WRITE_TOOLS and c.ok is False]
    mutating = [c.brief() for c in calls if c.tool in ("Bash", "Shell", "PowerShell")
                and mutating_outside_scratch(str(c.input.get("command", "")), cwd, c.tool)]
    shell_cmds = [(str(c.input.get("command", "")), c.tool) for c in calls if c.tool in SHELL_TOOLS and c.ok is not False]
    scripts = scripts_written(calls)
    deliver = []
    for d in terms["deliverables"]:
        path = resolve(d, cwd)
        written_by_it = any(same_path(w, path, cwd) for w in writes) or any(shell_writes(cmd, d, path, cwd, scripts, tool) for cmd, tool in shell_cmds)
        deliver.append({"path": d, "exists": path.exists(), "written_by_agent": written_by_it if has_transcript else None})
    for d in deliver:
        d["state"] = deliverable_state(d, running)
    outside, tried = [], []
    if terms["read_only"]:
        allowed = [resolve(d, cwd) for d in terms["deliverables"]]
        bad = lambda w: w and not is_scratch(w, cwd) and not any(same_path(w, x, cwd) for x in allowed)
        outside = [w for w in writes if bad(w)]
        tried = [w for w in refused_writes if bad(w)]
    measured = len(calls) if has_transcript else None
    claimed = self_count(a.report)
    flags = []
    b = terms["budget"]
    units = units_worked(a, b["per"]) if b and b.get("per") else None
    limit = budget_limit(b, units)
    if b and b.get("per") and b["unit"] == "tool calls":
        flags.append(f"budget {b['n']} per {b['per']}" + (f": {units} {b['per']}(s) worked, {limit} in all" if units else
                     f": the {b['per']}s worked could not be counted, so the total is not judged"))
    if limit is not None and measured is not None and measured > limit:
        flags.append(f"over budget: {measured} calls, budget {limit}")
    if not b:
        flags.append("no budget in the brief")
    missing = [d["path"] for d in deliver if not d["exists"]]
    if missing:
        flags.append(("not written yet: " if running else "deliverable missing: ") + ", ".join(missing))
    if outside:
        flags.append("read-only brief, wrote: " + ", ".join(outside[:5]))
    if tried:
        flags.append("read-only brief, tried to write (refused): " + ", ".join(tried[:5]))
    if terms["read_only"] and mutating:
        flags.append("read-only brief, ran: " + "; ".join(mutating[:3]))
    if loops:
        flags.append(f"same call {max(x['times'] for x in loops)}x")
    if claimed is not None and measured is not None and claimed != measured:
        hb = len(a.calls) - len(calls)
        why = " (its count includes the hand-back call)" if claimed == measured + hb and hb else ""
        flags.append(f"says {claimed} calls, transcript shows {measured}{why}")
    if a.reported_tool_uses is not None and measured is not None and a.reported_tool_uses != measured:
        flags.append(f"host counted {a.reported_tool_uses} calls, transcript shows {measured}")
    if running:
        flags.append("still running when audited: what it has not done yet is not judged")
    elif a.status and a.status != "completed":
        flags.append(f"status {a.status}")
    if a.finished is False:
        flags.append("not finished")
    if not (a.report or "").strip():
        flags.append("empty report")
    if not has_transcript:
        flags.append("no transcript: only the brief and report")
    causes = {k: [] for k in CAUSES}
    checks = {"budget": bool(b), "numbered_asks": len(terms["asks"]) >= 1, "deliverable_paths": bool(terms["deliverables"]),
              "context": bool(CONTEXT_RE.search(brief)), "rules": bool(RULES_RE.search(brief))}
    if not checks["budget"]:
        causes["brief"].append("brief has no budget (tool calls): nothing to hold the agent to, and no cap to measure against")
    rediscovered = sorted({norm_call(c) for c in calls if c.tool in DISCOVERY_TOOLS and norm_call(c) in ctx.get("main_before", set())})
    if rediscovered:
        causes["brief"].append(f"re-ran {len(rediscovered)} command(s) the main agent had already run (their results were not passed): "
                               + "; ".join(x[:80] for x in rediscovered[:3]))
    host_hits = [f"{c.tool}: {c.brief(80)} -> {first_line(c.result)[:100]}" for c in calls if c.ok is False and HOST_RE.search(c.result[:500])]
    causes["host"] += [f"blocked or unavailable: {h}" for h in host_hits[:5]]
    unrecovered = []
    for i, c in enumerate(calls):
        if c.ok is False and not HOST_RE.search(c.result[:500]):
            nxt = calls[i + 1] if i + 1 < len(calls) else None
            explained = nxt is None and " ".join(str(c.input.get("command", c.brief())).split()[:3]).lower() in (a.report or "").lower()
            if (nxt is None and not explained and not running) or (nxt is not None and nxt.ok is False and nxt.tool == c.tool and nxt.input == c.input):
                unrecovered.append(f"{c.tool}: {c.brief(80)}")
    clear_brief = checks["numbered_asks"] and checks["deliverable_paths"]
    if loops:
        causes["execution"].append(f"repeated the same call {max(x['times'] for x in loops)}x")
    if unrecovered:
        causes["execution"].append(f"{len(unrecovered)} failure(s) not recovered from: " + "; ".join(unrecovered[:3]))
    over = bool(limit is not None and measured is not None and measured > limit)
    if b and b["unit"] == "turns":
        flags.append(f"budget in turns ({b['n']}): not checkable from calls, since one turn can make several")
    if over:
        (causes["execution"] if clear_brief else causes["brief"]).append(f"over budget ({measured}/{limit})" + ("" if clear_brief else " with unclear asks or deliverables"))
    if missing and not running:
        (causes["execution"] if checks["deliverable_paths"] else causes["brief"]).append("deliverable missing: " + ", ".join(missing))
    if outside or (terms["read_only"] and mutating):
        causes["execution"].append("broke the brief's read-only rule")
    elif tried:
        causes["execution"].append("tried to write outside what the read-only brief allows (the writes were refused)")
    if (not (a.report or "").strip() and not running) or a.finished is False:
        causes["execution"].append("ended without a report" if not (a.report or "").strip() else "did not finish")
    cmds = [(i, str(c.input.get("command", ""))) for i, c in enumerate(calls) if c.tool in DISCOVERY_TOOLS]
    board_reads = [i for i, cmd in cmds if BOARD_GET_RE.search(cmd)]
    board_writes = [i for i, cmd in cmds if BOARD_ADD_RE.search(cmd)]
    brief_names_board = bool(re.search(r"^\s*board\s*:", brief, re.I | re.M))
    facts = ctx.get("board_facts") or []
    first_fact = min((f.get("ts", "") for f in facts), default=None)
    started_with_board = bool(first_fact and a.launched and (T.seconds_between(first_fact, a.launched) or 0) >= 0)
    if started_with_board:
        checks["board"] = brief_names_board
        if not brief_names_board:
            causes["brief"].append("brief has no Board line, while the run used a board")
    known = []
    for f in ctx.get("board_facts", []):
        gap = T.seconds_between(f.get("ts"), a.launched) if a.launched else None
        if gap is not None and gap >= 0:
            known.append(f)
    shell = [str(c.input.get("command", "")) for c in calls if c.tool in SHELL_TOOLS]
    shell = [x for x in shell if not BOARD_GET_RE.search(x) and not BOARD_ADD_RE.search(x)]
    rerun = sorted({f["key"] for f in known if any(same_command(evidence_command(f.get("evidence", "")), x) for x in shell)})
    is_verifier = bool(VERIFIER_RE.search(f"{a.subagent_type} {a.description}"))
    if brief_names_board and has_transcript and not board_reads and not is_verifier:
        causes["execution"].append("its brief named the board and it never read it")
    first_work = next((i for i, c in enumerate(calls) if not (c.tool in DISCOVERY_TOOLS and (BOARD_GET_RE.search(str(c.input.get("command", ""))) or BOARD_ADD_RE.search(str(c.input.get("command", "")))))), None)
    if is_verifier and board_reads and (first_work is None or board_reads[0] < first_work):
        causes["execution"].append(
            "a verifier read the board before its own check: its verdicts may copy what it was meant to test")
    struggled = bool(loops or unrecovered or (missing and not running) or over)
    fail_rate = (len(failed) / measured) if measured else 0.0
    model = a.model or ctx.get("default_model") or ""
    if model and SMALL_MODELS.search(model) and struggled and clear_brief and not host_hits:
        causes["model"].append(f"{model} struggled on a clear brief ({len(failed)}/{measured} calls failed): try a stronger model for this agent type")
    elif model and LARGE_MODELS.search(model) and measured is not None and measured <= 6 and not failed and not missing and has_transcript and not running:
        causes["model"].append(f"{model} finished in {measured} calls with no failure: a smaller model may be enough (cost)")
    return {
        "agent": (a.agent_id or a.call_id) + (f"#{a.dispatch}" if a.dispatches > 1 else ""), "agent_id": a.agent_id,
        "dispatch": f"{a.dispatch} of {a.dispatches}" if a.dispatches > 1 else None,
        "brief_label": brief_label(brief), "brief_file": brief_file, "refused_writes": refused_writes, "type": a.subagent_type, "model": a.model, "description": a.description,
        "source": ("transcript" if has_transcript else "brief and report only") + (", started by a plugin" if a.started_by == "plugin" else ""),
        "calls": measured, "failed": len(failed), "failed_calls": [f"{c.tool}: {c.brief()} -> {first_line(c.result)}" for c in failed][:10],
        "loops": loops, "minutes": round(s / 60, 1) if (s := T.seconds_between(a.start, a.end)) else None,
        "budget": b, "budget_limit": limit, "units_worked": units, "running": running,
        "read_only": terms["read_only"], "deliverables": deliver, "writes": writes, "mutating": mutating,
        "self_reported_calls": claimed, "host_reported_calls": a.reported_tool_uses,
        "asks": terms["asks"], "brief": brief, "report": a.report,
        "steps": [f"{c.tool}: {c.brief(120)}" + ("" if c.ok is not False else "  [failed]") for c in calls][:60],
        "flags": flags, "causes": causes, "brief_checks": checks, "skill": ctx.get("skill"),
        "failure_rate": round(fail_rate, 2), "discovery": sorted({norm_call(c) for c in calls if c.tool in SHELL_TOOLS
                                                                   and not BOARD_GET_RE.search(str(c.input.get("command", "")))
                                                                   and not BOARD_ADD_RE.search(str(c.input.get("command", "")))}),
        "board": {"reads": len(board_reads), "writes": len(board_writes), "reran_known": sorted(set(rerun))} if (board_reads or board_writes or ctx.get("board_in_use")) else None,
    }


def shared_discovery(rows: list[dict]) -> None:
    """A command several agents each ran is a fact the brief should have carried."""
    seen = defaultdict(list)
    for r in rows:
        for d in r.get("discovery") or []:
            seen[d].append(r["agent"])
    for r in rows:
        shared = [d for d in r.get("discovery") or [] if len(set(seen[d])) >= 2]
        if shared:
            r["causes"]["brief"].append(f"{len(shared)} command(s) also run by sibling agents (a fact for the brief's Context): "
                                        + "; ".join(x[:80] for x in shared[:3]))


def rollup(rows: list[dict], key: str) -> list[dict]:
    by = defaultdict(list)
    for r in rows:
        by[r.get(key) or "(none)"].append(r)
    out = []
    for k, rs in sorted(by.items()):
        seen = [r for r in rs if isinstance(r.get("calls"), int)]
        calls = sum(r["calls"] for r in seen)
        out.append({"group": k, "agents": len(rs), "observed": len(seen), "reported_only": len(rs) - len(seen), "calls": calls,
                    "failure_rate": round(sum(r.get("failed") or 0 for r in seen) / calls, 2) if calls else None,
                    **{c: sum(1 for r in rs if r.get("causes", {}).get(c)) for c in CAUSES},
                    "clean": sum(1 for r in seen if not any(r.get("causes", {}).get(c) for c in CAUSES))})
    return out


def from_report_file(f: Path) -> dict:
    d = json.loads(f.read_text(encoding="utf-8"))
    brief = d.get("brief") or ""
    terms = brief_terms(brief) if brief else {"budget": None, "read_only": False, "deliverables": [], "asks": d.get("asked") or []}
    if d.get("budget") is not None and not terms["budget"]:
        terms["budget"] = {"n": int(d["budget"]), "unit": "tool calls"}
    deliver = [{"path": x.get("path") if isinstance(x, dict) else x, "exists": Path(x.get("path") if isinstance(x, dict) else x).expanduser().exists(),
                "written_by_agent": None} for x in d.get("deliverables") or []]
    for x in deliver:
        x["state"] = deliverable_state(x)
    flags = ["self-reported: no transcript checked"]
    n = d.get("tool_calls")
    b = terms["budget"]
    if b and not b.get("per") and isinstance(n, int) and n > b["n"]:
        flags.append(f"over budget (own count): {n} calls, budget {b['n']}")
    if not b:
        flags.append("no budget in the brief")
    missing = [x["path"] for x in deliver if not x["exists"]]
    if missing:
        flags.append("deliverable missing: " + ", ".join(missing))
    if d.get("blocked"):
        flags.append("blocked: " + "; ".join(map(str, d["blocked"]))[:200])
    return {"agent": d.get("agent") or f.stem, "brief_id": d.get("brief_id"), "type": d.get("type") or "?", "model": d.get("model"), "description": d.get("brief_id") or "",
            "source": f"report file {f.name}", "calls": None, "failed": None, "failed_calls": [], "loops": [], "minutes": None,
            "budget": b, "budget_limit": b["n"] if b and not b.get("per") and b["unit"] == "tool calls" else None,
            "units_worked": None, "running": False, "read_only": terms["read_only"], "deliverables": deliver, "writes": [], "mutating": [],
            "self_reported_calls": n, "host_reported_calls": None, "asks": terms["asks"] or d.get("asked") or [],
            "brief": brief, "report": "\n".join(f"- {x}" for x in d.get("did") or []) + ("\nopen: " + "; ".join(d["open"]) if d.get("open") else ""),
            "steps": [], "flags": flags, "skill": d.get("skill"), "failure_rate": None, "discovery": [],
            "causes": {"brief": [] if b else ["brief has no budget"], "execution": [f"deliverable missing: {m}" for m in missing] if missing else [],
                       "host": [f"blocked: {x}" for x in d.get("blocked") or []], "model": []},
            "brief_checks": {}}


def budgets(rows: list[dict]) -> list[dict]:
    by, own = defaultdict(list), defaultdict(int)
    for r in rows:
        n = r["calls"] if r["calls"] is not None else r["self_reported_calls"]
        if isinstance(n, int):
            by[r["type"]].append(n)
            own[r["type"]] += r["calls"] is None
    out = []
    for t, ns in sorted(by.items()):
        notes = (["one run: a starting point, not a measurement"] if len(ns) == 1 else []) + \
                ([f"{own[t]} of {len(ns)} self-reported"] if own[t] else [])
        out.append({"type": t, "runs": len(ns), "self_reported": own[t], "min": min(ns), "max": max(ns),
                    "suggested_budget": max(5, math.ceil(max(ns) * 1.25)), "note": "; ".join(notes)})
    return out


def cell(s) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def rollup_line(x: dict) -> str:
    agents = str(x["agents"]) + (f" ({x['reported_only']} report-only)" if x["reported_only"] else "")
    rate = "?" if x["failure_rate"] is None else format(x["failure_rate"], ".0%")
    return (f"| {cell(x['group'])} | {agents} | {x['calls']} | {rate} | {x['brief']} | {x['execution']} | {x['host']} | "
            f"{x['model']} | {x['clean']} |")


def owners(r: dict) -> str:
    c = r.get("causes") or {}
    parts = [f"{k} {len(c[k])}" for k in CAUSES if c.get(k)]
    return ", ".join(parts) or "none"


LABELS = {"calls": "exact", "failed": "exact", "failure_rate": "exact", "minutes": "exact", "owners": "approx",
          "suggested_budget": "approx"}


def coverage_line(c: dict) -> str:
    return (f"coverage: sessions {c['sessions']}; sub-agent transcripts {c['agent_transcripts_found']} of {c['agents_launched']}; "
            f"skipped lines: {c['skipped_lines']}; text cut at 2500 characters per brief and report, 60 steps and 10 failed calls per agent")


def budget_cell(r: dict) -> str:
    """The budget the agent's calls are held to: its total (`75: 25 per case` when 3 cases were worked), the
    per-unit budget alone when the units can't be counted, the budget in turns, or none."""
    b = r.get("budget")
    if not b:
        return "none"
    if b["unit"] == "turns":
        return f"{b['n']} turns per {b['per']}" if b.get("per") else f"{b['n']} turns"
    if b.get("per"):
        per = f"{b['n']} per {b['per']}"
        return f"{r['budget_limit']}: {per}" if r.get("budget_limit") is not None else per
    return str(b["n"])


def deliverables_cell(r: dict) -> str:
    ds = r.get("deliverables") or []
    if not ds:
        return "none named"
    running = bool(r.get("running"))
    states = [d.get("state") or deliverable_state(d, running) for d in ds]
    cell_ = ", ".join(f"{Path(d['path']).name} {s}" for d, s in zip(ds, states))
    if len(ds) > 1 and all(d.get("written_by_agent") is not None for d in ds):
        cell_ = f"{sum(1 for d in ds if d['written_by_agent'] and d.get('exists'))} of {len(ds)} written by it: " + cell_
    return cell_


def render(rows: list[dict], bud: list[dict], session: str | None, notes: list[str], roll: dict, coverage: dict | None = None) -> str:
    out = [f"# Sub-agent audit" + (f": {Path(session).name}" if session else ""), "", T.provenance()]
    if coverage:
        out.append(coverage_line(coverage))
    out.append("counts: calls, failed and failure rate are exact (counted from each agent's transcript; a report-only agent has "
               "none); problem owners and suggested budgets are approx (rules and observed maximums)")
    out.append("")
    out += [f"note: {n}" for n in notes]
    if not rows:
        return "\n".join(out + ["No sub-agent runs found."]) + "\n"
    out += ["Each problem has an owner: **brief** (the skill or main agent that wrote the instructions), **execution** "
            "(the sub-agent), **host** (a tool blocked, auth, a missing CLI), **model** (the model chosen for the task).", "",
            "| Agent | Skill | Type / model | Calls (budget) | Failed | Deliverables | Problems by owner |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        calls = ("?" if r["calls"] is None else str(r["calls"])) + f" ({budget_cell(r)})"
        dl = deliverables_cell(r)
        out.append(f"| {cell(r['agent'][:12])} {cell(r['description'][:40])} | {cell(r.get('skill') or '-')} | {cell(r['type'])} / {cell(r['model'] or '?')} | "
                   f"{calls} | {'?' if r['failed'] is None else r['failed']} | {cell(dl)} | {cell(owners(r))} |")
    for key, title in (("by_skill", "By skill (what its briefs produce)"), ("by_model", "By model")):
        k = key.split("_", 1)[1]
        out += ["", f"## {title}", "", f"| {k.capitalize()} | Agents | Calls | Failure rate | Brief | Execution | Host | Model | Clean |", "|---|---|---|---|---|---|---|---|---|"]
        out += [rollup_line(x) for x in roll[key]]
    out += ["", "## Budgets from what was observed", "", "| Agent type | Runs | Calls min-max | Suggested budget |", "|---|---|---|---|"]
    out += [f"| {cell(x['type'])} | {x['runs']} | {x['min']}-{x['max']} | {x['suggested_budget']}{' (' + x['note'] + ')' if x['note'] else ''} |" for x in bud]
    for r in rows:
        out += ["", f"## {r['agent']}: {r['description']}", "", f"source: {r['source']}"
                + (f"; {r['minutes']} min" if r["minutes"] else "") + (f"; brief written under skill {r['skill']}" if r.get("skill") else ""), ""]
        if r.get("board"):
            bd = r["board"]
            out.append(f"- board: {bd['reads']} reads, {bd['writes']} writes" + (f"; re-derived {', '.join(bd['reran_known'])}" if bd["reran_known"] else ""))
        for k in CAUSES:
            for x in (r.get("causes") or {}).get(k, []):
                out.append(f"- **{k}**: {x}")
        if r["flags"]:
            out.append("- flags: " + "; ".join(r["flags"]))
        out += ["", "Asks in the brief:"]
        out += [f"- {x}" for x in r["asks"]] or ["- (no list; read the brief)"]
        out += ["", "Brief:", "", "> " + "\n> ".join((r["brief"] or "(none)")[:2500].splitlines()), "", "Steps:"]
        out += [f"{i}. {s}" for i, s in enumerate(r["steps"], 1)] or ["(no transcript)"]
        if r["failed_calls"]:
            out += ["", "Failed:"] + [f"- {x}" for x in r["failed_calls"]]
        out += ["", "Report:", "", "> " + "\n> ".join((r["report"] or "(empty)")[:2500].splitlines())]
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("session", nargs="?")
    ap.add_argument("--latest", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--cwd", default=".")
    ap.add_argument("--everywhere", action="store_true", help="look in every project's transcripts, not only this folder's")
    ap.add_argument("--reports")
    ap.add_argument("--board", help="the run's board.jsonl (/retro:board): facts already known when each agent started")
    ap.add_argument("--skill", help="only agents started while this skill was loaded (with --all: an eval of that skill across sessions)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--no-mask", action="store_true")
    a = ap.parse_args(argv)
    cwd = Path(a.cwd).resolve()
    sessions: list[str] = []
    if a.session:
        sessions = [a.session]
    elif a.latest or a.all or not a.reports:
        found = [str(f) for f in T.candidates(str(cwd), everywhere=a.everywhere) if f.suffix == ".jsonl"]
        sessions = found if a.all else found[:1]
        if not sessions and not a.reports:
            print("No session transcript found. Pass its path, or --reports DIR with end-of-run report files.", file=sys.stderr)
            return 2
    rows, notes = [], []
    coverage = {"sessions": 0, "agent_transcripts_found": 0, "agents_launched": 0, "skipped_lines": 0}
    all_board_facts = load_board(a.board)
    for s in sessions:
        sess = T.load(s)
        notes += sess.notes
        coverage["sessions"] += 1
        coverage["agents_launched"] += len(sess.agents)
        coverage["agent_transcripts_found"] += sum(1 for x in sess.agents if x.calls)
        coverage["skipped_lines"] += sess.skipped_lines
        board_facts = all_board_facts
        if all_board_facts and len(sessions) > 1:
            first = min(f.get("ts", "") for f in all_board_facts)
            inside = sess.start and sess.end and (T.seconds_between(sess.start, first) or 0) >= 0 and (T.seconds_between(first, sess.end) or 0) >= 0
            board_facts = all_board_facts if inside else []
        for x in sess.agents:
            before = [c for c in sess.calls if c.ts and x.launched and c.ts < x.launched and c.tool not in T.AGENT_TOOLS]
            skills = [str(c.input.get("skill")) for c in before if c.tool == "Skill" and c.input.get("skill")]
            ctx = {"session_end": sess.end, "main_before": {norm_call(c) for c in before if c.tool in DISCOVERY_TOOLS},
                   "skill": (f"{x.subagent_type.split(':')[0]} (plugin)" if x.started_by == "plugin" and ":" in x.subagent_type
                             else skills[-1] if skills else None), "board_facts": board_facts,
                   "board_in_use": bool(board_facts) or any(BOARD_GET_RE.search(str(c.input.get("command", ""))) or BOARD_ADD_RE.search(str(c.input.get("command", "")))
                                                           for y in sess.agents for c in y.calls)}  # this session's agents only
            rows.append(audit_run(x, cwd, ctx))
    shared_discovery(rows)
    if a.skill:
        rows = [r for r in rows if (r.get("skill") or "").split(":")[-1] == a.skill.split(":")[-1]]
    if a.reports:
        files = sorted(Path(a.reports).glob("*.json"))
        index: dict[str, list[dict]] = defaultdict(list)
        for r in rows:
            for key in {r["agent"], r.get("agent_id"), r.get("brief_label"), r.get("description")} - {None, ""}:
                index[key].append(r)
        for f in files:
            try:
                rep = from_report_file(f)
            except (OSError, json.JSONDecodeError, ValueError) as e:
                notes.append(f"{f.name}: not a report file ({type(e).__name__})")
                continue
            found = {id(r): r for key in {rep["agent"], rep.get("brief_id")} - {None, ""} for r in index.get(key, [])}
            match = next(iter(found.values())) if len(found) == 1 else None
            if len(found) > 1:
                rep["flags"].append(f"ambiguous: {len(found)} agents match {rep['agent']!r}; not joined to any")
            elif not found:
                rep["flags"].append("unmatched: no agent of the transcript has this name or brief label")
            if match:
                match["self_report_file"] = f.name
                if rep["self_reported_calls"] is not None and match["calls"] is not None and rep["self_reported_calls"] != match["calls"]:
                    match["flags"].append(f"report file says {rep['self_reported_calls']} calls, transcript shows {match['calls']}")
            else:
                rows.append(rep)
        if not files:
            notes.append(f"no report files in {a.reports}")
    bud = budgets(rows)
    roll = {"by_skill": rollup(rows, "skill"), "by_model": rollup(rows, "model")}
    if a.json:  # masked value by value, so the JSON stays JSON
        data = {"provenance": T.provenance(), "coverage": coverage, "labels": LABELS, "sessions": sessions, "notes": notes, "agents": rows, "budgets": bud, **roll}
        text = json.dumps(data if a.no_mask else T.mask_data(data), ensure_ascii=False, indent=2)
    else:
        text = render(rows, bud, sessions[0] if len(sessions) == 1 else None, notes, roll, coverage)
        text = text if a.no_mask else T.mask(text)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"Saved: {a.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
