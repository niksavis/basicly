from __future__ import annotations

import json
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from tests import test_kit_vault_write as base
from tests.test_kit_vault_share import bare

if TYPE_CHECKING:
    import pytest

__all__ = ["bare"]
hooks = base.vault_write.vault_hooks
_environment = base._environment


def _pushed(cli: Any, repo: Any, capsys: pytest.CaptureFixture[str]) -> tuple[str, float]:
    argv = ["comment", str(repo.ledger), repo.record, "--text", f"note {time.time_ns()}"]
    assert cli.main(argv) == 0
    said = json.loads(capsys.readouterr().out)
    return said["push"], said["push_s"]


def test_a_write_says_if_it_pushed_and_how_long_the_push_took(
    tmp_path: Path, bare: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli = base._load("tracker_cli_push_told", "cli.py")
    repo = base._seeded(tmp_path, bare)
    share = hooks.vault_share
    last = repo.clone.folder / share.SHARED_AT

    sent = _pushed(cli, repo, capsys)
    none = _pushed(cli, repo, capsys)
    last.write_text("0\n", encoding="utf-8")
    with hooks.events.LedgerLock(repo.clone.folder / share.SHARE_LOCK):
        tried = _pushed(cli, repo, capsys)

    assert sent[0] == "sent" and sent[1] > 0
    assert none == ("none", 0.0)
    assert tried[0] == "tried" and tried[1] >= hooks.WRITE_LOCK_WAIT


def test_two_stores_in_one_command_tell_the_push_of_both() -> None:
    sent, tried = {"shared": 2, "took_s": 0.4}, {"skipped": "busy", "took_s": 0.2}

    assert hooks.told({"shared": hooks.both(sent, None)}) == {"push": "sent", "push_s": 0.4}
    assert hooks.told({"shared": hooks.both(sent, tried)}) == {"push": "sent", "push_s": 0.6}
    assert hooks.told({"shared": hooks.both(None, None)}) == {"push": "none", "push_s": 0.0}
    assert hooks.told({}) == {}
