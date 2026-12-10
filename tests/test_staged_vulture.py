from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import sysconfig
import tomllib
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / ".basicly" / "core" / "hooks" / "check_runner.py"
CI_COMMAND = ["vulture", "--min-confidence", "60", "src", ".scripts"]


def _vulture() -> dict[str, Any]:
    checks = tomllib.loads((ROOT / "basicly.toml").read_text(encoding="utf-8"))["verify"]["checks"]
    return next(check for check in checks if check["name"] == "vulture")


def _runner() -> Any:
    spec = importlib.util.spec_from_file_location("staged_vulture_check_runner", RUNNER)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_vulture_runs_in_the_staged_verify_and_in_full_with_the_ci_command() -> None:
    check = _vulture()

    assert set(check["modes"]) == {"staged", "full"}
    assert check["command"] == CI_COMMAND


def test_a_staged_python_change_under_src_or_scripts_runs_vulture() -> None:
    runner = _runner()

    for path in ("src/basicly/removal_log.py", ".scripts/check_module_size.py"):
        assert "vulture" not in runner.scoped_skips(ROOT, "staged", [path]), path


def test_a_staged_change_outside_its_inputs_skips_vulture() -> None:
    runner = _runner()

    assert "vulture" in runner.scoped_skips(ROOT, "staged", ["docs/reference/cli.md"])
    assert "vulture" in runner.scoped_skips(ROOT, "staged", ["tests/test_removal_log.py"])


MODULE = """from __future__ import annotations

import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Entry:
    kind: str
    branch_deleted: bool = False


def dump(entry: Entry) -> str:
    return json.dumps({READ})
"""
USER = "from pkg.mod import Entry, dump\n\nprint(dump(Entry('x')))\n"


def _toml(check: dict[str, Any]) -> str:
    return "[[verify.checks]]\n" + "".join(
        f"{key} = {json.dumps(value)}\n" for key, value in check.items()
    )


def _staged_verify(tmp_path: Path, read: str) -> subprocess.CompletedProcess[str]:
    basicly = shutil.which("basicly", path=sysconfig.get_path("scripts"))
    assert basicly is not None
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / ".scripts").mkdir()
    (tmp_path / "src" / "pkg" / "mod.py").write_text(MODULE.replace("{READ}", read))
    (tmp_path / "src" / "pkg" / "use.py").write_text(USER)
    (tmp_path / ".scripts" / "tool.py").write_text("print('tool')\n")
    (tmp_path / "basicly.toml").write_text(_toml(_vulture()))
    clean = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    for args in (["init", "-q", "-b", "main"], ["add", "-A"]):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True, env=clean)
    return subprocess.run(
        [basicly, "verify", "--mode", "staged"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": f"{Path(sys.executable).parent}:/usr/bin:/bin", "HOME": str(tmp_path)},
    )


@pytest.mark.skipif(sys.platform == "win32", reason="the PATH join is POSIX")
def test_a_staged_field_read_only_through_asdict_is_refused_by_the_staged_verify(
    tmp_path: Path,
) -> None:
    done = _staged_verify(tmp_path, '{"kind": entry.kind, **asdict(entry)}')

    assert done.returncode != 0
    assert "unused variable 'branch_deleted'" in done.stdout + done.stderr


@pytest.mark.skipif(sys.platform == "win32", reason="the PATH join is POSIX")
def test_the_same_field_read_by_name_passes_the_staged_verify(tmp_path: Path) -> None:
    done = _staged_verify(
        tmp_path, '{"kind": entry.kind, "branch_deleted": entry.branch_deleted, **asdict(entry)}'
    )

    assert done.returncode == 0, done.stdout[-600:]
