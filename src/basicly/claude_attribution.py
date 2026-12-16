from __future__ import annotations

import json
from typing import TYPE_CHECKING

from .claude_settings import CLAUDE_SETTINGS_PATH, default_key

if TYPE_CHECKING:
    from pathlib import Path

KEY = "attribution"
OFF = {"commit": "", "pr": "", "sessionUrl": False}
OLD_KEY = "includeCoAuthoredBy"


def default_attribution(repo_root: Path) -> bool:
    path = repo_root / CLAUDE_SETTINGS_PATH
    settings = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    if isinstance(settings, dict) and settings.get(OLD_KEY, False) is not False:
        return False
    return default_key(repo_root, KEY, OFF)
