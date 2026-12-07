from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from tests import live_state


@pytest.mark.skipif(sys.platform == "win32", reason="LOCALAPPDATA names the real state on Windows")
def test_a_test_without_the_live_mark_keeps_the_empty_home_and_its_vault_state() -> None:
    assert Path.home() != live_state.AMBIENT_HOME
    assert live_state.STATE_VARIABLE not in os.environ
    assert live_state.vault_state_root() != live_state.LIVE_STATE_ROOT
    assert live_state.vault_state_root().is_relative_to(Path.home())


@pytest.mark.live_ledger
def test_a_live_ledger_test_reads_the_vault_state_of_the_real_environment() -> None:
    assert os.environ[live_state.STATE_VARIABLE] == str(live_state.LIVE_STATE_ROOT)
    assert live_state.vault_state_root() == live_state.LIVE_STATE_ROOT
