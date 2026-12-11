from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.markdownlint_runtime_fixture import REPO_ROOT, provision_markdownlint_double
from tests.test_install_baseline import _install

PROJECTED = (
    ".claude/agents/orchestrator.md",
    ".github/agents/orchestrator.agent.md",
    ".agents/roles/orchestrator.md",
    ".claude/agents/overseer.md",
    ".github/agents/overseer.agent.md",
    ".agents/roles/overseer.md",
    ".claude/CLAUDE.md",
    "AGENTS.md",
)
EXCLUDED_RULES = {"MD013": "basicly-oqfllj4"}
RAGGED_TABLE = "# Control\n\n| a | b |\n|---|---|\n| long cell | x|\n"
LINTER = REPO_ROOT / "node_modules" / ".bin" / "markdownlint-cli2"


def test_every_installed_markdown_file_passes_the_default_markdownlint_rules(
    tmp_path: Path,
) -> None:
    if not LINTER.is_file() or shutil.which("node") is None:
        pytest.fail("markdownlint-cli2 is not installed; run npm ci in the repository")
    provision_markdownlint_double(tmp_path)
    clean = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, env=clean)  # nosec B603 B607
    config = tmp_path / "basicly.toml"
    assert _install(tmp_path).returncode == 0
    config.write_text(
        config.read_text(encoding="utf-8") + "\n[orchestration]\nenabled = true\n", encoding="utf-8"
    )
    assert _install(tmp_path).returncode == 0
    lint_dir = tmp_path / "lint"
    installed = [
        path.relative_to(tmp_path)
        for path in tmp_path.rglob("*.md")
        if "node_modules" not in path.parts
    ]
    assert {Path(name) for name in PROJECTED} <= set(installed)
    for relative in installed:
        (lint_dir / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(tmp_path / relative, lint_dir / relative)
    (lint_dir / "control.md").write_text(RAGGED_TABLE, encoding="utf-8")
    rules = {"default": True, **dict.fromkeys(EXCLUDED_RULES, False)}
    (lint_dir / ".markdownlint-cli2.jsonc").write_text(
        json.dumps({"config": rules}), encoding="utf-8"
    )

    linted = subprocess.run(  # nosec B603
        [str(LINTER), "**/*.md"],
        cwd=lint_dir,
        capture_output=True,
        text=True,
        check=False,
    )

    findings = [line for line in linted.stderr.splitlines() if " error MD" in line]
    assert any(line.startswith("control.md:") and "MD060" in line for line in findings)
    assert [line for line in findings if not line.startswith("control.md:")] == []
