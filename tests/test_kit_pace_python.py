from __future__ import annotations

import ast
import subprocess  # nosec B404
import sys

import pytest

from tests.pace_machine import KIT

CLI = KIT / "cli.py"
AS_OLDER = (
    "import runpy, sys; sys.version_info = (3, {}, 1, 'final', 0); "
    "sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
)


@pytest.mark.parametrize("name", ["cli.py", "pace_base.py"])
def test_the_first_files_parse_on_an_older_python_so_that_they_can_say_so(name: str) -> None:
    ast.parse((KIT / name).read_text(encoding="utf-8"), feature_version=(3, 9))

    with pytest.raises(SyntaxError):
        ast.parse("try:\n    pass\nexcept A, B:\n    pass\n", feature_version=(3, 9))


def test_the_version_check_is_the_first_module_of_the_kit_that_loads() -> None:
    found = ast.parse(CLI.read_text(encoding="utf-8"))
    names = [
        node.names[0].name if isinstance(node, ast.Import) else node.module or ""
        for node in found.body
        if isinstance(node, ast.Import | ast.ImportFrom)
    ]

    assert next(name for name in names if name.startswith("pace_")) == "pace_base"


@pytest.mark.parametrize("minor", [9, 12])
def test_an_older_python_gets_one_line_with_the_fix(minor: int) -> None:
    done = subprocess.run(  # nosec B603
        [sys.executable, "-c", AS_OLDER.format(minor), str(CLI), "show", "--json"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert (done.returncode, done.stdout) == (1, "")
    (line,) = done.stderr.splitlines()
    assert f"needs Python 3.14 or later, and this is Python 3.{minor}." in line
    assert line.endswith(f"uv run --no-project --python '>=3.14' python {CLI} show --json")
