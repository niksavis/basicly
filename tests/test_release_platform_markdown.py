from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from basicly import macos_gate, release

REPO_ROOT = Path(__file__).parent.parent
CLI = REPO_ROOT / "node_modules" / "markdownlint-cli2" / "markdownlint-cli2-bin.mjs"
URL = "https://github.com/o/r/actions/runs/7"
RELEASE = "f" * 40
CHANGELOG = """# Changelog

## [Unreleased]

This release changes one thing for a user.

### Added

- A new command (app-1).

## v0.1.0 - 2026-01-01

- First release.
"""


def _query(conclusion: str) -> macos_gate.Query:
    run = {
        "databaseId": 7,
        "event": "schedule",
        "createdAt": "2026-12-10T03:17:00Z",
        "url": URL,
        "headSha": "a" * 40,
    }
    job = {"name": "Consumer hooks on macos-latest", "status": "completed"}

    def answer(argv: list[str]) -> str | None:
        if argv[:2] == ["run", "list"]:
            return json.dumps([run] if "compatibility.yml" in argv else [])
        return json.dumps({"jobs": [{**job, "conclusion": conclusion}]})

    return answer


@pytest.mark.parametrize("conclusion", ["success", "failure"])
def test_the_platform_checks_section_of_a_cut_passes_markdownlint(
    tmp_path: Path, conclusion: str
) -> None:
    node = shutil.which("node")
    if node is None or not CLI.is_file():
        pytest.skip("markdownlint-cli2 is not installed; CI installs it before the tests")
    workflow = tmp_path / macos_gate.WORKFLOW
    workflow.parent.mkdir(parents=True)
    workflow.write_text("        os: [ubuntu-latest, macos-latest]\n", encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
    shutil.copy(REPO_ROOT / ".markdownlint-cli2.yaml", tmp_path)
    text = macos_gate.note(tmp_path, RELEASE, _query(conclusion))
    assert text is not None
    assert URL in text

    release._record_platform(tmp_path, text)

    written = (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "### Platform checks" in written
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    done = subprocess.run(
        [node, str(CLI), "CHANGELOG.md"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    assert done.returncode == 0, done.stdout + done.stderr
