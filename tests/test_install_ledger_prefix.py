from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from tests.test_kit_vault_migrate import _plan, bare, events, shapes, vault_migrate

REPO_ROOT = Path(__file__).resolve().parents[1]
KIT_CLI = Path(".basicly/core/kit/tracker/cli.py")
LEDGER = Path(".basicly/ledger")
__all__ = ["bare"]


def _env() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return {**env, "PYTHONPATH": str(REPO_ROOT / "src")}


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=root, env=_env(), text=True, capture_output=True, check=True
    )
    return done.stdout.strip()


def _install(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "basicly.cli", "install", "--technologies", "python"],
        cwd=root,
        env=_env(),
        text=True,
        capture_output=True,
        check=False,
    )


def _kit(root: Path, *args: str) -> dict:
    done = subprocess.run(
        [sys.executable, str(root / KIT_CLI), *args],
        cwd=root,
        env=_env(),
        text=True,
        capture_output=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return json.loads(done.stdout)


def _prefix(root: Path) -> str:
    return json.loads((root / LEDGER / "template.json").read_text(encoding="utf-8"))["prefix"]


def _repository(tmp_path: Path, name: str, origin: str = "") -> Path:
    root = tmp_path / name
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.name", "Test User")
    _git(root, "config", "user.email", "test.user@example.com")
    if origin:
        _git(root, "remote", "add", "origin", origin)
    installed = _install(root)
    assert installed.returncode == 0, installed.stdout + installed.stderr
    assert not (root / ".basicly-tracker.toml").exists()
    return root


def _snapshot(root: Path) -> None:
    _git(root, "add", "-A")
    tree = _git(root, "write-tree")
    commit = _git(root, "commit-tree", tree, "-m", "chore: install basicly and file a record")
    _git(root, "update-ref", "refs/heads/main", commit)


def _create(root: Path, title: str) -> str:
    made = _kit(
        root,
        "create",
        str(LEDGER),
        "--title",
        title,
        "--field",
        "issue_type=task",
        "--description",
        "## Context\nA record filed right after install.",
        "--acceptance",
        "When the record is closed, the tracker shall list it as closed.",
    )
    return made["record"]


def test_create_ready_and_close_work_right_after_install(tmp_path: Path) -> None:
    root = _repository(tmp_path, "My-Project")
    assert _prefix(root) == "myproject"

    record = _create(root, "First record")
    assert record.startswith("myproject-")
    assert record in [row["record"] for row in _kit(root, "ready", str(LEDGER))["records"]]
    evidence = {
        "checks": [
            {
                "criterion": "When the record is closed, the tracker shall list it as closed.",
                "command": ["true"],
                "result": "closed below",
                "exit_code": 0,
            }
        ]
    }
    check = evidence["checks"][0]
    plan = {
        "checks": [{"criterion": check["criterion"], "command": ["true"], "expected": "closed"}]
    }
    _kit(root, "review", str(LEDGER), record, "--evidence", json.dumps(plan))
    _kit(root, "confirm", str(LEDGER), record, "--evidence", json.dumps(evidence))
    _kit(root, "close", str(LEDGER), record, "--reason", "done")

    assert record not in [row["record"] for row in _kit(root, "ready", str(LEDGER))["records"]]
    assert _kit(root, "show", str(LEDGER), record)["status"] == "closed"


def test_the_prefix_comes_from_the_origin_name_and_a_second_clone_shares_it(
    tmp_path: Path,
) -> None:
    root = _repository(tmp_path, "checkout", "https://example.invalid/acme/Widget-Tools.git")
    assert _prefix(root) == "widgettools"
    record = _create(root, "Shared record")
    _snapshot(root)

    second = tmp_path / "second"
    _git(tmp_path, "clone", "-q", str(root), str(second))

    assert _prefix(second) == "widgettools"
    assert _kit(root, "show", str(second / LEDGER), record)["record"] == record


def test_an_install_over_a_set_prefix_keeps_it(tmp_path: Path) -> None:
    root = _repository(tmp_path, "kept")
    _kit(root, "config", str(LEDGER), "set", "prefix", "chosen")

    again = _install(root)

    assert again.returncode == 0, again.stdout + again.stderr
    assert _prefix(root) == "chosen"
    assert "Set the tracker id prefix" not in again.stdout


def test_a_ledger_filed_after_install_moves_to_a_vault_with_its_record_ids(
    tmp_path: Path, bare: Path
) -> None:
    root = _repository(tmp_path, "movable")
    filed = {_create(root, "One"), _create(root, "Two")}
    found = vault_migrate.ledger_events(root / LEDGER)

    vault_migrate.ledger_to_vault(root / LEDGER, _plan(tmp_path, bare))

    landed = [
        e for e in shapes.valid_events(shapes.check(bare, "main")) if e.get("kind") == "ledger"
    ]
    assert {event.record for event in found} == filed
    assert {e["ledger"]["record"] for e in landed} == filed
    assert len(landed) == len(found)
    assert events is vault_migrate.events
