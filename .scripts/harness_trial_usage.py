from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path


def transcript_tokens(session: str | None, environ: Mapping[str, str] = os.environ) -> int | None:
    if not session:
        return None
    root = Path(environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
    paths = [path for path in root.glob(f"*/{session}.jsonl") if not path.is_symlink()]
    if len(paths) != 1:
        return None
    usage: dict[str, dict[str, object]] = {}
    with paths[0].open(encoding="utf-8") as stream:
        for line in stream:
            event = json.loads(line) if line.strip() else {}
            message = event.get("message") if isinstance(event, dict) else None
            if event.get("type") == "assistant" and isinstance(message, dict):
                counts = message.get("usage")
                key = message.get("id") or event.get("uuid")
                if isinstance(counts, dict) and isinstance(key, str):
                    usage[key] = counts
    names = (
        "input_tokens",
        "output_tokens",
        "cache_read_input_tokens",
        "cache_creation_input_tokens",
    )
    total = sum(
        value
        for counts in usage.values()
        for name in names
        if isinstance(value := counts.get(name), int)
    )
    return total or None
