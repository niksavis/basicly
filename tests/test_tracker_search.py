from __future__ import annotations

import json
from typing import TYPE_CHECKING

from basicly import cli
from tests.test_kit_vault_cli_wiring import _hold_the_share_slot
from tests.test_search_callers import CLI, WORDS, _environment, _kit, _run, bare, root

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

__all__ = ["_environment", "bare", "root"]


def test_the_engine_prints_two_lines_for_a_hit_and_how_many_more(
    root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(root)
    kit = _kit(root, WORDS)

    assert cli.main(["tracker", "search", "launcher", "replaced"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert cli.main(["tracker", "search", "--json", WORDS]) == 0
    report = json.loads(capsys.readouterr().out)

    assert lines[0] == "acme-t1  open  2026-11-12  The launcher was replaced"
    assert lines[1] == "    title, 2026-11-12T00:00: The launcher was replaced"
    searched = "17 open and closed records of every project of the vault: acme, other"
    assert lines[-1] == f"5 more; searched {searched}"
    assert len(lines) == 21
    assert report["hits"] == kit["hits"]


def test_the_engine_says_nothing_found_with_exit_0_and_an_error_with_exit_1(
    root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(root)

    assert cli.main(["tracker", "search", "absent"]) == 0
    nothing = capsys.readouterr().out
    assert cli.main(["tracker", "search", "--project", "nowhere", "launcher"]) == 1

    assert nothing.startswith("no record holds absent; searched 17 open and closed records")
    assert "holds no project nowhere" in capsys.readouterr().err


def test_a_line_that_is_not_shared_yet_says_so(
    root: Path,
    tmp_path: Path,
    bare: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(root)
    _hold_the_share_slot(tmp_path, bare)
    noted = _run(root, str(CLI), "comment", ".basicly/ledger", "acme-t1", "a brandnew needle")
    assert noted.returncode == 0, noted.stderr or noted.stdout

    assert cli.main(["tracker", "search", "brandnew"]) == 0

    assert capsys.readouterr().out.splitlines()[0].endswith("(not shared yet)")
