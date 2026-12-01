"""Check a skill folder before it is installed: the parts every host needs, and nothing private in it.

    python lint_skill.py PATH/TO/SKILL_DIR [--max-words 1800] [--allow-siblings] [--json]
    python lint_skill.py --recommendations FILE [--hypotheses] [--json]

Errors (exit 1): no SKILL.md; no frontmatter `name` or `description`; a name that is not lowercase-hyphenated or
doesn't match the folder; a `scripts/...` or `references/...` path the text names that doesn't exist; a relative
path or Markdown link in SKILL.md (`./x`, `../x`, `[text](x.md)`) that doesn't exist, or that leaves the folder (a
draft is installed alone, so a sibling plugin's path dangles); an email, GUID, token, session link or a user's home
path anywhere in the folder. `--allow-siblings` is for the skills this plugin ships: a `../<skill>/...` path may
leave the folder when it names a file of a sibling skill that exists.
Warnings (exit 0): over --max-words; no numbered procedure; no section for what went wrong before (Gotchas,
Pitfalls, Known failures); no stated output (Output, Report, Deliverable); no budget line.

With --recommendations, the routing file distill writes (references/recommendations.md): each `## R<n>` block
needs Destination (one of check, test, access, guidance, skill, model, no-change), Observed with its evidence,
Measured, Existing, Change with a target (`-> file`, or `none` for no-change), Why and Verify. Private data is an
error there too. A Measured line claiming an improvement with nothing to compare it with is a warning. With
--hypotheses (the request supplied suspected causes), a missing `## Rejected or downgraded hypotheses` section, or an
entry that is not `<hypothesis> | evidence against: <...> | status: rejected|downgraded`, is a warning.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import transcript as T  # noqa: E402

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
REF_RE = re.compile(r"(?:<skill_root>/|(?<![\w/.-]))((?:scripts|references|assets)/[\w./-]+\.\w+)")
# A relative path in prose or code (`../x/y.md`, `./a.md`, `<skill_root>/../x`) and a Markdown link target.
REL_RE = re.compile(r"(?:(?<![\w/.~-])|(?<=<skill_root>/))(\.{1,2}/[^\s`'\"<>()\[\]{}|*?,;]+)")
LINK_RE = re.compile(r"\[[^\]\n]*\]\(\s*<?([^)\s>]+)>?(?:\s+[\"'][^)]*)?\)")
PRIVATE = [("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")), ("azure-devops-pat", T.ADO_PAT_RE),
           ("email", T.EMAIL_RE), ("guid", T.GUID_RE), ("token", T.TOKEN_RE), ("bearer", T.BEARER_RE), ("x-api-key", T.X_API_KEY_RE),
           ("session-link", T.SESSION_URL_RE), ("home-path", T.HOME_RE)]  # mask()'s own rule: its name excludes `[`, so a masked [user] passes


def _home_name(m: re.Match) -> bool:
    """A home-path match names a user: its name starts with a letter or a digit, not a regex fragment or a <placeholder>."""
    return m.group(2)[:1].isalnum()


ALLOWED_EMAIL_DOMAINS = ("example.com", "example.org", "example.net", "users.noreply.github.com", "anthropic.com")


def frontmatter(text: str) -> dict:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not m:
        return {}
    out = {}
    for ln in m.group(1).splitlines():
        if ":" in ln and not ln.startswith(" "):
            k, v = ln.split(":", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _local_target(raw: str) -> str | None:
    """The file part of a link or path, or None when it is not a local file (URL, anchor, placeholder)."""
    raw = raw.strip().strip("<>").split("#", 1)[0].split("?", 1)[0]
    if not raw or re.match(r"(?i)^[a-z][a-z0-9+.-]*:", raw) or raw.startswith(("/", "\\", "~", "$")):
        return None
    if any(c in raw for c in "<>{}$*"):
        return None
    return raw.rstrip(".,;:")


def _relative_refs(text: str):
    """(line, target) for every relative path or Markdown link in SKILL.md, outside the frontmatter."""
    body_start = 0
    m = re.match(r"^---\s*\n.*?\n---\s*\n", text, re.S)
    if m:
        body_start = text[:m.end()].count("\n")
    seen = set()
    for i, ln in enumerate(text.splitlines(), 1):
        if i <= body_start:
            continue
        # A Markdown link is any file; a bare path counts when it names a file (`../x/y.md`), so `cd ../repo` is left alone.
        found = [m.group(1) for m in LINK_RE.finditer(ln)]
        found += [m.group(1) for m in REL_RE.finditer(ln) if re.search(r"\.\w+$", m.group(1).rstrip(".,;:"))]
        found += [p for p in REF_RE.findall(ln) if ".." in p.split("/")]  # references/../../x climbs out after a prefix
        for raw in found:
            target = _local_target(raw)
            if target and (i, target) not in seen:
                seen.add((i, target))
                yield i, target


def _check_relative(folder: Path, text: str, allow_siblings: bool) -> list[str]:
    errors = []
    for line, target in _relative_refs(text):
        resolved = (folder / target).resolve()
        inside = resolved == folder or folder in resolved.parents
        if not inside:
            sibling = allow_siblings and folder.parent in resolved.parents and resolved.exists()
            if not sibling:
                errors.append(f"SKILL.md:{line}: {target} leaves the skill folder (a draft is installed alone, so this "
                              f"path will not exist there; inline the content or copy the file into the draft's references/)")
        elif not resolved.exists():
            errors.append(f"SKILL.md:{line}: {target} is not in the folder")
    return errors


def lint(folder: Path, max_words: int = 1800, allow_siblings: bool = False) -> tuple[list[str], list[str]]:
    folder = folder.resolve()  # `.` has no name of its own
    errors, warnings = [], []
    skill = folder / "SKILL.md"
    if not skill.exists():
        return [f"{folder}: no SKILL.md"], []
    text = skill.read_text(encoding="utf-8", errors="replace")
    fm = frontmatter(text)
    if not fm:
        errors.append("SKILL.md: no frontmatter (--- name / description ---)")
    for k in ("name", "description"):
        if fm and not fm.get(k):
            errors.append(f"SKILL.md: frontmatter has no {k}")
    name = fm.get("name", "")
    if name and not NAME_RE.match(name):
        errors.append(f"SKILL.md: name {name!r} is not lowercase words joined by hyphens")
    if name and name != folder.name:
        errors.append(f"SKILL.md: name {name!r} differs from the folder {folder.name!r} (hosts find a skill by its folder)")
    if fm.get("description") and len(fm["description"]) > 1024:
        errors.append("SKILL.md: description over 1024 characters")
    for ref in sorted(set(REF_RE.findall(text))):
        if ".." in ref.split("/"):
            continue  # reported by _check_relative: it leaves the folder or is missing
        if not (folder / ref).exists():
            errors.append(f"SKILL.md names {ref}, which is not in the folder")
    errors.extend(_check_relative(folder, text, allow_siblings))
    for f in sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in (".md", ".py", ".json", ".txt", ".yaml", ".yml", ".sh", ".ps1")):
        body = f.read_text(encoding="utf-8", errors="replace")
        for i, ln in enumerate(body.splitlines(), 1):
            for kind, rx in PRIVATE:
                for m in rx.finditer(ln):
                    if kind == "email" and m.group(1).lower().endswith(ALLOWED_EMAIL_DOMAINS):
                        continue
                    if kind == "home-path" and not _home_name(m):
                        continue
                    errors.append(f"{f.relative_to(folder)}:{i}: {kind} (private data does not belong in a skill; use a placeholder)")
    body = re.sub(r"^---.*?\n---\s*\n", "", text, flags=re.S)
    words = len(body.split())
    if words > max_words:
        warnings.append(f"SKILL.md: {words} words, over {max_words}; move detail to references/")
    if not re.search(r"^\s*1\.\s", body, re.M):
        warnings.append("SKILL.md: no numbered procedure")
    if not re.search(r"^#+\s*(gotchas|pitfalls|known failures|what went wrong|traps)", body, re.I | re.M):
        warnings.append("SKILL.md: no Gotchas section (what failed in earlier runs and what to do instead)")
    if not re.search(r"^#+\s*(output|report|deliverable)", body, re.I | re.M):
        warnings.append("SKILL.md: no section saying what the run hands back")
    if not re.search(r"\bbudget\b", body, re.I):
        warnings.append("SKILL.md: no budget (tool calls or turns a run of it should take)")
    return errors, warnings


DESTINATIONS = ("check", "test", "access", "guidance", "skill", "model", "no-change")
REC_FIELDS = ("Destination", "Observed", "Measured", "Existing", "Change", "Why", "Verify")
FIELD_RE = re.compile(r"^\s*[-*]\s*\**(\w[\w -]*?)\**\s*:\s*(.*)$")
BETTER_RE = re.compile(r"(?i)\b(fewer|less|faster|slower|improv\w*|reduc\w*|cut|saved?|down from|up from|better|worse)\b|%")
COMPARED_RE = re.compile(r"(?i)\b(against|compared|vs\.?|versus|before|baseline|run-log|than)\b|->|→")


def _payload(text: str) -> str:
    """What a field holds once brackets, Markdown decoration and punctuation are taken off: empty means nothing."""
    return re.sub(r"[\s()\[\]`*_<>.,;:]+", "", text)


HYP_HEAD_RE = re.compile(r"(?mi)^##\s+rejected or downgraded hypotheses\s*$")
HYP_ENTRY_RE = re.compile(r"(?i)^\s*[-*]\s+(.+?)\s*\|\s*evidence against\s*:\s*(.+?)\s*\|\s*status\s*:\s*(rejected|downgraded)\s*$")


def lint_hypotheses(text: str, required: bool) -> list[str]:
    """Warnings for the section that records the requester's hypotheses the evidence rejected or lowered."""
    m = HYP_HEAD_RE.search(text)
    if not m:
        return ["no `## Rejected or downgraded hypotheses` section although the request supplied hypotheses "
                "(write `none` under it when the evidence rejected nothing)"] if required else []
    body = re.split(r"(?m)^##\s", text[m.end():], maxsplit=1)[0]
    lines = [ln for ln in body.splitlines() if ln.strip()]
    if lines and all(re.fullmatch(r"\W*none\W*", ln, re.I) for ln in lines):
        return []
    out = []
    for ln in lines:
        if not ln.lstrip().startswith(("-", "*")):
            continue
        if not HYP_ENTRY_RE.match(ln) or not _payload(HYP_ENTRY_RE.match(ln).group(2)):
            out.append(f"hypotheses: malformed entry {ln.strip()[:80]!r} (`<hypothesis> | evidence against: <...> | status: rejected|downgraded`)")
    if not any(ln.lstrip().startswith(("-", "*")) for ln in lines):
        out.append("hypotheses: the section has no entry (write `none` when the evidence rejected nothing)")
    return out


def lint_recommendations(path: Path, hypotheses: bool = False) -> tuple[list[str], list[str]]:
    """The routing file: every block has its fields, a known destination, evidence and a target."""
    if not path.is_file():
        return [f"{path}: no such file"], []
    text = path.read_text(encoding="utf-8", errors="replace")
    errors: list[str] = [f"{path.name}: {kind} in the text" for kind, rx in PRIVATE if any(
        not (kind == "email" and m.group(0).lower().endswith(ALLOWED_EMAIL_DOMAINS)) and not (kind == "home-path" and not _home_name(m))
        for m in rx.finditer(text))]
    warnings: list[str] = []
    blocks = re.split(r"(?m)^##\s+", text)[1:]
    recs = [b for b in blocks if re.match(r"R\d+\b", b)]
    if not recs:
        return errors + [f"{path.name}: no `## R1: ...` block"], warnings
    for b in recs:
        rid = re.match(r"(R\d+)", b).group(1)
        fields: dict[str, str] = {}
        for line in b.splitlines()[1:]:
            m = FIELD_RE.match(line)
            if m and m.group(1).strip().title() in REC_FIELDS:
                fields[m.group(1).strip().title()] = m.group(2).strip()
        for f in REC_FIELDS:
            if not fields.get(f):
                errors.append(f"{rid}: no {f}")
        dest = fields.get("Destination", "").strip("` ").lower()
        if dest and dest not in DESTINATIONS:
            errors.append(f"{rid}: destination {dest!r} is not one of {', '.join(DESTINATIONS)}")
        obs = fields.get("Observed", "")
        # The marker isn't enough: something has to follow it (`evidence: )` is empty).
        ev = re.search(r"(?i)evidence\s*:(.*)", obs)
        if obs and (not ev or not _payload(ev.group(1))):
            errors.append(f"{rid}: Observed names no evidence (evidence: a step, a call, a file:line)")
        change = fields.get("Change", "")
        if change:
            if dest == "no-change" and change.lower().strip("` .") != "none":
                errors.append(f"{rid}: no-change has `Change: none`")
            arrow = re.split(r"->|→", change, maxsplit=1)
            if dest and dest != "no-change" and (len(arrow) < 2 or not _payload(arrow[1]) or not _payload(arrow[0])):
                errors.append(f"{rid}: Change names no target (`<what> -> <file or component>`)")
        measured = fields.get("Measured", "")
        if BETTER_RE.search(measured) and not COMPARED_RE.search(measured):
            warnings.append(f"{rid}: Measured claims a change with nothing to compare it with")
    warnings += lint_hypotheses(text, hypotheses)
    return errors, warnings


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", nargs="?")
    ap.add_argument("--recommendations", metavar="FILE", help="lint distill's routing file instead of a skill folder")
    ap.add_argument("--hypotheses", action="store_true", help="with --recommendations: the request supplied suspected causes, so the rejected-or-downgraded section is expected")
    ap.add_argument("--max-words", type=int, default=1800)
    ap.add_argument("--allow-siblings", action="store_true", help="for the skills this plugin ships: a ../<skill>/ path may leave the folder when that sibling file exists")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if not a.folder and not a.recommendations:
        ap.error("a skill folder or --recommendations FILE")
    errors, warnings = lint_recommendations(Path(a.recommendations), a.hypotheses) if a.recommendations else lint(Path(a.folder), a.max_words, a.allow_siblings)
    if a.json:
        print(json.dumps({"errors": errors, "warnings": warnings}, indent=2))
    else:
        for e in errors:
            print(f"error: {e}")
        for w in warnings:
            print(f"warning: {w}")
        print(f"{len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
