from __future__ import annotations

import json
import shlex
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_cli_wiring import (
    LEDGER,
    _clone,
    _environment,
    _hold_the_share_slot,
    _kit,
    _repo,
    _report,
    cli,
    vault_queue,
)
from tests.test_kit_vault_share import bare

__all__ = ["_environment", "bare"]

FORMS = {
    "child": ["--title", "child"],
    "update": ["--field", "priority=2"],
    "close": ["--reason", "done"],
    "review": ["--evidence", "{}"],
    "confirm": ["--evidence", "{}"],
    "comment": ["a useful note"],
    "dep": ["acme-other", "--type", "blocks"],
    "undep": ["acme-other", "--type", "blocks"],
    "reparent": ["acme-other"],
    "delete": [],
    "assign": ["--to", "sam"],
    "claim": [],
    "unassign": [],
    "resolve": [],
    "acknowledge-loss": ["--sequence", "1", "--reason", "lost", "--evidence", "proof"],
    "mark-ready": [],
}
REFUSED = frozenset({"assign", "resolve", "acknowledge-loss", "delete"})


def test_every_record_write_form_is_in_the_vault_contract_population() -> None:
    assert set(FORMS) == set(cli._WRITES)


@pytest.mark.parametrize("verb", sorted(REFUSED))
@pytest.mark.parametrize("pending", [False, True])
def test_an_unsupported_vault_ledger_write_refuses_without_changing_any_local_file(
    tmp_path: Path, bare: Path, verb: str, pending: bool
) -> None:
    root = _repo(tmp_path, bare)
    if pending:
        _hold_the_share_slot(tmp_path, bare)
    created = _kit(root, "create", LEDGER, "--title", "vault born")
    assert created.returncode == 0, created.stdout + created.stderr
    record = _report(created)["record"]
    clone = _clone(tmp_path, bare)
    queue = clone.folder / vault_queue.QUEUE_NAME
    before_queue = queue.read_bytes() if queue.exists() else b""
    before_ledger = {p.name: p.read_bytes() for p in (root / LEDGER).iterdir() if p.is_file()}

    done = _kit(root, verb, LEDGER, record, *FORMS[verb])

    assert done.returncode == 1, done.stdout + done.stderr
    refused = _report(done)["refused"]
    assert verb in refused and record in refused
    assert "ledger" in refused
    assert "\n" not in refused and str(tmp_path) not in refused
    assert (queue.read_bytes() if queue.exists() else b"") == before_queue
    assert {
        p.name: p.read_bytes() for p in (root / LEDGER).iterdir() if p.is_file()
    } == before_ledger
    remedy = refused.split("run `", 1)[1].split("`", 1)[0]
    argv = shlex.split(remedy)
    if verb == "delete":
        args = cli.arguments.parser().parse_args(argv)
        assert args.command == "close" and args.resolution == "cancelled"
        assert args.record == [record]
    else:
        args = cli.vault_arguments.FORMS[argv[0]]().parse_args([*argv, "--vault", "vault.git"])
        if verb == "assign":
            assert args.command == "claim-vault" and args.record == record
        else:
            assert args.command == "fsck-vault" and args.repair
    assert "nothing was written" in refused


def _children_of_two_machines(
    tmp_path: Path, vault: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[list[str], dict[str, Any], dict[str, Any]]:
    monkeypatch.chdir(_repo(tmp_path, vault))

    def run(machine: str, *argv: str) -> dict[str, Any]:
        monkeypatch.setenv("BASICLY_TRACKER_STATE", str(tmp_path / machine))
        code = cli.main(list(argv))
        shown = capsys.readouterr()
        assert code == 0, shown.out + shown.err
        return json.loads(shown.out)

    sync = ("sync", "--vault", str(vault))
    fetch = ("fetch", "--vault", str(vault))
    parent = run("m1", "create", LEDGER, "--title", "epic", "--field", "issue_type=epic")["record"]
    run("m1", *sync)
    run("m2", *fetch)
    made = [
        run(machine, "child", LEDGER, parent, "--title", f"child of {machine}")["record"]
        for machine in ("m1", "m2")
    ]
    run("m1", *sync)
    run("m2", *sync)
    run("m1", *fetch)
    listed = run("m1", "list", LEDGER)
    return made, listed, run("m1", "fsck", "--vault", str(vault))


def test_children_of_two_machines_that_did_not_sync_are_both_in_the_vault(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    made, listed, checked = _children_of_two_machines(tmp_path, bare, monkeypatch, capsys)

    assert len(set(made)) == 2
    assert set(made) <= {row["record"] for row in listed["records"]}
    assert checked["collisions"] == []


def test_the_vault_check_names_two_children_that_got_one_id(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli.commands.ids, "next_child_id", lambda parent, _minted: f"{parent}.7")

    made, _listed, checked = _children_of_two_machines(tmp_path, bare, monkeypatch, capsys)

    assert checked["collisions"] == [{"record": made[0], "titles": ["child of m1", "child of m2"]}]
    monkeypatch.chdir(tmp_path / "repo")
    assert cli.main(["show", LEDGER, made[0]]) == 0
    assert json.loads(capsys.readouterr().out)["conflicts"][0]["values"] == [
        "child of m1",
        "child of m2",
    ]
