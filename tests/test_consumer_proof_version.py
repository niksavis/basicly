from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
JOBS = yaml.safe_load((ROOT / ".github/workflows/consumer-proof.yml").read_text(encoding="utf-8"))[
    "jobs"
]
PIN = "run: npm install -g @anthropic-ai/claude-code@"
CURL = """#!/bin/sh
echo "$@" > "$CALL"
while [ "$1" != "-o" ]; do shift; done
cp "$SOURCE" "$2"
"""

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="CI workflows require Bash")


def _read(tmp_path: Path, *versions: str) -> tuple[subprocess.CompletedProcess[str], str]:
    source = tmp_path / "source.yml"
    source.write_text("".join(f"{PIN}{version}\n" for version in versions), encoding="utf-8")
    curl = tmp_path / "bin" / "curl"
    curl.parent.mkdir()
    curl.write_text(CURL, encoding="utf-8")
    curl.chmod(0o755)
    output = tmp_path / "output"
    output.touch()
    (step,) = [step for step in JOBS["pick"]["steps"] if step.get("id") == "claude"]
    done = subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", step["run"]],
        env={
            "PATH": f"{curl.parent}{os.pathsep}{os.environ['PATH']}",
            "HANDILY": "c0ffee",
            "RUNNER_TEMP": str(tmp_path),
            "GITHUB_OUTPUT": str(output),
            "SOURCE": str(source),
            "CALL": str(tmp_path / "call"),
        },
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    return done, output.read_text(encoding="utf-8")


@pytest.mark.parametrize("version", ["2.1.346", "2.1.346-beta.1"])
def test_the_proof_takes_the_whole_version_that_handily_names(tmp_path: Path, version: str) -> None:
    done, output = _read(tmp_path, version, "latest", version)

    assert (done.returncode, output) == (0, f"claude={version}\n"), done.stderr
    called = (tmp_path / "call").read_text(encoding="utf-8")
    assert "/niksavis/handily/c0ffee/.github/workflows/basicly-gates.yml" in called


@pytest.mark.parametrize(
    "versions", [(), ("latest",), ("2.1.346", "2.1.332"), ("2.1.346", "2.1.346-beta.1")]
)
def test_the_proof_stops_when_handily_names_no_single_version(
    tmp_path: Path, versions: tuple[str, ...]
) -> None:
    done, output = _read(tmp_path, *versions)

    assert (done.returncode, output) == (1, "")
    assert "exactly one Claude Code version in .github/workflows/basicly-gates.yml" in done.stdout
    for version in versions:
        assert version == "latest" or f"claude-code@{version}" in done.stdout


def test_the_proof_installs_the_version_that_it_read() -> None:
    (install,) = [s for s in JOBS["prove"]["steps"] if "claude-code@" in s.get("run", "")]

    assert JOBS["pick"]["outputs"]["claude"] == "${{ steps.claude.outputs.claude }}"
    assert install["env"] == {"CLAUDE_CODE": "${{ needs.pick.outputs.claude }}"}
    assert install["run"] == 'npm install -g "@anthropic-ai/claude-code@$CLAUDE_CODE"'
