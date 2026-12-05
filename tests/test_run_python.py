from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUN_PYTHON = ROOT / ".basicly/core/hooks/run-python.sh"
NEEDS = "needs Python 3.14 or later"

pytestmark = pytest.mark.skipif(shutil.which("sh") is None, reason="run-python.sh needs sh")


def _run(script: Path, *args: str, path: str | None = None) -> subprocess.CompletedProcess[str]:
    env = {key: value for key, value in os.environ.items() if key != "OS"}
    if path is not None:
        env["PATH"] = path
    return subprocess.run(
        [shutil.which("sh") or "sh", str(RUN_PYTHON), str(script), *args],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )


def _check(tmp_path: Path, body: str) -> Path:
    script = tmp_path / "check.py"
    script.write_text(body, encoding="utf-8")
    return script


def _old_python(tmp_path: Path, code: int) -> str:
    folder = tmp_path / "bin"
    folder.mkdir()
    stub = folder / "python3"
    stub.write_text(f"#!/bin/sh\necho 'SyntaxError: invalid syntax' >&2\nexit {code}\n")
    stub.chmod(0o755)
    return os.pathsep.join([str(folder), str(Path(shutil.which("sh") or "/bin/sh").parent)])


def test_run_python_passes_the_arguments_and_the_exit_code_through(tmp_path: Path) -> None:
    script = _check(tmp_path, "import sys\nprint(sys.argv[1:], sys.flags.utf8_mode)\n")

    done = _run(script, "a b", "$(c)")

    assert (done.returncode, done.stdout, done.stderr) == (0, "['a b', '$(c)'] 1\n", "")


@pytest.mark.parametrize("code", [1, 2, 5])
def test_run_python_shows_a_refusal_with_no_extra_line(tmp_path: Path, code: int) -> None:
    script = _check(
        tmp_path, f"import sys\nprint('own refusal', file=sys.stderr)\nsys.exit({code})\n"
    )

    done = _run(script)

    assert (done.returncode, done.stderr) == (code, "own refusal\n")


@pytest.mark.skipif(sys.platform == "win32", reason="the stub interpreter is a POSIX script")
@pytest.mark.parametrize("code", [1, 126])
def test_run_python_names_the_floor_when_the_interpreter_cannot_parse_or_start(
    tmp_path: Path, code: int
) -> None:
    script = _check(tmp_path, "x = 1\n")

    done = _run(script, path=_old_python(tmp_path, code))

    assert done.returncode == code
    assert done.stderr.splitlines()[0] == "SyntaxError: invalid syntax"
    assert done.stderr.splitlines()[-1].endswith(f"check.py {NEEDS}")


@pytest.mark.skipif(sys.platform == "win32", reason="the PATH holds only the sh folder")
def test_run_python_names_the_interpreters_it_tried(tmp_path: Path) -> None:
    script = _check(tmp_path, "x = 1\n")

    done = _run(script, path=str(tmp_path))

    assert done.returncode == 1
    assert "no Python found (tried py -3.14, python3, python)" in done.stderr


def test_run_python_names_a_missing_script(tmp_path: Path) -> None:
    done = _run(tmp_path / "absent.py")

    assert done.returncode == 1
    assert "absent.py is missing; run basicly install" in done.stderr
