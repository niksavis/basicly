from __future__ import annotations

import io
import shlex
import shutil
from pathlib import Path
from typing import Any

import pytest

from basicly import cli as engine
from tests.kit_deployment_helpers import KIT_RELATIVE, REPO_ROOT, _load
from tests.test_kit_vault_cli_wiring import LEDGER, _environment
from tests.test_kit_vault_init import _code_repo, _empty, _git, _run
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


def _ok(capsys: pytest.CaptureFixture[str], *argv: str) -> dict[str, Any]:
    code, shown = _run(list(argv), capsys)
    assert code == 0, shown
    return shown


@pytest.fixture
def first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[Path, str]:
    vault = _empty(tmp_path)
    (tmp_path / "web").mkdir()
    monkeypatch.chdir(_code_repo(tmp_path / "web"))
    _ok(capsys, "vault-init", "--vault", str(vault), "--prefix", "web", "--yes")
    made = _ok(capsys, "create", str(LEDGER), "--title", "Save")
    _ok(capsys, "sync", "--vault", str(vault))
    (tmp_path / "api").mkdir()
    monkeypatch.chdir(_code_repo(tmp_path / "api"))
    return vault, made["record"]


def test_a_second_repository_attaches_and_claims_a_record_of_the_first(
    first: tuple[Path, str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    vault, record = first
    before = _git("rev-parse", "main", cwd=vault)
    monkeypatch.setenv("BASICLY_TRACKER_SESSION", "second")

    shown = _ok(capsys, "vault-init", "--vault", str(vault), "--prefix", "api")

    assert shown["joins"] == "joins an existing vault"
    assert (shown["prefixes"], shown["attached"]) == (["web"], False)
    assert [path.name for path in Path.cwd().iterdir()] == [".git"]

    attached = _ok(capsys, *shlex.split(shown["next"]))

    assert attached["attached"] is True
    assert _git("rev-parse", "main", cwd=vault) == before
    assert join.ledger_freeze.check(Path.cwd() / LEDGER) is not None
    assert _ok(capsys, "claim", str(LEDGER), record)["record"] == record


def test_attaching_refuses_a_prefix_of_the_vault_and_a_repository_that_is_no_vault(
    first: tuple[Path, str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other = _empty(tmp_path, "other.git")
    work = _code_repo(tmp_path)
    who = ("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid")
    _git(*who, "commit", "-q", "--allow-empty", "-m", "code", cwd=work)
    _git("push", "-q", str(other), "HEAD:refs/heads/main", cwd=work)

    for vault, reason in ((first[0], "git pull"), (other, "not a tracker vault")):
        code, shown = _run(
            ["vault-init", "--vault", str(vault), "--prefix", "web", "--yes"], capsys
        )
        assert code == 2
        assert reason in shown["refused"]
    assert [path.name for path in Path.cwd().iterdir()] == [".git"]
