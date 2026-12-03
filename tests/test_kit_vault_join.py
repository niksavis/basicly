from __future__ import annotations

import io
import shutil
from pathlib import Path
from typing import Any

import pytest

from basicly import cli as engine
from tests.kit_deployment_helpers import KIT_RELATIVE, REPO_ROOT, _load
from tests.test_kit_vault_cli_wiring import LEDGER, _environment
from tests.test_kit_vault_init import _code_repo, _empty, _run
from tests.test_kit_vault_init import cli as kit

__all__ = ["_environment"]

join = kit._load("vault_join.py", "basicly_tracker_kit_vault_join")


@pytest.fixture
def project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Path:
    vault = _empty(tmp_path)
    code, shown = _run(["vault-init", "--vault", str(vault), "--yes"], capsys)
    assert code == 0, shown
    root = _code_repo(tmp_path)
    _configure(root, vault)
    monkeypatch.chdir(root)
    return root


def _configure(root: Path, vault: Path) -> None:
    text = join.vault_config.text(vault.as_posix(), "steer")
    (root / ".basicly-tracker.toml").write_text(text, encoding="utf-8")


def _engine(root: Path, dry_run: bool) -> None:
    engine._setup_tracker(root, dry_run=dry_run)


def _installer(root: Path, dry_run: bool) -> None:
    hook: Any = _load(REPO_ROOT / KIT_RELATIVE / "install_hook.py", "vault_join_install_hook")
    hook.ensure_ledger(root, root / LEDGER, dry_run=dry_run, stream=io.StringIO())


@pytest.mark.parametrize("install", [_engine, _installer])
def test_install_connects_a_new_project_to_an_existing_vault(project: Path, install: Any) -> None:
    install(project, True)
    assert not (project / ".basicly").exists()

    install(project, False)

    assert join.ledger_freeze.check(project / LEDGER) == project / ".basicly/ledger-archive"
    assert kit.vault_cli.harness_config(project).prefix == "steer"
    install(project, False)
    assert join.wanted(project / LEDGER) is None


def test_the_harness_names_install_for_a_project_that_is_not_connected(project: Path) -> None:
    with pytest.raises(ValueError, match="run basicly install"):
        kit.vault_cli.harness_config(project)


@pytest.mark.parametrize(
    ("vault", "reason"), [("empty.git", "is empty"), ("broken.git", "cannot read the vault")]
)
def test_install_refuses_an_unusable_vault_before_it_writes(
    project: Path, tmp_path: Path, vault: str, reason: str
) -> None:
    _empty(tmp_path, "empty.git")
    shutil.rmtree(_empty(tmp_path, "broken.git") / "objects")
    _configure(project, tmp_path / vault)

    with pytest.raises(ValueError, match=reason):
        engine._setup_tracker(project)

    assert not (project / ".basicly").exists()


def test_local_history_is_never_connected_without_a_migration(project: Path) -> None:
    (project / LEDGER).mkdir(parents=True)
    (project / LEDGER / "events-0001.jsonl").write_text("{}\n", encoding="utf-8")

    with pytest.raises(ValueError, match="--to-vault --freeze"):
        engine._setup_tracker(project)

    assert (project / LEDGER).is_dir()
