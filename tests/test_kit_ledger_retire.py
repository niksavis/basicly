from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from tests.test_kit_ledger_freeze import _migration, freeze
from tests.test_kit_vault_share import bare
from tests.test_kit_vault_view import cli

__all__ = ["bare"]

pytestmark = pytest.mark.usefixtures("migration_identity")

MARKER = Path(".basicly/ledger")
ARCHIVE = Path(".basicly/ledger-archive")
EXTRA = ARCHIVE / "differential-baseline.json"


def _git(root: Path, *args: str) -> str:
    identity = ["-c", "user.name=test-holder", "-c", "user.email=test@example.invalid"]
    return subprocess.run(
        ["git", "-C", str(root), *identity, *args],
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _commit(root: Path) -> None:
    _git(root, "add", "-A", ".basicly", ".basicly-tracker.toml")
    _git(root, "commit", "-qm", "tracker files")


def _move(root: Path, state: Path, vault: Path, step: str) -> int:
    asked = ["--prefix", "demo", "--vault", str(vault), "--state", str(state)]
    return cli.main(["migrate", str(root / MARKER), "--to-vault", step, *asked])


@pytest.fixture
def frozen(tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    ledger, state = _migration(tmp_path, bare, monkeypatch)
    root = ledger.parent.parent
    _git(root, "init", "-q", "-b", "main")
    assert _move(root, state, bare, "--freeze") == 0
    (root / EXTRA).write_text("{}\n", encoding="utf-8")
    _commit(root)
    return root, state


def test_retire_removes_a_verified_archive_and_refuses_its_return(
    frozen: tuple[Path, Path], bare: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root, state = frozen
    kept = {p.name: p.read_bytes() for p in (root / ARCHIVE).iterdir() if p.suffix == ".jsonl"}
    (root / ARCHIVE / ".events.lock").touch()
    capsys.readouterr()

    assert _move(root, state, bare, "--retire") == 0

    assert json.loads(capsys.readouterr().out)["retired"] is True
    assert not (root / ARCHIVE).exists()
    assert freeze.check(root / MARKER) == root / ARCHIVE
    (root / ARCHIVE).mkdir()
    (root / ARCHIVE / ".events.lock").touch()
    assert freeze.check(root / MARKER) is not None
    for name, body in kept.items():
        (root / ARCHIVE / name).write_bytes(body)
    with pytest.raises(freeze.FreezeError, match="archive is back"):
        freeze.check(root / MARKER)


def test_retire_refuses_an_archive_that_git_does_not_hold(
    frozen: tuple[Path, Path], bare: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root, state = frozen
    _git(root, "rm", "-rq", "--cached", ARCHIVE.as_posix())
    _git(root, "commit", "-qm", "untrack the archive")
    before = freeze.fingerprint(root / ARCHIVE)
    capsys.readouterr()

    assert _move(root, state, bare, "--retire") == 2

    assert "git does not hold" in json.loads(capsys.readouterr().out)["refused"]
    assert freeze.fingerprint(root / ARCHIVE) == before
    assert not freeze.retired(root / MARKER)


@pytest.fixture
def empty(tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    root = tmp_path / "project"
    (root / ".basicly").mkdir(parents=True)
    state = tmp_path / "state"
    monkeypatch.setenv("BASICLY_TRACKER_STATE", str(state))
    monkeypatch.setenv("BASICLY_TRACKER_SESSION", "freeze-control")
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("BASICLY_TRACKER_EPHEMERAL", raising=False)
    monkeypatch.chdir(root)
    _git(root, "init", "-q", "-b", "main")
    freeze.freeze(root / MARKER, str(bare), "demo", {})
    _commit(root)
    return root, state


def test_retire_removes_the_empty_archive_of_a_project_that_began_on_the_vault(
    empty: tuple[Path, Path], bare: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root, state = empty
    assert [p.name for p in (root / ARCHIVE).iterdir()] == [".keep"]
    (root / ARCHIVE / ".events.lock").touch()
    capsys.readouterr()

    assert _move(root, state, bare, "--retire") == 0

    report = json.loads(capsys.readouterr().out)
    assert report["retired"] is True
    assert report["events"] == 0
    assert not (root / ARCHIVE).exists()
    assert freeze.retired(root / MARKER)
    assert json.loads((root / MARKER).read_text(encoding="utf-8"))["files"] == {}


def test_retire_refuses_an_empty_archive_under_another_prefix(
    empty: tuple[Path, Path], bare: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root, state = empty
    asked = ["--prefix", "other", "--vault", str(bare), "--state", str(state)]
    capsys.readouterr()

    assert cli.main(["migrate", str(root / MARKER), "--to-vault", "--retire", *asked]) != 0

    assert "--prefix must name the vault prefix" in json.loads(capsys.readouterr().out)["refused"]
    assert (root / ARCHIVE / ".keep").is_file()
    assert not freeze.retired(root / MARKER)


def test_retire_refuses_an_empty_marker_whose_archive_holds_another_file(
    empty: tuple[Path, Path], bare: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root, state = empty
    (root / EXTRA).write_text("{}\n", encoding="utf-8")
    _commit(root)
    capsys.readouterr()

    assert _move(root, state, bare, "--retire") != 0

    assert "source holds no events" in json.loads(capsys.readouterr().out)["refused"]
    assert (root / EXTRA).is_file()
    assert not freeze.retired(root / MARKER)
