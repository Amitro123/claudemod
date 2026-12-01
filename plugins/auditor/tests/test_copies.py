"""The auditor carries byte-identical copies of two files it does not own.

- `scripts/decide.py`: the inspector's secret masker (`skills/inspect/scripts/decide.py`). `table.py` refuses a row
  that `mask_secrets` would change, so a masker rule the inspector gains and this copy misses would let that secret
  into an audit table. An installed plugin cannot import another plugin's files, hence the copy.
- `scripts/board.py`: retro's board. retro's `test_board.py` checks it; this checks it from this side too, so the
  auditor's own suite notices.
Change the source, copy it over this one (CLAUDE.md, "Files with a required copy").
"""
from __future__ import annotations

from pathlib import Path

import pytest

PLUGINS = Path(__file__).resolve().parents[2]
SCRIPTS = PLUGINS / "auditor" / "skills" / "audit" / "scripts"
COPIES = {
    "decide.py": PLUGINS / "inspector" / "skills" / "inspect" / "scripts" / "decide.py",
    "board.py": PLUGINS / "retro" / "skills" / "board" / "scripts" / "board.py",
}


@pytest.mark.parametrize("name", COPIES)
def test_the_copy_is_identical_to_its_source(name):
    source = COPIES[name]
    assert (SCRIPTS / name).read_bytes() == source.read_bytes(), f"copy {source.relative_to(PLUGINS.parent)} over {name}"


def test_the_table_uses_the_local_masker():
    import importlib.util
    spec = importlib.util.spec_from_file_location("_auditor_table", SCRIPTS / "table.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.MASK is not None and mod.MASK("token ghp_" + "a" * 36) != "token ghp_" + "a" * 36
