"""Every repository path that live instructions name exists (retro of 2026-12-01, R1).

The invariant: a path written in CLAUDE.md, the README, a skill (`.claude/skills/`, `plugins/*/skills/`), an agent file,
a plugin README or a Cursor rule (`.cursor/rules/**/*.mdc`) points at a file or folder that is there. Moving the audit to the auditor plugin (#227) moved
`tests/test_scan_matrix.py`, and CLAUDE.md:37 and fix-issue's step 4 still sent the reader to
`plugins/inspector/tests/test_scan_matrix.py`. A test that knows the old names (`test_no_stale_audit_names.py`) can't
see a moved file; this one doesn't need to know what moved.

Checked: a path starting with `plugins/` (rooted at the repository: unambiguous), and `scripts/...` or `references/...`
inside a skill's own `.md` files, resolved against that skill's folder. Not checked, on purpose: a relative path in the
README (which plugin's `scripts/`?), a path in the user's project (`.claude/rules/`, `docs/FOLLOW-UPS.md`), a
placeholder or glob (`<mod>`, `*`, `{a,b}`, `$X`), and the example `plugins/x`. Dated records (`docs/`, changelogs)
keep old paths on purpose and are not in the corpus. The table names the shapes covered, not every shape.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SPAN = re.compile(r"`([^`\n]+)`")
SKIP_CHARS = set("<>*{}$[]\\")
EXAMPLES = {"plugins/x"}
SKILL_RELATIVE = re.compile(r"^(?:scripts|references)/[\w.-]+$")


def corpus(root: Path) -> list[Path]:
    return [p for p in [root / "CLAUDE.md", root / "README.md", *root.glob(".claude/skills/**/*.md"),
                        *root.glob("plugins/*/skills/**/*.md"), *root.glob("plugins/*/agents/*.md"),
                        *root.glob("plugins/*/README.md"), *root.glob(".cursor/rules/**/*.mdc")] if p.is_file()]


def skill_folder(f: Path) -> Path | None:
    """The skill a doc belongs to: the nearest folder up that holds a SKILL.md (a reference sits under it)."""
    for d in (f.parent, *f.parent.parents):
        if (d / "SKILL.md").is_file():
            return d
        if d.name == "skills":
            return None
    return None


def stale_paths(root: Path, files: list[Path]) -> list[str]:
    out = []
    for f in files:
        skill = skill_folder(f)
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            for m in SPAN.finditer(line):
                for word in m.group(1).split():
                    w = word.strip("\"'(),;").rstrip(".:")
                    w = re.sub(r":\d+(?:[-:]\d+)*$", "", w)          # `path:12`, `path:12-14`: the file
                    if not w or SKIP_CHARS & set(w) or w in EXAMPLES:
                        continue
                    if w.startswith("plugins/"):
                        target = root / w
                    elif skill is not None and SKILL_RELATIVE.match(w):
                        target = skill / w
                    else:
                        continue
                    if not target.exists():
                        out.append(f"{f.relative_to(root).as_posix()}:{n}: {w}")
    return out


# ---- the table: one doc line per row ----------------------------------------------------------------------------

ROWS = [
    # (where the line is, the line, flagged?, why this row)
    ("CLAUDE.md", "the model is `plugins/a/tests/test_m.py`", False, "a path that exists: the control"),
    ("CLAUDE.md", "the model is `plugins/a/tests/test_gone.py`", True, "the reported shape: a file that moved away"),
    ("CLAUDE.md", "see `plugins/b/skills/s/SKILL.md`", True, "a whole plugin that moved or was renamed"),
    ("CLAUDE.md", "at `plugins/a/tests/test_m.py:12`", False, "a line suffix names the same file"),
    ("CLAUDE.md", "at `plugins/a/tests/test_gone.py:12-14`", True, "a range suffix on a missing file is still missing"),
    ("CLAUDE.md", "run `python -m pytest plugins/a/tests -q`", False, "a path inside a command is checked too, and here exists"),
    ("CLAUDE.md", "run `python -m pytest plugins/a/nope -q`", True, "the same command naming a folder that is gone"),
    ("CLAUDE.md", "copy `plugins/<mod>/hooks/x.ts`", False, "a placeholder is not a path"),
    ("CLAUDE.md", "every `plugins/*/tests/`", False, "a glob is not a path"),
    ("CLAUDE.md", "e.g. `plugins/x`", False, "the documented example name"),
    ("CLAUDE.md", "on Windows `plugins\\a\\tests`", False, "a backslash form is another platform's spelling, not checked"),
    ("README.md", "`scripts/gone.py` does it", False, "relative in the README: which plugin's scripts is ambiguous"),
    ("README.md", "write `.claude/rules/x.md`", False, "a path in the user's project, not this repository"),
    ("plugins/a/skills/s/SKILL.md", "run `scripts/run.py`", False, "skill-relative, exists in the skill folder"),
    ("plugins/a/skills/s/SKILL.md", "run `scripts/gone.py`", True, "skill-relative, missing from the skill folder"),
    ("plugins/a/skills/s/references/r.md", "see `references/other.md`", True, "a reference resolves against its skill too"),
    ("plugins/a/skills/s/SKILL.md", "``", False, "an empty code span"),
]


@pytest.fixture()
def tree(tmp_path: Path) -> Path:
    for p in ("plugins/a/tests/test_m.py", "plugins/a/skills/s/SKILL.md", "plugins/a/skills/s/scripts/run.py",
              "plugins/a/skills/s/references/r.md"):
        (tmp_path / p).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / p).write_text("x\n", encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("doc,line,flagged,why", ROWS, ids=[r[3] for r in ROWS])
def test_a_doc_line(tree, doc, line, flagged, why):
    f = tree / doc
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(line + "\n", encoding="utf-8")
    assert bool(stale_paths(tree, [f])) is flagged, (why, stale_paths(tree, [f]))


def test_the_corpus_reaches_each_kind_of_doc():
    """A guard on the guard: if a glob rotted, the repository test below would pass on an empty corpus."""
    names = {p.relative_to(ROOT).as_posix() for p in corpus(ROOT)}
    assert {"CLAUDE.md", "README.md", ".claude/skills/fix-issue/SKILL.md", "plugins/auditor/skills/audit/SKILL.md",
            "plugins/inspector/agents/verifier.md", "plugins/inspector/skills/inspect/references/labels.md",
            ".cursor/rules/claudemod.mdc"} <= names


# Cursor rule files are agent-read instructions (README: "Cursor's agent reads `.cursor/rules/claudemod.mdc`"). These
# go through corpus(), not straight to stale_paths(): a file corpus() never selects is never checked.
CURSOR_ROWS = [
    # (rule file, its text, the stale entry expected or None, why this row)
    (".cursor/rules/x.mdc", "see `plugins/a/tests/test_gone.py`\n",
     ".cursor/rules/x.mdc:1: plugins/a/tests/test_gone.py", "the reported shape: a rule naming a missing path"),
    (".cursor/rules/x.mdc", "see `plugins/a/tests/test_m.py`\n", None,
     "the control: the rule is selected and a path that exists is not flagged"),
    (".cursor/rules/sub/y.mdc", "see `plugins/a/tests/test_gone.py`\n",
     ".cursor/rules/sub/y.mdc:1: plugins/a/tests/test_gone.py", "a nested rule folder, which Cursor allows"),
    (".cursor/rules/x.mdc", "---\ndescription: a rule\nalwaysApply: true\n---\n\nsee `plugins/a/tests/test_gone.py`\n",
     ".cursor/rules/x.mdc:6: plugins/a/tests/test_gone.py", "front matter above the line, the shape of a real rule"),
]


@pytest.mark.parametrize("doc,text,expected,why", CURSOR_ROWS, ids=[r[3] for r in CURSOR_ROWS])
def test_a_cursor_rule_is_in_the_corpus(tree, doc, text, expected, why):
    f = tree / doc
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")
    stale = stale_paths(tree, corpus(tree))
    assert stale == ([expected] if expected else []), (why, stale)


def test_live_docs_name_only_paths_that_exist():
    stale = stale_paths(ROOT, corpus(ROOT))
    assert stale == [], "these name a path that is not in the repository (moved or renamed?):\n" + "\n".join(stale)
