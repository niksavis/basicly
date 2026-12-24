from __future__ import annotations

import json
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from basicly import kit_namespace
from tests.test_kit_vault_view import (
    SHAPED,
    _carry,
    _machine,
    _push,
    bare,
    cli,
    events,
    queries,
    vault_view,
)
from tests.tracker_process_fixture import recorded_review

if TYPE_CHECKING:
    import pytest

__all__ = ["bare"]
vault_pending = queries.vault_pending
ready_store = queries.ready_store
vault_queue = vault_pending.vault_queue
FORMS = ((None, ""), (1, ""), (None, "nobody"))


def _made(tmp_path: Path, capsys: pytest.CaptureFixture[str], titles: list[str]) -> list[Any]:
    source = tmp_path / "source-ledger"
    for title in titles:
        cli.main(["create", str(source), "--prefix", "acme", "--title", title, *SHAPED])
        recorded_review(cli, source, json.loads(capsys.readouterr().out)["record"])
    return [json.loads(events.to_json(e)) for e in events.read_events(source)[0]]


def _forms(result: dict[str, Any]) -> tuple[str, str]:
    return (
        json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False),
        json.dumps(result, ensure_ascii=False),
    )


def _refuse_compute(monkeypatch: pytest.MonkeyPatch) -> None:
    def computed(*_args: Any) -> Any:
        raise AssertionError("a stored ready result was computed again")

    monkeypatch.setattr(queries, "computed_ready", computed)


def test_a_stored_ready_result_equals_the_reference_byte_for_byte(
    tmp_path: Path, bare: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    made = _made(tmp_path, capsys, ["one", "two", "three"])
    records = sorted({line["record"] for line in made})
    _push(tmp_path, bare, "m1", [*_carry(made), {"kind": "claim", "record": records[0]}])
    reader, state = _machine(tmp_path, bare, "reader")
    origin = vault_queue.Origin("s2", False, time.time)
    vault_queue.write(reader, [{"kind": "claim", "record": records[1]}], state=state, origin=origin)
    folders = [
        vault_pending.present(reader, want, clock=time.time)
        for want in (vault_view.Want("acme"), vault_view.Want("acme", all_projects=True))
    ]
    holder = queries.computed_ready(folders[0], None, "")["records"]
    held = next(row["holder"]["name"] for row in holder if row["holder"])
    forms = (*FORMS, (None, held))
    reference = {
        (folder, form): _forms(queries.computed_ready(folder, *form))
        for folder in folders
        for form in forms
    }

    missed = {key: _forms(queries.ready(key[0], *key[1])) for key in reference}
    _refuse_compute(monkeypatch)
    hit = {key: _forms(queries.ready(key[0], *key[1])) for key in reference}

    assert missed == reference
    assert hit == reference
    assert any(
        "sharing" in row for row in json.loads(reference[folders[0], FORMS[0]][0])["records"]
    )
    assert all((folder / ready_store.STORE_NAME).is_file() for folder in folders)


def test_a_moved_view_or_changed_kit_code_computes_the_result_again(
    tmp_path: Path, bare: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    made = _made(tmp_path, capsys, ["one", "two"])
    _push(tmp_path, bare, "m1", _carry(made[: len(made) // 2]))
    reader, _state = _machine(tmp_path, bare, "reader")
    folder = vault_pending.present(reader, vault_view.Want("acme"), clock=time.time)
    before = queries.ready(folder)
    _push(tmp_path, bare, "m2", _carry(made[len(made) // 2 :]))
    later = time.time() + vault_view.FRESH_S
    moved = vault_pending.present(reader, vault_view.Want("acme"), clock=lambda: later)
    computed: list[int] = []
    real = queries.computed_ready
    monkeypatch.setattr(queries, "computed_ready", lambda *a: computed.append(1) or real(*a))

    after = queries.ready(moved)
    monkeypatch.setattr(ready_store, "_CODE", ["another kit"])
    queries.ready(moved)

    assert after["count"] == before["count"] + 1
    assert computed == [1, 1]


def test_two_kits_in_turn_compute_the_ready_result_once_each(
    tmp_path: Path, bare: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _push(tmp_path, bare, "m1", _carry(_made(tmp_path, capsys, ["one", "two"])))
    reader, _state = _machine(tmp_path, bare, "reader")
    folder = vault_pending.present(reader, vault_view.Want("acme"), clock=time.time)
    computed: list[str] = []
    asked = [""]

    def compute(*_args: Any) -> dict[str, object]:
        computed.append(asked[0])
        return {"from": asked[0]}

    monkeypatch.setattr(queries, "computed_ready", compute)

    def turn(kit: str) -> object:
        asked[0] = kit
        monkeypatch.setattr(ready_store, "_CODE", [kit])
        return queries.ready(folder)["from"]

    assert [turn(kit) for kit in ("one", "two") * 5] == ["one", "two"] * 5
    assert computed == ["one", "two"]
    assert [turn(kit) for kit in ("three", "four", "five", "one")] == [
        "three",
        "four",
        "five",
        "one",
    ]
    assert computed == ["one", "two", "three", "four", "five", "one"]


def test_a_ledger_without_a_view_key_stores_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _made(tmp_path, capsys, ["one"])
    source = tmp_path / "source-ledger"

    first = queries.ready(source)

    assert first == queries.computed_ready(source, None, "")
    assert not (source / ready_store.STORE_NAME).exists()


def test_an_unchanged_kit_folder_is_loaded_once_and_a_changed_one_again(tmp_path: Path) -> None:
    kit = tmp_path / "kit"
    kit.mkdir()
    (kit / "one.py").write_text("VALUE = 1\n", encoding="utf-8")

    first = kit_namespace.snapshot(kit)
    again = kit_namespace.snapshot(kit)
    (kit / "one.py").write_text("VALUE = 22\n", encoding="utf-8")
    changed = kit_namespace.snapshot(kit)

    assert again is first
    assert changed is not first
    assert changed.load("one").VALUE == 22
