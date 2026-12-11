from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import TYPE_CHECKING

from basicly import __version__, scaffolds
from basicly.cli import cmd_build, cmd_check

if TYPE_CHECKING:
    import pytest


def _repo(tmp_path: Path, installed_version: str | None) -> Path:
    (tmp_path / "basicly.toml").write_text("", encoding="utf-8")
    if installed_version is not None:
        state = tmp_path / ".basicly" / "state" / "install.json"
        state.parent.mkdir(parents=True)
        state.write_text(
            json.dumps({
                "schema_version": 1,
                "basicly_version": installed_version,
                "installed_at": "2026-07-23T00:00:00+00:00",
                "core": {},
            }),
            encoding="utf-8",
        )
    return tmp_path


def test_a_catalog_another_version_installed_is_refused_before_comparing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(_repo(tmp_path, "0.5.1"))

    exit_code = cmd_check(argparse.Namespace())

    err = capsys.readouterr().err
    assert exit_code == 1
    assert "Version skew" in err
    assert "0.5.1" in err and __version__ in err
    assert "basicly install" in err
    assert "Stale generated files detected" not in err, "it compared across versions anyway"


def test_a_matching_version_is_not_refused_for_skew(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(_repo(tmp_path, __version__))

    cmd_check(argparse.Namespace())

    assert "Version skew" not in capsys.readouterr().err


def test_no_install_state_is_not_refused_for_skew(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(_repo(tmp_path, None))

    cmd_check(argparse.Namespace())

    assert "Version skew" not in capsys.readouterr().err


def _tree(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _build_args() -> argparse.Namespace:
    return argparse.Namespace(target=None, verify=False)


def test_a_build_on_a_catalog_another_version_installed_writes_nothing_and_names_the_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path, "0.5.1")
    monkeypatch.chdir(repo)
    before = _tree(repo)

    exit_code = cmd_build(_build_args())

    assert exit_code == 1
    assert _tree(repo) == before
    assert capsys.readouterr().err == (
        f"build: refused, the core catalog was installed by basicly 0.5.1 and this is basicly "
        f"{__version__}; a build would stamp {__version__} into files that the installed "
        "version cannot check. Nothing was written. Build with the installed version: "
        f"uvx --from {scaffolds.wheel_url('0.5.1')} basicly build. "
        "Or upgrade the catalog with: basicly install\n"
    )


def test_a_build_on_a_catalog_of_an_unpublished_version_names_only_the_upgrade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path, "0.5.1.dev3")
    monkeypatch.chdir(repo)
    before = _tree(repo)

    exit_code = cmd_build(_build_args())

    assert exit_code == 1
    assert _tree(repo) == before
    assert capsys.readouterr().err == (
        f"build: refused, the core catalog was installed by basicly 0.5.1.dev3 and this is "
        f"basicly {__version__}; a build would stamp {__version__} into files that the "
        "installed version cannot check. Nothing was written. "
        "Upgrade the catalog with: basicly install\n"
    )


def test_a_build_on_a_catalog_of_the_same_version_is_not_refused_for_skew(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(_repo(tmp_path, __version__))

    cmd_build(_build_args())

    assert "build: refused" not in capsys.readouterr().err
