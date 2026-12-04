from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from basicly import landing_guard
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


def _keep(root: Path) -> None:
    _git(root, "checkout", "main", "--", EXTRA.as_posix())


def _restore_all(root: Path) -> None:
    _git(root, "checkout", "main", "--", ARCHIVE.as_posix())


def _old_marker(root: Path) -> None:
    _git(root, "checkout", "main", "--", MARKER.as_posix())


def _rewrite(key: str, value: object) -> Callable[[Path], None]:
    def apply(root: Path) -> None:
        marker = json.loads((root / MARKER).read_text(encoding="utf-8"))
        marker[key] = value
        (root / MARKER).write_text(json.dumps(marker), encoding="utf-8")

    return apply


def _rebind(root: Path) -> None:
    config = root / ".basicly-tracker.toml"
    config.write_text(config.read_text(encoding="utf-8") + "\n", encoding="utf-8")


def _add_event(root: Path) -> None:
    (root / ARCHIVE).mkdir()
    (root / ARCHIVE / "pending-late.jsonl").write_text("{}\n", encoding="utf-8")


def test_landing_allows_exactly_the_complete_retirement(
    frozen: tuple[Path, Path], bare: Path
) -> None:
    root, state = frozen
    _git(root, "checkout", "-qb", "candidate")
    assert _move(root, state, bare, "--retire") == 0
    _commit(root)
    _git(root, "checkout", "-q", "main")

    assert landing_guard.frozen_tracker_change(root, "main", "candidate") == ""

    _git(root, "merge", "-q", "--ff-only", "candidate")
    _git(root, "checkout", "-qb", "later")
    _rewrite("notice", "changed again")(root)
    _commit(root)
    _git(root, "checkout", "-q", "main")
    assert "frozen tracker data" in landing_guard.frozen_tracker_change(root, "main", "later")


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(_keep, id="partial-deletion"),
        pytest.param(_restore_all, id="marker-only"),
        pytest.param(_old_marker, id="archive-only"),
        pytest.param(_rewrite("files", {}), id="other-digests"),
        pytest.param(_rewrite("vault_digest", "0" * 64), id="other-vault"),
        pytest.param(_rewrite("prefix", "other"), id="other-prefix"),
        pytest.param(_rebind, id="changed-config"),
        pytest.param(_add_event, id="late-event"),
    ],
)
def test_landing_refuses_every_other_change_with_the_retirement(
    frozen: tuple[Path, Path], bare: Path, change: Callable[[Path], None]
) -> None:
    root, state = frozen
    _git(root, "checkout", "-qb", "candidate")
    assert _move(root, state, bare, "--retire") == 0
    change(root)
    _commit(root)
    _git(root, "checkout", "-q", "main")

    reason = landing_guard.frozen_tracker_change(root, "main", "candidate")

    assert "frozen tracker data" in reason
