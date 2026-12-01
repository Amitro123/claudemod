"""No live text still sends a reader to the audit's old home (the inspector, up to 0.9.0).

The move to this plugin missed three such places, found by an inspector run on the factory (2026-12-01, lead L26) and
the sweep after it: the README's Cursor instructions (`plugins/inspector/skills/audit`, a folder that no longer exists),
the README's board paragraph, and retro's agent-audit `when_to_use`, which routed audit requests to `/inspector:audit`,
a command no installed plugin has. A skill's routing text pointing nowhere fails silently, so this scans for it.

Dated records keep the old names on purpose: changelogs, `docs/` (reviews, specs, case files), the pre-merge eval
table, and transcript fixtures in retro's tests. The README's one sentence that says where the audit moved is allowed.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OLD = re.compile(r"/inspector:audit\b|inspector:audit-verifier|inspector:auditor|plugins/inspector/skills/audit|"
                 r"inspector's audit")
SUFFIXES = {".md", ".py", ".ts", ".tsx", ".json", ".yml", ".yaml", ".sh"}
SKIP_PARTS = {"docs", "node_modules", "__pycache__", ".git", ".inspector-run"}
SKIP_FILES = {"CHANGELOG.md", "test_no_stale_audit_names.py"}
SKIP_PATHS = {"plugins/inspector/evals/premerge/README.md",   # a dated table of past PRs
              "plugins/retro/tests/test_retro.py",            # transcript fixtures: a past session's skill names
              "plugins/retro/tests/test_board.py"}
ALLOWED_LINE = "Up to inspector 0.9.0 this was `/inspector:audit`"


def test_no_live_text_names_the_audits_old_home():
    hits = []
    for p in ROOT.rglob("*"):
        rel = p.relative_to(ROOT).as_posix()
        if (not p.is_file() or p.suffix not in SUFFIXES or SKIP_PARTS & set(p.relative_to(ROOT).parts)
                or p.name in SKIP_FILES or rel in SKIP_PATHS):
            continue
        for n, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if OLD.search(line) and ALLOWED_LINE not in line:
                hits.append(f"{rel}:{n}: {OLD.search(line).group(0)}")
    assert hits == [], "the audit moved to the auditor plugin; update these:\n" + "\n".join(hits)
