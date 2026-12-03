from __future__ import annotations

import time
from pathlib import Path

from basicly import owned_store

LEDGER = Path(".basicly") / "ledger"
ARCHIVE = Path(".basicly") / "ledger-archive"


def committed_ledger(root: Path) -> Path:
    ledger = root / LEDGER
    if not ledger.is_file():
        return ledger
    if not owned_store.packaged_kit("ledger_freeze").retired(ledger):
        return root / ARCHIVE
    return Path(owned_store.packaged_kit("vault_cli").harness_ledger(root, time.time))
