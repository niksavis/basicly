from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from basicly import cli

KEYS = ("promptCacheTtl", "subagentPromptCacheTtl")


def build(root: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    monkeypatch.setattr(cli, "_repo_root", lambda: root)
    assert cli.cmd_permissions_build(argparse.Namespace(codex_user=False)) == 0
    return json.loads((root / ".claude" / "settings.json").read_text(encoding="utf-8"))


def test_an_install_writes_no_cache_lifetime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    written = build(tmp_path, monkeypatch)

    assert "skillListingBudgetFraction" in written
    assert not [key for key in KEYS if key in written]


@pytest.mark.parametrize("value", ["1h", "5m"])
def test_an_upgrade_keeps_a_cache_lifetime_that_is_there(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    path = tmp_path / ".claude" / "settings.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(dict.fromkeys(KEYS, value)), encoding="utf-8")

    written = build(tmp_path, monkeypatch)

    assert {key: written[key] for key in KEYS} == dict.fromkeys(KEYS, value)
