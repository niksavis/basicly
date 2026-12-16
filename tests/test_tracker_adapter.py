from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from basicly import kit_namespace, tracker
from tests import flipped_tracker

if TYPE_CHECKING:
    import pytest


def test_export_comment_texts_reads_only_well_formed_comments() -> None:
    record = {
        "id": "b-1",
        "comments": [{"text": "first"}, {"author": "niksa"}, "not a row", {"text": 7}],
    }
    assert tracker.export_comment_texts(record) == ["first"]
    assert tracker.export_comment_texts({"id": "b-2"}) == []


def test_all_records_is_empty_without_a_ledger(tmp_path: Path) -> None:
    assert tracker.all_records(tmp_path) == []


def test_all_records_reads_the_kit_folder_as_often_for_many_records_as_for_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = flipped_tracker.flipped_repo(tmp_path)
    flipped_tracker.seed(repo, "b-1", title="one")
    asked: list[Path] = []
    snapshot = kit_namespace.snapshot

    def counted(directory: Path) -> kit_namespace.Namespace:
        asked.append(directory)
        return snapshot(directory)

    monkeypatch.setattr(kit_namespace, "snapshot", counted)
    assert len(tracker.all_records(repo)) == 1
    for_one = len(asked)
    for number in range(2, 6):
        flipped_tracker.seed(repo, f"b-{number}", title="more")
    asked.clear()

    assert len(tracker.all_records(repo)) == 5
    assert len(asked) == for_one


def test_no_module_outside_the_seam_unwraps_a_record_itself() -> None:

    unwrap = "data[0] if isinstance(data, list)"
    root = Path(__file__).parent.parent / "src" / "basicly"
    offenders = [
        path.name
        for path in sorted(root.glob("*.py"))
        if path.name != "tracker.py" and unwrap in path.read_text(encoding="utf-8")
    ]
    assert offenders == []
