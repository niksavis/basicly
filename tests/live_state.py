from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from basicly import owned_store

_CLONE: Any = owned_store.packaged_kit(owned_store.VAULT_VIEW_KIT_MODULE).vault_clone

STATE_VARIABLE: str = _CLONE.STATE_VARIABLE
AMBIENT_HOME = Path.home()
LIVE_STATE_ROOT: Path = _CLONE.state_root(dict(os.environ), AMBIENT_HOME, windows=os.name == "nt")


def vault_state_root() -> Path:
    return _CLONE.state_root(dict(os.environ), Path.home(), windows=os.name == "nt")
