"""The installed artifact, not only the checkout: `claude plugin validate` on the plugin folder.

pytest runs the scripts from the checkout, so a broken manifest, frontmatter or layout could pass every other
test. With the Claude CLI on PATH this validates the package; without it the test skips, unless
INSPECTOR_REQUIRE_PLUGIN_VALIDATE=1 (CI sets it), when a missing CLI is a failure, never a silent pass.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parent.parent


def test_plugin_package_validates() -> None:
    cli = shutil.which("claude")
    if cli is None:
        if os.environ.get("INSPECTOR_REQUIRE_PLUGIN_VALIDATE") == "1":
            pytest.fail("INSPECTOR_REQUIRE_PLUGIN_VALIDATE=1 but the claude CLI is not on PATH: the package was not validated")
        pytest.skip("claude CLI not on PATH; set INSPECTOR_REQUIRE_PLUGIN_VALIDATE=1 to make this a failure")
    p = subprocess.run([cli, "plugin", "validate", str(PLUGIN)], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=180)
    assert p.returncode == 0, f"claude plugin validate failed (rc={p.returncode}):\n{p.stdout[-1500:]}\n{p.stderr[-1500:]}"
