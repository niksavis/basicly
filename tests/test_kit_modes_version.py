from __future__ import annotations

import os
import subprocess  # nosec B404
import sys
from pathlib import Path

import pytest

from tests.test_kit_modes import (
    KIT_ROOT,
    _package,
    _repo,
    _request,
    _user_tool,
    _vendored,
    machine,
    modes,
    tracker,
)

__all__ = ["machine"]


@pytest.fixture(autouse=True)
def _no_kit_module_of_an_earlier_test(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(sys.modules):
        if name.startswith(("basicly_kit_configure_", "basicly_kit_pin_", "basicly_tracker_")):
            monkeypatch.delitem(sys.modules, name)


def _clean_env() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def _files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and path.suffix != ".pyc"
    }


def _refuses_the_new_pin() -> str:
    version = tracker.installer.read_kit_constant(KIT_ROOT / "tracker", "pin.py", "KIT_VERSION")
    return (
        f'test "$(cat .basicly/ledger/.kit-version 2>/dev/null)" = "{version}" || exit 0\n'
        'echo "this ledger pins another tracker" >&2; exit 1'
    )


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in user tool is a POSIX script")
def test_the_vendored_copy_stays_when_the_user_install_refuses_the_pin(
    machine: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bin_dir = _user_tool(
        machine, 'test -d .git || exit 0; echo "this ledger pins another tracker" >&2; exit 1'
    )
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    package = _package()
    root = _repo(machine)
    _vendored(package, root)

    with pytest.raises(SystemExit, match="so the vendored copy was kept"):
        modes.install_mode(package, _request(package, root), sandbox=False)
    assert (root / ".basicly" / "kit" / "tracker" / "cli.py").is_file()


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in user tool is a POSIX script")
@pytest.mark.parametrize("vendored", [False, True], ids=["new-repository", "installed-repository"])
def test_a_refused_version_leaves_every_file_of_the_repository_as_it_was(
    machine: Path, monkeypatch: pytest.MonkeyPatch, vendored: bool
) -> None:
    bin_dir = _user_tool(machine, _refuses_the_new_pin())
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    package = _package()
    root = _repo(machine)
    if vendored:
        _vendored(package, root)
        (root / ".basicly" / "ledger" / ".kit-version").write_text("0.1.0\n", encoding="utf-8")
    before = _files(root)

    with pytest.raises(SystemExit, match="so nothing was written"):
        modes.install_mode(package, _request(package, root), sandbox=False)

    assert _files(root) == before


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in user tool is a POSIX script")
def test_a_redirect_to_another_version_leaves_every_file_as_it_was(
    machine: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli = KIT_ROOT / "tracker" / "cli.py"
    bin_dir = _user_tool(machine, f'exec "{sys.executable}" "{cli}" "$@"')
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    package = _package()
    root = _repo(machine)
    base = machine / "base"
    subprocess.run(["git", "init", "-q", str(base)], env=_clean_env(), check=True)  # nosec B603 B607
    for ledger in (base / ".basicly" / "ledger", root / ".basicly" / "ledger"):
        ledger.mkdir(parents=True)
    (base / ".basicly" / "ledger" / ".kit-version").write_text("0.1.0\n", encoding="utf-8")
    (root / ".basicly" / "ledger" / "redirect").write_text(f"{base}\n", encoding="utf-8")
    before = _files(root)

    with pytest.raises(SystemExit, match="so nothing was written"):
        modes.install_mode(package, _request(package, root), sandbox=False)

    assert _files(root) == before


def _vault_repo(machine: Path, monkeypatch: pytest.MonkeyPatch, ledger: str) -> Path:
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("XDG_STATE_HOME", str(machine / "state"))
    root = _repo(machine)
    vault = machine / "vault.git"
    env = _clean_env()
    for role in ("AUTHOR", "COMMITTER"):
        env |= {f"GIT_{role}_NAME": "fixture", f"GIT_{role}_EMAIL": "fixture@example.invalid"}
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(vault)], env=env, check=True)  # nosec B603 B607
    attach = [str(KIT_ROOT / "tracker" / "cli.py"), "vault-init", "--vault", str(vault)]
    subprocess.run(
        [sys.executable, *attach, "--prefix", "abc", "--yes"], cwd=root, env=env, check=True
    )  # nosec B603
    if ledger != "attached":
        (root / ".basicly").rename(machine / "aside")
    if ledger == "empty":
        (root / ".basicly" / "ledger").mkdir(parents=True)
    return root


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in user tool is a POSIX script")
@pytest.mark.parametrize("ledger", ["attached", "missing", "empty"])
def test_a_vault_repository_takes_an_older_tool_that_accepts_it(
    machine: Path, monkeypatch: pytest.MonkeyPatch, ledger: str
) -> None:
    root = _vault_repo(machine, monkeypatch, ledger)
    bin_dir = _user_tool(machine, _refuses_the_new_pin())
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    package = _package()

    assert modes.install_mode(package, _request(package, root), sandbox=False) == 0

    assert (root / ".basicly" / "ledger").is_file()


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in user tool is a POSIX script")
@pytest.mark.parametrize("ledger", ["attached", "missing", "empty"])
def test_a_tool_that_knows_no_vault_leaves_every_file_as_it_was(
    machine: Path, monkeypatch: pytest.MonkeyPatch, ledger: str
) -> None:
    root = _vault_repo(machine, monkeypatch, ledger)
    bin_dir = _user_tool(machine, "test -d .basicly/ledger")
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    package = _package()
    before = _files(root)

    with pytest.raises(SystemExit, match="so nothing was written"):
        modes.install_mode(package, _request(package, root), sandbox=False)

    assert _files(root) == before
