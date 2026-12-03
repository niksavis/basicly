from __future__ import annotations

import os
import time
from pathlib import Path

from basicly import owned_store

LEDGER = Path(".basicly") / "ledger"
ARCHIVE = Path(".basicly") / "ledger-archive"
STATE = owned_store.packaged_kit("vault_clone").state_root(
    os.environ, Path.home(), windows=os.name == "nt"
)


def committed_ledger(root: Path) -> Path:
    ledger = root / LEDGER
    if not ledger.is_file():
        return ledger
    if not owned_store.packaged_kit("ledger_freeze").retired(ledger):
        return root / ARCHIVE
    config = owned_store.packaged_kit("vault_config").load(root)
    view = owned_store.packaged_kit("vault_view")
    clone = owned_store.packaged_kit("vault_clone").locate(STATE, config.vault)
    return Path(view.present(clone, view.Want(config.prefix), clock=time.time))
