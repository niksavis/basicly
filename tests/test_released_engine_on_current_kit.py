from __future__ import annotations

import importlib
from pathlib import Path

import pytest


@pytest.mark.parametrize("tag", ["v0.60.0", "v0.61.0"])
def test_a_released_engine_writes_through_the_current_kit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tag: str
) -> None:
    scripts = Path(__file__).resolve().parents[1] / ".scripts"
    monkeypatch.syspath_prepend(str(scripts))
    proof = importlib.import_module("tracker_engine_compat")

    report = proof.released_engine_on_current_kit(tag, tmp_path / "released")

    assert report["engine_version"] == tag.removeprefix("v")
    assert report["calls"] > 0
