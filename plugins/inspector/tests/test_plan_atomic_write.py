"""plan.write_all replaces the plan as a set: a failure part-way leaves the old plan whole (review F8).

The invariant: a reader of plan/ sees the old files or the new ones, never a truncated file or a mixture caused by
an error part-way. A crash between the final renames can still mix old and new files; each file is then whole.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "inspect" / "scripts"))
import plan  # noqa: E402

OLD = {"a.prompt.md": "old a\n", "chunk-1.json": '{"old": 1}\n', "expect.json": '{"old": true}\n'}
NEW = {"a.prompt.md": "new a\n", "chunk-1.json": '{"new": 1}\n', "expect.json": '{"new": true}\n'}


def read_all(run: Path) -> dict[str, str]:
    d = run / "plan"
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(d.iterdir())}


@pytest.fixture()
def run(tmp_path):
    r = tmp_path / "run"
    r.mkdir()
    plan.write_all(str(r), OLD)
    return r


def test_the_new_plan_replaces_the_old_one(run):
    plan.write_all(str(run), NEW)
    assert read_all(run) == NEW


def test_a_failure_while_writing_the_second_file_leaves_the_old_plan_whole(run, monkeypatch):
    calls = {"n": 0}
    real = os.fsync

    def failing(fd):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError(28, "No space left on device")
        return real(fd)
    monkeypatch.setattr(os, "fsync", failing)
    with pytest.raises(OSError):
        plan.write_all(str(run), NEW)
    assert read_all(run) == OLD, "old files untouched, and no temporary file left behind"


def test_no_target_changes_until_every_new_file_is_written(run, monkeypatch):
    """Two phases: write all temporary files, then rename. A reader between the renames of phase two sees whole files."""
    seen = []
    real = os.replace

    def watching(src, dst):
        if not seen:                                       # at the first rename every temp exists, no target changed
            seen.append(read_all(run))
        return real(src, dst)
    monkeypatch.setattr(os, "replace", watching)
    plan.write_all(str(run), NEW)
    first = seen[0]
    assert {k: v for k, v in first.items() if not k.startswith(".")} == OLD
    assert read_all(run) == NEW


def test_a_target_is_never_opened_for_truncating_writes(run, monkeypatch):
    real_open = open
    opened = []

    def spy(file, mode="r", *a, **kw):
        if "w" in mode:
            opened.append(os.path.basename(str(file)))
        return real_open(file, mode, *a, **kw)
    monkeypatch.setattr("builtins.open", spy)
    plan.write_all(str(run), NEW)
    assert opened and not set(opened) & set(NEW), opened


def test_an_unchanged_file_keeps_its_time_and_a_removed_one_goes(run):
    before = (run / "plan" / "expect.json").stat().st_mtime_ns
    plan.write_all(str(run), {"a.prompt.md": "new a\n", "expect.json": OLD["expect.json"]})
    assert (run / "plan" / "expect.json").stat().st_mtime_ns == before
    assert read_all(run) == {"a.prompt.md": "new a\n", "expect.json": OLD["expect.json"]}


def test_a_leftover_temporary_file_from_a_crash_is_cleared_by_the_next_write(run):
    (run / "plan" / ".a.prompt.md.tmp-999").write_text("half", encoding="utf-8")
    plan.write_all(str(run), NEW)
    assert read_all(run) == NEW


def test_links_are_still_refused(run):
    link = run / "plan" / "evil.prompt.md"
    try:
        os.symlink(run / "plan" / "expect.json", link)
    except (OSError, NotImplementedError):
        pytest.skip("no symlinks here")
    with pytest.raises(plan.Invalid):
        plan.write_all(str(run), {**NEW, "evil.prompt.md": "x\n"})
    assert (run / "plan" / "expect.json").read_text(encoding="utf-8") == OLD["expect.json"]
