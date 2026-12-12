from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from basicly import owned_store, owned_write
from tests.test_kit_consumer_install import _wheel
from tests.test_kit_vault_cli_wiring import (
    LEDGER,
    _clone,
    _configure,
    _environment,
    _hold_the_share_slot,
    _kit,
    _owned_repo,
    _repo,
    _report,
    cli,
    vault_queue,
)
from tests.test_kit_vault_share import bare

__all__ = ["_environment", "bare"]

CRITERION = "When the fixture check runs, it shall report the saved result."
TRIGGER = "When a team shares a task, I want to save its progress, so I can complete it."
WORKS = (
    "update",
    "comment",
    "child",
    "dep",
    "undep",
    "reparent",
    "review",
    "confirm",
    "close",
    "mark-ready",
)
PROTOCOL = ("claim", "unassign")
REFUSED = ("assign", "resolve", "acknowledge-loss", "delete")


def test_every_record_write_form_has_one_vault_contract_class() -> None:
    classified = ("create", *WORKS, *PROTOCOL, *REFUSED)

    assert len(classified) == len(set(classified)) == 17
    assert set(classified) == {"create", *cli._WRITES}


def _run(root: Path, *argv: str) -> dict[str, Any]:
    done = _kit(root, *argv)
    assert done.returncode == 0, done.stdout + done.stderr
    shown = _report(done)
    assert isinstance(shown, dict), shown
    return shown


def _create(root: Path, title: str, kind: str = "task") -> str:
    return _run(
        root,
        "create",
        LEDGER,
        "--title",
        title,
        "--field",
        f"issue_type={kind}",
        "--description",
        TRIGGER,
        "--acceptance",
        CRITERION,
    )["record"]


def _review() -> dict[str, Any]:
    return {
        "checks": [
            {
                "criterion": CRITERION,
                "command": [Path(sys.executable).name, "-c", "print('saved result')"],
                "expected": "saved result",
            }
        ]
    }


def _confirm(review: dict[str, Any]) -> dict[str, Any]:
    planned = review["checks"][0]
    actual = subprocess.run(planned["command"], capture_output=True, text=True, check=True)
    assert actual.stdout.strip() == planned["expected"]
    return {
        "checks": [
            {
                "criterion": CRITERION,
                "command": planned["command"],
                "result": actual.stdout,
                "exit_code": actual.returncode,
            }
        ]
    }


@pytest.mark.parametrize("verb", WORKS)
@pytest.mark.parametrize("pending", [False, True])
def test_a_vault_born_record_can_complete_each_ordinary_write_without_local_events(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, verb: str, pending: bool
) -> None:
    monkeypatch.setenv("AI_AGENT", "fixture")
    root = _repo(tmp_path, bare)
    if pending:
        _hold_the_share_slot(tmp_path, bare)
    record = _create(root, "A vault-born task")
    other = _create(root, "A dependency")
    review = _review()
    if verb in {"confirm", "close", "mark-ready"}:
        _run(root, "review", LEDGER, record, "--evidence", json.dumps(review))
    if verb in {"close", "mark-ready"}:
        _run(root, "claim", record)
    if verb == "mark-ready":
        _run(root, "update", LEDGER, record, "--status", "in_progress")
    if verb == "close":
        _run(root, "confirm", LEDGER, record, "--evidence", json.dumps(_confirm(review)))
    if verb == "undep":
        _run(root, "dep", LEDGER, record, other, "--type", "blocks")
    new_parent = other
    if verb == "reparent":
        old_parent = _create(root, "An old parent", "epic")
        _run(root, "dep", LEDGER, record, old_parent, "--type", "parent-child")
        new_parent = _create(root, "A new parent", "epic")
    forms = {
        "update": ["--field", "priority=1"],
        "comment": ["A vault note"],
        "child": ["--title", "A child"],
        "dep": [other, "--type", "blocks"],
        "undep": [other, "--type", "blocks"],
        "reparent": [new_parent],
        "review": ["--evidence", json.dumps(review)],
        "confirm": ["--evidence", json.dumps(_confirm(review) if verb == "confirm" else {})],
        "close": ["--reason", "The fixture check reported the saved result"],
        "mark-ready": [],
    }

    local_before = {p.name: p.read_bytes() for p in (root / LEDGER).iterdir() if p.is_file()}
    written = _run(root, verb, LEDGER, record, *forms[verb])
    assert {
        p.name: p.read_bytes() for p in (root / LEDGER).iterdir() if p.is_file()
    } == local_before
    shown = _run(root, "show", LEDGER, written["record"])

    checks = {
        "update": lambda: shown["fields"]["priority"] == 1,
        "comment": lambda: any(row["text"] == "A vault note" for row in shown["comment_log"]),
        "child": lambda: (
            written["record"].startswith(record + ".")
            and any(edge["id"] == record for edge in shown["dependencies"])
        ),
        "dep": lambda: any(edge["id"] == other for edge in shown["dependencies"]),
        "undep": lambda: not any(edge["id"] == other for edge in shown["dependencies"]),
        "reparent": lambda: (
            [
                edge["id"]
                for edge in shown["dependencies"]
                if edge["dependency_type"] == "parent-child"
            ]
            == [new_parent]
        ),
        "review": lambda: bool(shown["fields"].get("process_review")),
        "confirm": lambda: bool(shown["fields"].get("process_confirmation")),
        "close": lambda: shown["status"] == "closed",
        "mark-ready": lambda: shown["fields"].get("ready_for_delivery") == "ready",
    }
    assert checks[verb](), shown
    ledger = root / LEDGER
    assert not list(ledger.glob("events-*.jsonl"))
    assert not list(ledger.glob("pending-*.jsonl"))


@pytest.mark.parametrize("verb", REFUSED)
def test_a_retired_or_unsupported_vault_write_names_a_real_remedy_and_writes_nothing(
    tmp_path: Path, bare: Path, verb: str
) -> None:
    root = _repo(tmp_path, bare)
    record = _create(root, "A preserved task")
    clone = _clone(tmp_path, bare)
    queue = clone.folder / vault_queue.QUEUE_NAME
    assert queue.is_file()
    before = queue.read_bytes()
    extra = {
        "assign": ["--to", "teammate"],
        "resolve": [],
        "acknowledge-loss": ["--sequence", "1", "--reason", "lost", "--evidence", "proof"],
        "delete": [],
    }

    done = _kit(root, verb, LEDGER, record, *extra[verb])

    assert done.returncode == 1, done.stdout + done.stderr
    refused = _report(done)["refused"]
    assert verb in refused and record in refused
    assert "\n" not in refused
    assert (queue.read_bytes() if queue.exists() else b"") == before
    remedy = shlex.split(refused.split("run `", 1)[1].split("`", 1)[0])
    if verb == "delete":
        parsed = cli.arguments.parser().parse_args(remedy)
        assert parsed.command == "close" and parsed.resolution == "cancelled"
    else:
        parser = cli.vault_arguments.FORMS[remedy[0]]()
        parsed = parser.parse_args([*remedy, "--vault", "vault.git"])
        if verb == "assign":
            assert parsed.command in {"claim-vault", "unassign-vault"}
        else:
            assert parsed.command == "fsck-vault" and parsed.repair


@pytest.mark.parametrize("verb", PROTOCOL)
@pytest.mark.parametrize("pending", [False, True])
def test_a_vault_ledger_alias_preserves_the_native_protocol_report_and_exit(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, verb: str, pending: bool
) -> None:
    root = _repo(tmp_path, bare)
    if pending:
        _hold_the_share_slot(tmp_path, bare)
    record = _create(root, "A claimed task")
    _run(root, "claim", record)
    monkeypatch.setenv("BASICLY_TRACKER_SESSION", "another-session")

    local_before = {p.name: p.read_bytes() for p in (root / LEDGER).iterdir() if p.is_file()}
    native = _kit(root, verb, record)
    alias = _kit(root, verb, LEDGER, record)

    assert {
        p.name: p.read_bytes() for p in (root / LEDGER).iterdir() if p.is_file()
    } == local_before
    assert native.returncode == alias.returncode == 3, (native.stdout, alias.stdout)
    original, forwarded = _report(native), _report(alias)
    assert set(original) == set(forwarded)
    assert _without_timing(original) == _without_timing(forwarded)


def _without_timing(report: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in report.items() if key not in {"timing", "slow"}}


def test_the_alias_comparison_ignores_every_field_the_claim_clock_writes() -> None:
    report: dict[str, Any] = {"record": "acme-1", "timing": {"claim_s": 0.0}}

    cli.claim_timing.add_total(report, time.monotonic() - 1.0)

    assert report["slow"] == ["other_s"]
    assert _without_timing(report) == {"record": "acme-1"}


@pytest.mark.parametrize("form", ["native-comment", "ledger-update"])
def test_an_absent_vault_record_is_named_and_no_event_is_queued(
    tmp_path: Path, bare: Path, form: str
) -> None:
    root = _repo(tmp_path, bare)
    existing = _create(root, "An existing task")
    missing = "acme-missing"
    assert existing != missing
    queue = _clone(tmp_path, bare).folder / vault_queue.QUEUE_NAME
    assert queue.is_file()
    before = queue.read_bytes()
    forms = {
        "native-comment": ["comment", missing, "--text", "A note"],
        "ledger-update": ["update", LEDGER, missing, "--field", "priority=1"],
    }

    done = _kit(root, *forms[form])

    assert done.returncode == 1, done.stdout + done.stderr
    refused = _report(done)["refused"]
    assert missing in refused
    assert "\n" not in refused
    assert queue.read_bytes() == before


@pytest.mark.parametrize(
    ("form", "cause"),
    [
        ("priority", "priority"),
        ("status", "status"),
        ("field", "unread_field"),
        ("dependency", "acme-missing"),
        ("close", "confirmation"),
        ("holder", "assignee"),
        ("start", "claim"),
    ],
)
def test_vault_admission_preserves_the_existing_write_checks_without_queueing(
    tmp_path: Path,
    bare: Path,
    monkeypatch: pytest.MonkeyPatch,
    form: str,
    cause: str,
) -> None:
    monkeypatch.setenv("AI_AGENT", "fixture")
    root = _repo(tmp_path, bare)
    record = _create(root, "A guarded task")
    if form == "close":
        _run(root, "review", LEDGER, record, "--evidence", json.dumps(_review()))
        _run(root, "claim", record)
    queue = _clone(tmp_path, bare).folder / vault_queue.QUEUE_NAME
    assert queue.is_file()
    before = queue.read_bytes()
    forms = {
        "priority": ["update", LEDGER, record, "--field", "priority=9"],
        "status": ["update", LEDGER, record, "--status", "invented"],
        "field": ["update", LEDGER, record, "--field", "unread_field=value"],
        "dependency": ["dep", LEDGER, record, "acme-missing", "--type", "blocks"],
        "close": ["close", LEDGER, record, "--reason", "A premature completion"],
        "holder": ["update", LEDGER, record, "--field", "assignee=teammate"],
        "start": ["update", LEDGER, record, "--status", "in_progress"],
    }

    done = _kit(root, *forms[form])

    assert done.returncode == 1, done.stdout + done.stderr
    assert cause in _report(done)["refused"].lower()
    assert queue.read_bytes() == before


def test_the_engine_completes_a_vault_born_lifecycle_without_local_events(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AI_AGENT", "fixture")
    root = _owned_repo(tmp_path)
    _configure(root, bare)
    other = _create(root, "A task created by the kit")

    record = owned_write.create(
        root,
        ["create", "An engine task", "-t", "task", "-d", TRIGGER, "--acceptance", CRITERION],
    )
    assert record.startswith("acme-") and record != other
    owned_write.append(root, ["update", record, "-p", "1"])
    owned_write.append(root, ["comments", "add", record, "An engine note"])
    owned_write.append(root, ["dep", "add", record, other, "-t", "related"])
    review = _review()
    owned_write.append(root, ["review", record, "--evidence", json.dumps(review)])
    _run(root, "claim", record)
    owned_write.append(root, ["confirm", record, "--evidence", json.dumps(_confirm(review))])
    owned_write.append(root, ["close", record, "--reason", "The saved check passed"])

    shown = _run(root, "show", LEDGER, record)
    assert shown["status"] == "closed" and shown["fields"]["priority"] == 1
    assert any(row["text"] == "An engine note" for row in shown["comment_log"])
    assert any(edge["id"] == other for edge in shown["dependencies"])
    assert not list(owned_store.ledger_dir(root).glob("*.jsonl"))


@pytest.mark.fresh_runtime
def test_the_installed_tracker_completes_the_vault_lifecycle_without_the_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AI_AGENT", "fixture")
    vault = tmp_path / "vault.git"
    subprocess.run(["git", "init", "--bare", "-q", str(vault)], check=True)
    root = _repo(tmp_path, vault)
    wheel = _wheel("tracker", tmp_path / "dist")
    base = ["uvx", "--from", str(wheel)]
    probe = subprocess.run(
        [
            *base,
            "python",
            "-I",
            "-c",
            "import importlib.util; assert importlib.util.find_spec('basicly') is None; "
            "assert importlib.util.find_spec('basicly_tracker') is not None",
        ],
        cwd=root,
        env=dict(os.environ),
        capture_output=True,
        text=True,
        check=False,
    )
    assert probe.returncode == 0, probe.stdout + probe.stderr

    def call(*argv: str) -> dict[str, Any]:
        done = subprocess.run(
            [*base, "basicly-tracker", *argv],
            cwd=root,
            env=dict(os.environ),
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, done.stdout + done.stderr
        return json.loads(done.stdout)

    call("vault-init", "--vault", str(vault), "--yes")
    record = call(
        "create",
        LEDGER,
        "--title",
        "A standalone task",
        "--field",
        "issue_type=task",
        "--description",
        TRIGGER,
        "--acceptance",
        CRITERION,
    )["record"]
    call("update", LEDGER, record, "--field", "priority=1")
    review = _review()
    call("review", LEDGER, record, "--evidence", json.dumps(review))
    call("claim", record)
    call("confirm", LEDGER, record, "--evidence", json.dumps(_confirm(review)))
    call("close", LEDGER, record, "--reason", "The standalone check passed")
    shown = call("show", LEDGER, record)

    assert shown["status"] == "closed" and shown["fields"]["priority"] == 1
    assert not list((root / LEDGER).glob("*.jsonl"))
    assert not (root / "basicly.toml").exists()
    assert not (root / ".basicly" / "core").exists()
