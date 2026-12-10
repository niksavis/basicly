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
from types import ModuleType
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".scripts" / "check_verify_counts.py"
RUNNER = ROOT / ".basicly" / "core" / "hooks" / "check_runner.py"
ARCHITECTURE = Path("docs") / "architecture" / "architecture.md"


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _check() -> dict[str, Any]:
    checks = tomllib.loads((ROOT / "basicly.toml").read_text(encoding="utf-8"))["verify"]["checks"]
    return next(check for check in checks if check["name"] == "verify-counts")


def _tree(tmp_path: Path, doc: str) -> Path:
    shutil.copy(ROOT / "basicly.toml", tmp_path / "basicly.toml")
    if (ROOT / "basicly.d").is_dir():
        shutil.copytree(ROOT / "basicly.d", tmp_path / "basicly.d")
    (tmp_path / ARCHITECTURE).parent.mkdir(parents=True)
    (tmp_path / ARCHITECTURE).write_text(doc, encoding="utf-8")
    return tmp_path


def _run(tree: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=tree, capture_output=True, text=True, check=False
    )


def test_the_count_check_runs_at_commit_and_in_the_staged_verify() -> None:
    check = _check()

    assert check["modes"] == ["fast", "staged"]
    assert check["command"] == ["uv", "run", "python", ".scripts/check_verify_counts.py"]
    assert {"basicly.toml", "basicly.d/*.toml"} <= set(check["inputs"])


def test_a_staged_verify_configuration_change_selects_the_count_check() -> None:
    runner = _load(RUNNER, "verify_counts_check_runner")

    for mode in ("fast", "staged"):
        for path in ("basicly.toml", "basicly.d/extra.toml", str(ARCHITECTURE)):
            assert "verify-counts" not in runner.scoped_skips(ROOT, mode, [path]), (mode, path)
        assert "verify-counts" in runner.scoped_skips(ROOT, mode, ["src/basicly/cli.py"]), mode


def test_the_architecture_table_matches_the_configuration_on_this_tree(tmp_path: Path) -> None:
    done = _run(_tree(tmp_path, (ROOT / ARCHITECTURE).read_text(encoding="utf-8")))

    assert done.returncode == 0, done.stderr


def test_a_mode_count_left_stale_is_refused_and_named(tmp_path: Path) -> None:
    doc = (ROOT / ARCHITECTURE).read_text(encoding="utf-8")
    gate = _load(SCRIPT, "check_verify_counts")
    staged = gate.counts(ROOT)["staged"]
    stale = doc.replace(f"| staged | {staged} |", f"| staged | {staged - 1} |", 1)
    assert stale != doc

    done = _run(_tree(tmp_path, stale))

    assert done.returncode == 1
    assert f"staged: the table says {staged - 1}, the configuration has {staged}" in done.stderr


def test_a_stale_total_is_refused_and_named(tmp_path: Path) -> None:
    doc = (ROOT / ARCHITECTURE).read_text(encoding="utf-8")
    gate = _load(SCRIPT, "check_verify_counts")
    total = gate.total(ROOT)
    stale = doc.replace(
        f"declares {total} checks in total", f"declares {total + 1} checks in total", 1
    )
    assert stale != doc

    done = _run(_tree(tmp_path, stale))

    assert done.returncode == 1
    assert f"total: the text says {total + 1}, the configuration has {total}" in done.stderr


TABLE = """# Architecture

### 36.2 The verify pipeline

| Mode | Checks | Where it runs |
| --- | --- | --- |
| fast | 1 | the pre-commit hook |
| full | 0 | continuous integration |
| staged | {staged} | basicly verify |

The configuration declares 1 checks in total.

## 37 Next
"""


def _toml(check: dict[str, Any]) -> str:
    lines = [f"{key} = {json.dumps(value)}" for key, value in check.items()]
    return "[[verify.checks]]\n" + "\n".join(lines) + "\n"


def _staged_verify(tmp_path: Path, staged: int) -> subprocess.CompletedProcess[str]:
    basicly = shutil.which("basicly", path=sysconfig.get_path("scripts"))
    assert basicly is not None
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env["UV_PYTHON"] = sys.executable
    git = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid"]
    subprocess.run([*git, "init", "-q", "-b", "main"], cwd=tmp_path, check=True, env=env)
    subprocess.run(
        [*git, "commit", "-q", "--allow-empty", "-m", "start"], cwd=tmp_path, check=True, env=env
    )
    (tmp_path / ".scripts").mkdir()
    shutil.copy(SCRIPT, tmp_path / ".scripts" / SCRIPT.name)
    (tmp_path / "basicly.toml").write_text(_toml(_check()), encoding="utf-8")
    (tmp_path / ARCHITECTURE).parent.mkdir(parents=True)
    (tmp_path / ARCHITECTURE).write_text(TABLE.format(staged=staged), encoding="utf-8")
    subprocess.run([*git, "add", "-A"], cwd=tmp_path, check=True, env=env)
    return subprocess.run(
        [basicly, "verify", "--mode", "staged"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


def test_the_staged_verify_refuses_a_stale_count_and_names_it(tmp_path: Path) -> None:
    done = _staged_verify(tmp_path, staged=2)

    assert done.returncode == 1, done.stdout[-600:]
    assert "staged: the table says 2, the configuration has 1" in done.stdout + done.stderr


def test_the_staged_verify_passes_when_the_counts_match(tmp_path: Path) -> None:
    done = _staged_verify(tmp_path, staged=1)

    assert done.returncode == 0, done.stdout[-600:]
    assert "verify-counts: PASS" in done.stdout
