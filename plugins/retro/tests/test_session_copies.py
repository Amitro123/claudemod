"""One session, several project folders.

Broken invariant: `candidates()` treats each file under ~/.claude/projects/<project>/ as a whole session. Claude
Code writes a session to the folder of every working directory it ran in, under the same file name (the session
id). A session that started in /work/repo and moved to /work kept its first prompt and calls in
-work-repo/<id>.jsonl, and everything (the same calls included) in -work/<id>.jsonl. `--find --cwd /work/repo`
listed only the fragment, and digesting it read 6 of 235 steps without saying so (a real session, 2026-12-02).

Fixtures are shaped like that real pair: the large copy holds every message of the small one; the lines only the
small copy had were bookkeeping (queue operations and the title), never a message or a call.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from test_retro import Writer  # noqa: F401  (puts the scripts on the path)
import trace as TR  # noqa: E402
import transcript as T  # noqa: E402

SESSION = "511071d6-58c8-57dc-826c-c61de76d8ddd"
LINE = '{"type":"user","sessionId":"%s","uuid":"u%d","message":{"role":"user","content":"step %d"}}\n'


def write(home: Path, cwd: str, name: str, lines: int, age: float = 0.0) -> Path:
    d = home / ".claude" / "projects" / T.project_slug(cwd)
    d.mkdir(parents=True, exist_ok=True)
    f = d / name
    f.write_text("".join(LINE % (SESSION, n, n) for n in range(lines)), encoding="utf-8")
    stamp = time.time() - age
    os.utime(f, (stamp, stamp))
    return f


# (case, copies as (cwd, lines, seconds old), cwd asked, everywhere, which copy is expected)
# Why each case:
# - started-in-subfolder: the reported failure, asked from the folder holding the fragment.
# - asked-from-parent: the other direction; already right, must stay right.
# - everywhere: the listing showed the session twice.
# - fragment-is-newer: the fragment can have the later mtime (its folder was touched last), and --latest takes
#   the newest; size, not age, decides.
# - single-copy: nothing to merge; unchanged.
# - three-folders: a session that moved twice.
CASES = [
    ("started-in-subfolder", [("/work/repo", 6, 0), ("/work", 235, 60)], "/work/repo", False, 1),
    ("asked-from-parent", [("/work/repo", 6, 0), ("/work", 235, 60)], "/work", False, 1),
    ("everywhere", [("/work/repo", 6, 0), ("/work", 235, 60)], None, True, 1),
    ("fragment-is-newer", [("/work/repo", 6, -60), ("/work", 235, 60)], "/work/repo", False, 1),
    ("single-copy", [("/work/repo", 12, 0)], "/work/repo", False, 0),
    ("three-folders", [("/a", 3, 0), ("/a/b", 40, 0), ("/a/b/c", 9, 0)], "/a/b/c", False, 1),
]


@pytest.mark.parametrize("case,copies,cwd,everywhere,expected", CASES, ids=[c[0] for c in CASES])
def test_a_session_is_found_once_at_its_complete_copy(tmp_path, case, copies, cwd, everywhere, expected):
    files = [write(tmp_path, where, f"{SESSION}.jsonl", lines, age) for where, lines, age in copies]
    got = T.candidates(cwd, str(tmp_path), everywhere=everywhere)
    assert got == [files[expected]], case


def test_other_sessions_in_other_projects_stay_out(tmp_path):
    # The merge is by session id only: a different session in another folder is still another project's.
    mine = write(tmp_path, "/work/repo", f"{SESSION}.jsonl", 6)
    write(tmp_path, "/work", "another-session.jsonl", 500)
    assert T.candidates("/work/repo", str(tmp_path)) == [mine]


def test_a_shared_name_that_is_not_a_session_id_is_not_merged(tmp_path):
    # Only UUID names are session ids; two projects' "notes.jsonl" are two transcripts.
    mine = write(tmp_path, "/work/repo", "notes.jsonl", 6)
    write(tmp_path, "/work", "notes.jsonl", 235)
    assert T.candidates("/work/repo", str(tmp_path)) == [mine]
    assert T.partial_copies(mine, str(tmp_path)) == []


def test_same_file_name_in_cursor_transcripts_is_not_merged(tmp_path):
    # Cursor names its own files; a coincidental name is not the same session.
    claude = write(tmp_path, "/work/repo", f"{SESSION}.jsonl", 6)
    cur = tmp_path / ".cursor" / "projects" / T._norm(T.project_slug("/work/repo")) / "agent-transcripts"
    cur.mkdir(parents=True)
    (cur / f"{SESSION}.jsonl").write_text(LINE % (SESSION, 0, 0) * 900, encoding="utf-8")
    assert sorted(T.candidates("/work/repo", str(tmp_path))) == sorted([claude, cur / f"{SESSION}.jsonl"])


def test_find_names_the_partial_copies(tmp_path, capsys, monkeypatch):
    small = write(tmp_path, "/work/repo", f"{SESSION}.jsonl", 6)
    big = write(tmp_path, "/work", f"{SESSION}.jsonl", 235)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert TR.main(["--find", "--everywhere"]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0] == str(big)
    assert f"partial copy of the same session: {small}" in out


# Lead 3 of the inspector run of 2026-12-03: the listing keeps only the largest copy, assuming it holds the others'
# steps. That held on the one real pair seen; whether Claude Code can write copies that differ is not documented. Only
# --find named the other copies, so --latest, or a path given by hand, digested one copy with no word of the rest.
# Rows: --latest (the reported path), a path to the large copy, a path to the fragment, the JSON digest, and a session
# with one copy, whose digest gains no note.

def digest_of(tmp_path, monkeypatch, capsys, argv):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert TR.main(argv) == 0
    return capsys.readouterr().out


@pytest.mark.parametrize("pick,json_out,why", [
    ("latest", False, "reported: --latest named nothing"),
    ("big", False, "a path to the complete copy"),
    ("small", False, "a path to the fragment, which names the larger copy"),
    ("latest", True, "the JSON digest carries the same note"),
])
def test_a_digest_names_the_other_copies_of_its_session(tmp_path, monkeypatch, capsys, pick, json_out, why):
    small = write(tmp_path, "/work/repo", f"{SESSION}.jsonl", 6)
    big = write(tmp_path, "/work", f"{SESSION}.jsonl", 235)
    argv = ["--latest", "--cwd", "/work/repo"] if pick == "latest" else [str(big if pick == "big" else small)]
    out = digest_of(tmp_path, monkeypatch, capsys, argv + (["--json"] if json_out else []))
    other = small if pick != "small" else big
    # The digest masks the session id (a GUID), so the copy is named by its project folder.
    notes = [ln for ln in out.splitlines() if "another copy of this session" in ln]
    assert len(notes) == 1 and other.parent.name in notes[0], (why, notes)


def test_control_a_session_with_one_copy_has_no_note(tmp_path, monkeypatch, capsys):
    only = write(tmp_path, "/work/repo", f"{SESSION}.jsonl", 12)
    out = digest_of(tmp_path, monkeypatch, capsys, [str(only)])
    assert "another copy of this session" not in out
