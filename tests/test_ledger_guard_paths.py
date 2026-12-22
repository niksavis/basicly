from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests import ledger_guard


@pytest.mark.parametrize("python_resolver", [False, True])
@pytest.mark.parametrize("access", ["direct", "relative", "alias", "renamed", "missing"])
def test_guard_refuses_live_reads_through_current_paths(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    python_resolver: bool,
    access: str,
) -> None:
    if python_resolver:
        monkeypatch.setattr(ledger_guard, "_RESOLVE", os.path.realpath)
    root = tmp_path / "ledger"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    allowed = tmp_path / "allowed"
    allowed.write_text("allowed")
    (root / "events-0001.jsonl").write_text("protected")
    target = root / "events-0001.jsonl"
    if access == "relative":
        monkeypatch.chdir(tmp_path)
        target = Path("ledger") / target.name
    elif access in {"alias", "missing"}:
        alias = tmp_path / "alias"
        directory_link(alias, root)
        target = alias / ("missing.jsonl" if access == "missing" else target.name)
    elif access == "renamed":
        target = outside / "events-0001.jsonl"
        target.write_text("protected")
        assert target.read_text() == "protected"
    with ledger_guard.independent_of(root, "path-control"):
        if access == "renamed":
            outside.rename(root / "moved")
            directory_link(outside, root / "moved")
        assert allowed.read_text() == "allowed"
        with pytest.raises(pytest.fail.Exception, match="path-control reads the live ledger"):
            target.read_text()


@pytest.mark.parametrize("fork", [False, True])
def test_the_flag_folder_lives_as_long_as_the_process_that_made_it(
    tmp_path: Path, fork: bool
) -> None:
    if fork and not hasattr(os, "fork"):
        pytest.skip("this platform has no fork")
    program = "import os, sys\nfrom tests import ledger_guard\n"
    if fork:
        program += "child = os.fork()\nif not child:\n    sys.exit()\nos.waitpid(child, 0)\n"
    program += "print(ledger_guard._FLAGS.is_dir(), ledger_guard._FLAGS)\n"
    folder = dict.fromkeys(("TMPDIR", "TEMP", "TMP"), str(tmp_path))
    done = subprocess.run(
        [sys.executable, "-c", program],
        cwd=Path(__file__).parents[1],
        env={**os.environ, **folder},
        capture_output=True,
        text=True,
        check=True,
    )

    assert done.stdout.startswith(f"True {tmp_path}")
    assert list(tmp_path.iterdir()) == []


def directory_link(alias: Path, target: Path) -> None:
    try:
        alias.symlink_to(target, target_is_directory=True)
    except OSError as error:
        if os.name == "nt" and error.winerror == 1314:
            pytest.skip("Windows symlink privilege is unavailable")
        raise
