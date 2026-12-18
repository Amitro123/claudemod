"""Shared lesson store with one shared session index.

Claude Code and Cursor read and write the same lessons AND the same
session index — there is one physical MEMORY.md, not a per-harness copy.
Each harness still has its own hook/rules-file plumbing (SessionStart vs
Cursor's sessionStart adapter, CLAUDE.md/.claude/rules/ vs .cursor/rules/),
but the index content itself is harness-neutral: nothing in the Projects/
Areas/Resources/Archives/Rules-promoted body differs by host, so keeping
two copies in lockstep was pure duplicated-write cost with no payoff. See
MISTAKES.md [2026-10-05] for the migration this replaced.
"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

SHARED = "shared"
LESSON_HOSTS = ("claude", "cursor")
PARA_FOLDERS = ("Projects", "Areas", "Resources", "Archives")
MEMORY_FILENAME = "MEMORY.md"


def lesson_root(project_dir: Path) -> Path:
    return project_dir / ".agent-brain" / SHARED


def memory_path(project_dir: Path, host: str) -> Path:
    """The one shared session index, read and written by every harness.

    ``host`` is still validated (not silently accepted for an unknown value)
    so a typo'd caller fails loudly, but it no longer selects a different
    physical file — every valid host resolves to the same path.
    """
    if host not in LESSON_HOSTS:
        raise ValueError(f"unknown host {host!r}")
    return lesson_root(project_dir) / MEMORY_FILENAME


def legacy_memory_path(project_dir: Path, host: str) -> Path:
    """Where this host's index lived before the shared-index refactor.

    Only used by ``migrate_shared_memory_index`` to find pre-refactor files
    on an already-inited project. Never written to by current code.
    """
    if host == "cursor":
        return project_dir / ".cursor" / "agent-memory" / "cursor" / "MEMORY.md"
    if host == "claude":
        return project_dir / ".claude" / "agent-memory" / "claude" / "MEMORY.md"
    raise ValueError(f"unknown host {host!r}")


def detect_host() -> str:
    """Which harness is briefing. No longer selects a file (memory_path is
    the same for every host) — kept for any caller that still wants to know
    which harness is asking, and validated the same way it always was."""
    host = os.environ.get("MISTAKE_BRAIN_HOST", "claude").strip().lower()
    if host not in LESSON_HOSTS:
        return "claude"
    return host


MARKER = "<!-- mistake-brain: new entries are inserted immediately below this line -->"

# Values that look like secrets, replaced before text is written into MISTAKES.md (a tracked file) or
# the pending-candidates file: a token in a URL or flag, an Authorization header, curl -u credentials, GitHub,
# Slack, OpenAI/Anthropic-style and AWS keys, secrets set through a config subcommand (aws configure set, npm config
# set), ?key=/?sig= query values, a quoted Authorization key ('Authorization': 'token x'). One list for every hook that writes a command or a commit subject.
# A value: a quoted string whole (a password with a space in it), else up to the next space.
_VALUE = r"""(?:"[^"]*"?|'[^']*'?|\S+)"""
_SECRETS = [
    # A secret set through a config subcommand: the name and the value are separated by a space only
    # (aws configure set aws_secret_access_key X, npm config set //registry.npmjs.org/:_authToken X), an optional
    # flag with its value before the name. A name without a secret keyword (region, registry) is left alone;
    # npm config set always-auth true over-redacts "true" on purpose.
    # The flag before the name may have a value (--profile p), none (-g) or be written with = (--location=user). The
    # value is tried last (lazy), so a flag with none never takes the secret NAME for its value; known limit: a value
    # that itself holds a keyword (--profile keyprof NAME X) is read as the name.
    # The name is bounded (200 characters a side), so a long token full of keywords stays linear.
    (re.compile(r"(?i)\b((?:aws\s+configure\s+set|npm\s+config\s+set|npm\s+set|yarn\s+config\s+set|pip\s+config\s+set)\s+(?:-\S+\s+(?:(?!-)\S+\s+)??)?\S{0,200}?(?:token|password|passwd|secret|key|auth)\S{0,200}\s+)(?!-)" + _VALUE), r"\1[redacted]"),
    # A query parameter named only key, sig or signature: ?key=..., &sig=.... The name must be the whole parameter.
    (re.compile(r"""(?i)([?&](?:key|sig|signature|x-amz-signature))=[^\s&#"']+"""), r"\1=[redacted]"),
    # The keyword alone or at the end of an env-style name (DB_PASSWORD=, GITHUB_TOKEN=), or a compound key name (SECRET_KEY=, PRIVATE_KEY=, SESSION_KEY=: inspector run of 2026-12-01, L7, where those leaked into MISTAKES.md): \b can't
    # match after an underscore, so the name's own prefix is part of the match.
    # A JSON or YAML key in quotes ("password": "x") too: the quote between the name and the colon.
    # Azure connection strings and app settings: AccountKey=, StorageAccountKey=, SharedAccessKey= (not
    # SharedAccessKeyName), the value quoted or not, to the next ; so the rest of the string stays readable. Before the
    # env rule below, which would take SharedAccessKey= to the next space; that rule leaves a value already redacted.
    (re.compile(r"""(?i)((?:AccountKey|SharedAccessKey)[ \t]*=[ \t]*)(?:"[^"\n;]*"?|'[^'\n;]*'?|[^;\s"']+)"""), r"\1[redacted]"),
    (re.compile(r"(?i)\b([a-z0-9_]*?(?:(?:secret|private|session|encryption|signing)[_-]?key|token|password|passwd|secret|api[_-]?key|access[_-]?key|auth))([\"']?)(=|:\s*)(?!\[redacted\])" + _VALUE), r"\1\2\3[redacted]"),
    (re.compile(r"(?i)(--?(?:(?:secret|private|session|encryption|signing|account)[_-]?key|token|password|passwd|pass|secret|api[_-]?key|access[_-]?key))(\s+)(?!-)" + _VALUE), r"\1\2[redacted]"),
    # An Authorization header whatever its scheme (Bearer, Basic, token, or none): GitHub takes "token <x>".
    # The key may be quoted ('Authorization': ...) and the quotes backslash-escaped (JSON inside a string).
    (re.compile(r"""(?i)\b(authorization\\?["']?\s*:\s*\\?["']?)(?:(?:bearer|basic|token)\s+)?[^\s"'\\]+"""), r"\1[redacted]"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 [redacted]"),
    # curl -u user:pass, -uuser:pass, --user=user:pass: only a value holding a colon, so sudo -u bob and git push -u
    # stay. Either side of the colon may be empty (-u :PAT, -u key:). A quoted value (quotes possibly backslash-escaped)
    # is taken whole and may be cut off before its closing quote, to the end of its line. Unquoted, it stops at
    # whitespace or a shell separator; a quoted tail (alice:"pa ss") is part of the password. No nested quantifier
    # over overlapping classes: the alternatives start with different characters.
    (re.compile(r"""(?<!\S)(-u[ \t]*|--user(?:\s+|=))(?:\\?(?:"[^"\n]*:[^"\n]*"?|'[^'\n]*:[^'\n]*'?)[^\s;|&)]*|(?:[^\s:"';|&)]|"[^"\n]*"|'[^'\n]*')*:(?:"[^"\n]*"?|'[^'\n]*'?|[^\s;|&)"'])*)"""), r"\1[redacted]"),
    (re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}"), "[redacted]"),          # Slack tokens
    (re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"), "[redacted]"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"), "[redacted]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[redacted]"),
    # The rest of inspector's token family (decide.py TOKEN_RE): GitLab, npm, Google API keys, Stripe, AWS session keys,
    # a bare JWT (inspector run of 2026-12-12, L16). A letter or digit before one is part of a longer word, and one after
    # an ASIA key (REGION_ASIAPACIFICSOUTHEAST1). A JWT also needs no - or _ before it: with one, each eyJ of a long
    # -eyJ-eyJ run started a scan to the run's end, quadratic (factory review of this change, F2).
    (re.compile(r"(?<![A-Za-z0-9])(?:glpat-[A-Za-z0-9_-]{20,}|npm_[A-Za-z0-9]{30,}|AIza[0-9A-Za-z_-]{35}|"
                r"(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{10,}|ASIA[0-9A-Z]{16}(?![A-Za-z0-9]))|"
                r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]*"), "[redacted]"),
    # Credentials in a URL of any scheme (postgres://, redis://, amqp://), the user part optional (redis://:pw@).
    # It starts only where a scheme can (inspector's URL_USERINFO_RE): from every \b, a long -eyJ-eyJ run was scanned
    # to its end once per word, quadratic (factory review of the 2026-12-18 shapes, found timing their rows).
    (re.compile(r"(?i)(?<![a-z0-9+.-])([a-z][a-z0-9+.-]*://)[^/\s:@]*:[^/\s@]+@"), r"\1[redacted]@"),
    # A Cookie or Set-Cookie header: its whole value, to the end of the quote or the line.
    (re.compile(r"(?i)\b((?:set-)?cookie:\s*)[^\n\"']+"), r"\1[redacted]"),
    # redis-cli -a <password>.
    (re.compile(r"(\bredis-cli\b[^|;&\n]*?\s-a)\s+\S+"), r"\1 [redacted]"),
]
# mysql-style -p<pass> and -p <pass>: not in a git command, where -p is --patch and what follows is a path.
_DASH_P = re.compile(r"(?<!\S)(-p)(\s+(?!-)\S+|\S+)")


def _dash_p(match: "re.Match[str]") -> str:
    part = re.split(r"[;&|\n]", match.string[: match.start()])[-1]
    return match.group(0) if part.lstrip().startswith("git ") else f"{match.group(1)} [redacted]"


def redact_secrets(text: str) -> str:
    """The text with values that look like secrets replaced by [redacted]."""
    for pattern, repl in _SECRETS:
        text = pattern.sub(repl, text)
    return _DASH_P.sub(_dash_p, text)


def safe_for_markdown(text: str, limit: int = 200) -> str:
    """Text as it goes into a code span in MISTAKES.md or a hook's message: one line, secrets
    redacted, at most `limit` characters, and no backtick to end the span early."""
    return redact_secrets(text.strip().replace("\r", " ").replace("\n", " ")).replace("`", "'")[:limit]


_STATUS_UNROUTED = re.compile(r"^\s*- \*\*Status:\*\*\s*unrouted\b", re.MULTILINE)


def count_unrouted(text: str) -> int:
    """How many entries of a MISTAKES.md text are still unrouted."""
    return len(_STATUS_UNROUTED.findall(text))


def unrouted_note(text: str) -> str:
    n = count_unrouted(text)
    return f"{n} unrouted entr{'y' if n == 1 else 'ies'} now in the inbox. "


def insert_entry(text: str, entry: str) -> str:
    """Put an entry right below MISTAKES.md's marker, one blank line either side.

    Only the seam is normalised: the rest of the file -- blank lines inside an
    older entry's code block or quoted log included -- stays byte for byte.
    """
    head, sep, tail = text.partition(MARKER)
    if not sep:
        raise ValueError("MISTAKES.md has no marker")
    tail = tail.lstrip("\n")
    block = entry.strip("\n") + "\n"
    return head + MARKER + "\n\n" + block + ("\n" + tail if tail else "")


def project_root(payload: dict | None = None) -> Path:
    """The project a hook acts on, the same for every hook.

    ``CLAUDE_PROJECT_DIR`` first (where init puts MISTAKES.md), then the
    payload's ``cwd``. Only when neither holds mistake-brain does git's top
    level for that folder count (a session started in a subfolder).
    """
    payload = payload if isinstance(payload, dict) else {}
    start = Path(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or ".")
    if is_brain_project(start):
        return start
    try:
        import subprocess

        done = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=start, capture_output=True, text=True, timeout=5,
        )
        if done.returncode == 0 and done.stdout.strip():
            top = Path(done.stdout.strip())
            if is_brain_project(top):
                return top
    except Exception:
        pass
    return start


_CD = re.compile(r"""(?:^|[;&|(]\s*)cd\s+(?:"([^"]+)"|'([^']+)'|([^\s;&|)]+))""")


def in_factory_run(payload: dict | None, project_dir: Path) -> bool:
    """A tool call made for a factory run: its agents work in worktrees under
    ``<project>/.factory/``, where a revert or a red test is the run's own
    business, not a mistake of the person's session.

    A sub-agent's call carries ``agent_type`` (the factory's are ``factory:*``);
    a call from anywhere else counts when its ``cwd``, or a ``cd`` in its
    command, is inside a ``.factory/`` folder. That is checked by path, not
    against ``project_dir``: from inside a worktree, without
    ``CLAUDE_PROJECT_DIR``, the project resolves to the worktree itself.
    Other sub-agents' calls in the project itself still count.
    """
    payload = payload if isinstance(payload, dict) else {}
    if str(payload.get("agent_type") or "").startswith("factory:"):
        return True
    cwd = Path(str(payload.get("cwd") or project_dir))
    command = str((payload.get("tool_input") or {}).get("command") or "")
    targets = [cwd] + [cwd / next(g for g in m.groups() if g) for m in _CD.finditer(command)]
    for target in targets:
        try:
            resolved = target.expanduser().resolve()
        except (OSError, RuntimeError):
            continue
        if ".factory" in resolved.parts:
            return True
    return False


def is_brain_project(project_dir: Path) -> bool:
    """True when the project uses mistake-brain: it has the inbox or the lesson store.

    The plugin's hooks run in every project; in any other one they do nothing
    and write nothing.
    """
    return (project_dir / "MISTAKES.md").is_file() or (project_dir / ".agent-brain").is_dir()


def index_gate_enabled() -> bool:
    """When true, route still writes the lesson file but does not index it.

    Unset or any value other than ``1`` keeps today's behavior: route updates
    the shared MEMORY.md. New projects do not turn this on.
    """
    return os.environ.get("MISTAKE_BRAIN_INDEX_GATE", "").strip() == "1"


def memory_header() -> str:
    """Harness-neutral header + empty section skeleton for a fresh MEMORY.md.

    No host parameter: the body (Projects/Areas/Resources/Archives/Rules
    promoted) is identical regardless of which harness is reading it, and
    promoted rules only ever land in CLAUDE.md/.claude/rules/ regardless of
    which harness triggered the promotion — there's nothing host-specific
    left to vary here.
    """
    return """\
# MEMORY.md — shared session index

Lessons live in `.agent-brain/shared/`, shared by Claude Code and Cursor —
this is the one session index both harnesses read and write; there is no
separate per-harness copy. Read this first — it tells you which PARA file
is relevant before reading the raw folders.
Updated by `/brain-hud:mistake-brain route` (adds entries) and `/brain-hud:mistake-brain dream`
(reorganizes and rewrites summaries).

Format per line: `- [PARA-type] file — one-line summary (N lessons, last updated YYYY-MM-DD)`

## Projects
_(none yet)_

## Areas
_(none yet)_

## Resources
_(none yet)_

## Archives
Archives: 0 files (not loaded at session start)

## Rules promoted so far
_(none yet — promoted rules land in `CLAUDE.md` or `.claude/rules/`)_
"""


CURSOR_RULE = """\
---
description: mistake-brain retrieval and log trigger for Cursor
alwaysApply: true
---

Run /brain-hud:mistake-brain log immediately after any fix, revert, correction, decision, or session handoff.
At session start, read `.agent-brain/shared/MEMORY.md` once — the same index Claude Code reads. Lessons are written only under `.agent-brain/shared/`. Do not write `.agent-brain/cursor/` or `.agent-brain/claude/`.
Do not read PARA files or MISTAKES.md top-to-bottom. Use /brain-hud:mistake-brain recall to load at most 2 matching PARA files.
"""


def migrate_legacy_lessons(project_dir: Path) -> list[str]:
    """Move lesson files from harness-named trees into the shared store.

    A file already present at the destination is left in place. Nothing is
    overwritten, so a re-run cannot drop a lesson.
    """
    moved: list[str] = []
    dest_root = lesson_root(project_dir)
    for host in LESSON_HOSTS:
        source_root = project_dir / ".agent-brain" / host
        if not source_root.is_dir():
            continue
        for path in source_root.rglob("*.md"):
            if not path.is_file():
                continue
            relative = path.relative_to(source_root)
            dest = dest_root / relative
            if dest.exists():
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(dest))
            moved.append(relative.as_posix())
    return moved


_LEGACY_COPY_NOTICE = """\
# MEMORY.md — legacy copy (read-only)

> The live index is `.agent-brain/shared/MEMORY.md`, shared by every harness.
> This is a snapshot taken when it was created, kept only so skill installs
> from before the shared index still brief real lessons until they upgrade.
> Do not edit this file; it is not updated by `route` or `dream`.

"""


def legacy_copy_text(shared_text: str) -> str:
    """Compatibility copy written to each legacy path on migration."""
    return _LEGACY_COPY_NOTICE + shared_text


def shared_memory_needs_migration(project_dir: Path) -> bool:
    """Non-mutating check: would migrate_shared_memory_index do anything?

    For callers (update_hook.py's report-only path) that must not write
    anything just to answer "is this project stale".
    """
    if memory_path(project_dir, "claude").exists():
        return False
    return any(
        legacy_memory_path(project_dir, host).exists() for host in LESSON_HOSTS
    )


def migrate_shared_memory_index(project_dir: Path) -> dict:
    """Merge the two legacy per-harness MEMORY.md files into the shared one.

    Returns a dict with:
      - "status": "already_shared" | "migrated" | "nothing_to_migrate" | "drift"
      - "detail": a short human-readable description

    Safety rules:
      - Never runs if the shared file already exists (status: already_shared)
        — migration is a one-time, pre-shared-index step, not an ongoing sync.
      - If both legacy files exist and their bodies differ (ignoring the old
        per-host header lines), this is a real conflict: nothing is written,
        and status is "drift" so the caller can surface it instead of
        silently picking a winner.
      - Otherwise, whichever legacy file has content (preferring the claude
        one when both match) becomes the shared file's body, and each
        legacy file that existed is overwritten with a read-only copy of the
        shared index (``legacy_copy_text``) — never deleted, and never reduced
        to a bare pointer, because older global installs still brief from it.
    """
    shared_path = memory_path(project_dir, "claude")
    if shared_path.exists():
        return {"status": "already_shared", "detail": str(shared_path)}

    legacy = {
        host: legacy_memory_path(project_dir, host) for host in LESSON_HOSTS
    }
    present = {h: p for h, p in legacy.items() if p.exists()}
    if not present:
        return {"status": "nothing_to_migrate", "detail": "no legacy MEMORY.md found"}

    def _body(text: str) -> str:
        # Strip the old per-host header through the "Format per line" sentence —
        # everything after that line is the harness-neutral part we compare.
        marker = "Format per line:"
        idx = text.find(marker)
        return text[idx:] if idx != -1 else text

    def _normalized_for_comparison(body: str) -> str:
        # The pre-refactor memory_header() templated an empty "Rules promoted
        # so far" placeholder differently per host (one said "see CLAUDE.md
        # and .claude/rules/", the other "see .cursor/rules/") -- boilerplate
        # wording about *where* rules live, not a lesson, and not something a
        # real conflict should hinge on. Collapse any such placeholder line to
        # one canonical form before comparing, so two per-host files with
        # identical actual lessons don't get reported as drift over this.
        return re.sub(
            r"^_\(none yet.*?\)_\s*$",
            "_(none yet)_",
            body,
            flags=re.MULTILINE,
        )

    bodies = {h: _body(p.read_text(encoding="utf-8")) for h, p in present.items()}
    comparable = {h: _normalized_for_comparison(b) for h, b in bodies.items()}
    if len(comparable) == 2 and comparable["claude"] != comparable["cursor"]:
        return {
            "status": "drift",
            "detail": (
                f"{legacy['claude']} and {legacy['cursor']} have diverged — "
                "resolve manually before migrating (compare the two files; "
                "keep the one with the complete/correct lessons, then re-run)."
            ),
        }

    source_host = "claude" if "claude" in present else "cursor"
    source_text = present[source_host].read_text(encoding="utf-8")
    shared_path.parent.mkdir(parents=True, exist_ok=True)
    # Write the new neutral header, not the old per-host one baked into
    # source_text — only the body (Projects/Areas/.../Rules promoted) carries
    # forward from the legacy file.
    new_header = memory_header()
    header_marker = "Format per line:"
    new_prefix = new_header[: new_header.index(header_marker)]
    shared_text = new_prefix + bodies[source_host]
    shared_path.write_text(shared_text, encoding="utf-8")

    for path in present.values():
        path.write_text(legacy_copy_text(shared_text), encoding="utf-8")

    return {
        "status": "migrated",
        "detail": f"merged {', '.join(str(p) for p in present.values())} -> {shared_path}",
    }
