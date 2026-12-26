from __future__ import annotations

import json
import os
import subprocess  # nosec B404
import sys
import threading
from pathlib import Path
from types import ModuleType

import pytest

from tests import test_kit_vault_cli_wiring as wiring
from tests.test_kit_vault_share import bare
from tests.test_kit_vault_view import _load

__all__ = ["bare"]
_environment = wiring._environment
CLI = wiring.CLI
LEDGER = wiring.LEDGER
git_runner = wiring.vault_clone.git_runner
KEY = "basicly_tracker_kit_lazily"
AT_ONCE = f"""
import importlib.util, sys
spec = importlib.util.spec_from_file_location({KEY!r}, sys.argv[1].replace("cli.py", "lazily.py"))
lazily = sys.modules[{KEY!r}] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lazily)
later = lazily.later
def at_once(name):
    module = later(name)
    module.__file__
    return module
lazily.later = at_once
"""
RUN = "import runpy, sys; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
NAME = "basicly_tracker_kit_probe"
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


@pytest.fixture
def lazily(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    module = _load("lazily_under_test", "lazily.py")
    monkeypatch.setattr(module, "_HERE", tmp_path)
    monkeypatch.setitem(sys.modules, NAME, module)
    del sys.modules[NAME]
    monkeypatch.setitem(sys.modules, "loads_of_probe", [])  # type: ignore[arg-type]
    return module


def _probe(folder: Path, text: str) -> list[str]:
    counted = "import sys\nsys.modules['loads_of_probe'].append(__name__)\n"
    (folder / "probe.py").write_text(counted + text, encoding="utf-8")
    return sys.modules["loads_of_probe"]  # type: ignore[return-value]


def test_a_module_is_loaded_once_when_it_is_used(tmp_path: Path, lazily: ModuleType) -> None:
    loads = _probe(tmp_path, "value = 5\n")
    module = lazily.later("probe")
    assert (loads, lazily.later("probe") is module) == ([], True)

    assert (module.value, module.value, loads) == (5, 5, [NAME])
    assert type(module) is ModuleType


def test_a_module_stays_usable_after_another_one_took_its_name(
    tmp_path: Path, lazily: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    _probe(tmp_path, "value = 5\n")
    module = lazily.later("probe")
    monkeypatch.setitem(sys.modules, NAME, ModuleType(NAME))

    assert module.value == 5


def test_a_module_that_fails_to_load_names_its_own_error_each_time(
    tmp_path: Path, lazily: ModuleType
) -> None:
    _probe(tmp_path, "raise ValueError('the reason')\n")
    module = lazily.later("probe")

    for _ in range(2):
        with pytest.raises(ValueError, match="the reason"):
            _ = module.value


def test_two_threads_see_a_module_only_when_it_is_whole(tmp_path: Path, lazily: ModuleType) -> None:
    loads = _probe(tmp_path, "import time\ntime.sleep(0.05)\nvalue = 5\n")
    module, found = lazily.later("probe"), []
    threads = [threading.Thread(target=lambda: found.append(module.value)) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert (found, loads) == ([5, 5, 5, 5], [NAME])


@pytest.mark.skipif(sys.platform == "win32", reason="the folder names are POSIX names")
@pytest.mark.parametrize(
    "name", ["plain", "a b", "50%", "a#b?c", "d\xe9j\xe0", "a:b;c,d", "x~y_z-1.git", "q\"'\n"]
)
def test_a_folder_address_is_the_one_that_pathlib_gives(tmp_path: Path, name: str) -> None:
    folder = tmp_path / name

    assert git_runner.folder_url(folder) == folder.as_uri()
    assert git_runner.folder_url(Path("/")) == Path("/").as_uri()
