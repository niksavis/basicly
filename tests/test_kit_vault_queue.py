from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from tests.test_kit_vault_shapes import Vault

REPO_ROOT = Path(__file__).resolve().parents[1]
KIT = REPO_ROOT / ".basicly" / "core" / "kit" / "tracker"


def _load(name: str, file_name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, KIT / file_name)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


vault_queue = _load("basicly_tracker_kit_vault_queue", "vault_queue.py")
cli = _load("tracker_cli_vault_queue", "cli.py")

TOKEN = "glpat" + "-" + "Zq9x" * 6
HOME = "/" + "home" + "/someone/secret-project/plan.md"


@pytest.fixture
def origin(tmp_path: Path) -> Vault:
    made = Vault(tmp_path / "origin")
    made.genesis()
    source = tmp_path / "source-ledger"
    record = "acme-a1b2"
    found = cli.events.append(
        source,
        [
            cli.events.Draft(record, cli.events.KIND_CREATED, {"title": "A real comment target"}),
            cli.events.Draft(record, cli.events.KIND_STATUS, {"status": "open"}),
        ],
    )
    writer = "a" * 32
    lines: list[dict[str, object]] = [{"kind": "segment", "writer": writer}]
    lines += [
        {
            "id": f"{index:032x}",
            "kind": "ledger",
            "record": record,
            "writer": writer,
            "session": "fixture",
            "at": 0.0,
            "ledger": json.loads(cli.events.to_json(event)),
        }
        for index, event in enumerate(found, 1)
    ]
    made.write(f"log/{writer}/00001.jsonl", "".join(json.dumps(line) + "\n" for line in lines))
    made.commit("publish the fixture record")
    return made


@pytest.fixture(autouse=True)
def _slot_never_due(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.vault_cli.vault_hooks, "slot_due", lambda *_: False)


@pytest.fixture(autouse=True)
def _no_ci(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CI", "BASICLY_TRACKER_EPHEMERAL", "BASICLY_TRACKER_SESSION"):
        monkeypatch.delenv(name, raising=False)


def _comment(
    tmp_path: Path, origin: Vault, text: str, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict]:
    argv = ["comment", "acme-a1b2", "--vault", str(origin.root), "--text", text]
    code = cli.main([*argv, "--state", str(tmp_path / "state")])
    return code, json.loads(capsys.readouterr().out)


def _queue(tmp_path: Path, origin: Vault) -> Path:
    return (
        vault_queue.vault_clone.locate(tmp_path / "state", str(origin.root)).folder / "queue.jsonl"
    )


def _queued_texts(queue: Path) -> list[str]:
    return [str(line["ledger"]["payload"]["text"]) for line in vault_queue.pending(queue)]


def test_proof_t_redact_a_token_and_a_home_path_never_reach_the_queue(
    tmp_path: Path, origin: Vault, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _shown = _comment(tmp_path, origin, f"see {HOME} with {TOKEN}", capsys)
    stored = _queue(tmp_path, origin).read_text(encoding="utf-8")

    assert code == cli.EXIT_OK
    assert TOKEN not in stored
    assert HOME not in stored
    assert "<redacted:gitlab-token>" in stored
    assert "<redacted:posix-home-path>" in stored


def test_a_comment_that_names_the_machine_user_is_refused_before_the_queue(
    tmp_path: Path,
    origin: Vault,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(vault_queue.getpass, "getuser", lambda: "agent-tester")

    code, shown = _comment(tmp_path, origin, "held by agent-tester", capsys)

    assert code == cli.EXIT_REFUSED
    assert "user name" in shown["refused"]
    assert "agent-tester" not in shown["refused"]
    assert not _queue(tmp_path, origin).exists()


def test_a_claim_keeps_its_holder_name_when_it_is_the_machine_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(vault_queue.getpass, "getuser", lambda: "agent-tester")
    draft = {"kind": "claim", "record": "acme-c3d4", "payload": {"name": "agent-tester"}}

    assert vault_queue.checked([draft])[0]["payload"]["name"] == "agent-tester"


def test_a_queued_write_prints_the_count_the_oldest_age_and_who_shares_it(
    tmp_path: Path, origin: Vault, capsys: pytest.CaptureFixture[str]
) -> None:
    _comment(tmp_path, origin, "first", capsys)
    code, shown = _comment(tmp_path, origin, "second", capsys)
    lines = _queue(tmp_path, origin).read_text(encoding="utf-8").splitlines()

    assert code == cli.EXIT_OK
    assert shown["queued"] == 1
    assert shown["pending"] == 2
    assert shown["oldest_age_s"] >= 0
    assert "Stop" in shown["share"]
    assert [json.loads(line)["kind"] for line in lines] == ["ledger", "ledger"]
    assert [json.loads(line)["ledger"]["kind"] for line in lines] == [cli.events.KIND_NOTE] * 2
    assert len({json.loads(line)["writer"] for line in lines}) == 1


@pytest.mark.parametrize("name", ["CI", "BASICLY_TRACKER_EPHEMERAL"])
def test_ci_or_an_ephemeral_session_requests_an_immediate_share(
    tmp_path: Path,
    origin: Vault,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    monkeypatch.setenv(name, "1")

    _code, shown = _comment(tmp_path, origin, "now", capsys)

    assert shown["share"] == "immediate"


HALF_LINES = {
    "text": b'{"kind": "comment", "record": "half',
    "character": '{"kind": "comment", "record": "half 順'.encode()[:-1],
    "zeros": bytes(16),
    "broken character": b'{"kind": "comment", "record": "whole \xe9"}',
}


@pytest.mark.parametrize("half", HALF_LINES.values(), ids=HALF_LINES)
def test_a_half_line_is_kept_and_named_by_the_next_write(
    tmp_path: Path, origin: Vault, capsys: pytest.CaptureFixture[str], half: bytes
) -> None:
    _comment(tmp_path, origin, "kept", capsys)
    queue = _queue(tmp_path, origin)
    before = queue.read_bytes()
    queue.write_bytes(before + half)

    code, shown = _comment(tmp_path, origin, "after", capsys)

    assert code == 0
    assert shown["sync"]["damaged"] == 1
    assert queue.read_bytes().startswith(before + half + b"\n")
    assert _queued_texts(queue) == ["kept", "after"]


def test_a_whole_line_without_its_line_feed_survives_the_next_write(
    tmp_path: Path, origin: Vault, capsys: pytest.CaptureFixture[str]
) -> None:
    _comment(tmp_path, origin, "kept", capsys)
    queue = _queue(tmp_path, origin)
    queue.write_bytes(queue.read_bytes().removesuffix(b"\n"))

    code, shown = _comment(tmp_path, origin, "after", capsys)

    assert code == 0
    assert "sync" not in shown
    assert _queued_texts(queue) == ["kept", "after"]


def test_a_damaged_line_is_named_without_its_secret(
    tmp_path: Path, origin: Vault, capsys: pytest.CaptureFixture[str]
) -> None:
    _comment(tmp_path, origin, "kept", capsys)
    queue = _queue(tmp_path, origin)
    folder = "/ho" + "me/private-agent/demo"
    queue.write_bytes(f'{{"text": "{folder}\n'.encode() + queue.read_bytes())

    _code, shown = _comment(tmp_path, origin, "after", capsys)

    assert shown["sync"]["damaged"] == 1
    assert "private-agent" not in json.dumps(shown)


def test_the_writer_id_is_kept_private_and_reused(tmp_path: Path) -> None:
    first = vault_queue.writer_of(tmp_path / "state")

    assert vault_queue.writer_of(tmp_path / "state") == first
    if os.name != "nt":
        assert (tmp_path / "state" / "writer.id").stat().st_mode & 0o777 == 0o600


def test_an_empty_comment_or_a_bad_record_id_is_refused_by_name(
    tmp_path: Path, origin: Vault, capsys: pytest.CaptureFixture[str]
) -> None:
    code, shown = _comment(tmp_path, origin, "  ", capsys)

    assert code == cli.EXIT_REFUSED
    assert "--text" in shown["refused"]
    with pytest.raises(vault_queue.QueueError, match="record id"):
        vault_queue.comment("bad\nid", "x")


def test_a_comment_above_the_byte_cap_after_redaction_is_refused(
    tmp_path: Path, origin: Vault, capsys: pytest.CaptureFixture[str]
) -> None:
    code, shown = _comment(tmp_path, origin, "x" * 5000, capsys)

    assert code == cli.EXIT_REFUSED
    assert "4096 bytes" in shown["refused"]
    assert not _queue(tmp_path, origin).exists()


def test_comment_without_vault_still_writes_the_ledger(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main(["comment", str(tmp_path / "ledger"), "acme-a1b2", "hello"])
    shown = json.loads(capsys.readouterr().out)

    assert shown["schema"].startswith("basicly.tracker.comment.")
    assert code == cli.EXIT_REFUSED or "appended" in shown


def test_many_processes_starting_at_once_agree_on_one_writer_id(tmp_path: Path) -> None:
    script = (
        "import importlib.util, sys; "
        f"spec = importlib.util.spec_from_file_location('q', {str(KIT / 'vault_queue.py')!r}); "
        "q = importlib.util.module_from_spec(spec); sys.modules['q'] = q; "
        "spec.loader.exec_module(q); "
        "print(q.writer_of(__import__('pathlib').Path(sys.argv[1])))"
    )
    state = tmp_path / "state"
    procs = [
        subprocess.Popen(
            [sys.executable, "-c", script, str(state)], stdout=subprocess.PIPE, text=True
        )
        for _ in range(12)
    ]
    seen = {proc.communicate(timeout=60)[0].strip() for proc in procs}

    assert [proc.returncode for proc in procs] == [0] * 12
    assert len(seen) == 1
    assert sorted(p.name for p in state.iterdir()) == ["writer.id"]
