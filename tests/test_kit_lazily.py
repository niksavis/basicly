from __future__ import annotations

import json
import os
import subprocess  # nosec B404
import sys
from pathlib import Path

import pytest

from tests import test_kit_vault_cli_wiring as wiring
from tests.test_kit_vault_share import bare

__all__ = ["bare"]
_environment = wiring._environment
CLI = wiring.CLI
LEDGER = wiring.LEDGER
git_runner = wiring.vault_clone.git_runner
AT_ONCE = "import importlib.util as u; u.LazyLoader = lambda loader: loader; "
RUN = "import runpy, sys; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
UNUSED = ("urllib.request", "http.client", "ssl", "statistics", "html", "traceback")
WRONG = [
    ["comment", LEDGER, "acme-nothere", "--text", "x"],
    ["comment", LEDGER, "RECORD", "--text", ""],
    ["update", LEDGER, "RECORD", "--status", "nonsense"],
    ["update", LEDGER, "RECORD", "--field", "issue_type=nonsense"],
    ["update", LEDGER, "RECORD", "--if-seq", "0", "--status", "blocked"],
    ["dep", LEDGER, "RECORD", "RECORD"],
    ["dep", LEDGER, "RECORD", "acme-nothere"],
    ["dep", LEDGER, "CHILD", "RECORD", "--type", "nonsense"],
    ["dep", LEDGER, "RECORD", "CHILD"],
    ["reparent", LEDGER, "RECORD", "--parent", "CHILD"],
    ["close", LEDGER, "RECORD", "--reason", "done"],
    ["review", LEDGER, "RECORD", "--evidence", "{}"],
    ["confirm", LEDGER, "RECORD", "--evidence", "{}"],
    ["unassign", LEDGER, "RECORD", "--by", "somebody else"],
    ["claim", LEDGER, "acme-nothere"],
    ["config", LEDGER, "set", "nonsense", "1"],
    ["show", LEDGER, "acme-nothere"],
    ["search", LEDGER],
    ["migrate", LEDGER],
]


def _python(root: Path, *argv: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # nosec B603
        [sys.executable, *argv],
        cwd=root,
        env=dict(os.environ),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def _made(root: Path, *argv: str) -> str:
    return wiring._report(wiring._kit(root, *argv))["record"]


@pytest.fixture
def records(tmp_path: Path, bare: Path) -> tuple[Path, dict[str, str]]:
    root = wiring._repo(tmp_path, bare)
    parent = _made(root, "create", LEDGER, "--title", "Parent", *wiring.SHAPED)
    child = _made(root, "child", LEDGER, parent, "--title", "Child", *wiring.SHAPED)
    _made(root, "dep", LEDGER, child, parent)
    wiring._hold_the_share_slot(tmp_path, bare)
    return root, {"RECORD": parent, "CHILD": child}


def test_a_write_loads_no_module_of_another_command(records: tuple[Path, dict[str, str]]) -> None:
    root, ids = records
    write = ("comment", LEDGER, ids["RECORD"], "--text", "x")
    done = _python(root, "-X", "importtime", str(CLI), *write)
    loaded = {line.rpartition("|")[2].strip() for line in done.stderr.splitlines()}

    assert json.loads(done.stdout)["appended"] is True
    assert {"json", "subprocess"} <= loaded
    assert loaded & set(UNUSED) == set()


def test_a_wrong_input_gets_the_same_refusal_when_a_module_loads_later(
    records: tuple[Path, dict[str, str]],
) -> None:
    root, ids = records
    accepted, different, crashed = [], [], []
    for wrong in WRONG:
        argv = [str(CLI), *(ids.get(word, word) for word in wrong)]
        now, later = _python(root, "-c", AT_ONCE + RUN, *argv), _python(root, "-c", RUN, *argv)
        told = (later.returncode, later.stdout, later.stderr)
        if 0 in {now.returncode, later.returncode}:
            accepted.append(wrong)
        if told != (now.returncode, now.stdout, now.stderr):
            different.append(wrong)
        if "Traceback" in later.stderr or not later.stdout + later.stderr:
            crashed.append(wrong)

    assert (accepted, different, crashed) == ([], [], [])


@pytest.mark.skipif(sys.platform == "win32", reason="the folder names are POSIX names")
@pytest.mark.parametrize(
    "name", ["plain", "a b", "50%", "a#b?c", "d\xe9j\xe0", "a:b;c,d", "x~y_z-1.git", "q\"'\n"]
)
def test_a_folder_address_is_the_one_that_pathlib_gives(tmp_path: Path, name: str) -> None:
    folder = tmp_path / name

    assert git_runner.folder_url(folder) == folder.as_uri()
    assert git_runner.folder_url(Path("/")) == Path("/").as_uri()
