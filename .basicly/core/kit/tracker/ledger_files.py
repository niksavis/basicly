from __future__ import annotations

import json
from pathlib import Path

LOG_GLOB = "events-*.jsonl"
PENDING_GLOB = "pending-*.jsonl"
INITIAL_LOG_NAME = "events-0001.jsonl"


def log_paths(directory: Path | str) -> list[Path]:
    return sorted(Path(directory).glob(LOG_GLOB))


def pending_paths(directory: Path | str) -> list[Path]:
    return sorted(Path(directory).glob(PENDING_GLOB))


def ledger_paths(directory: Path | str) -> list[Path]:
    return log_paths(directory) + pending_paths(directory)


def torn_tail(data: bytes) -> bytes:
    tail = data[max(data.rfind(b"\n"), data.rfind(b"\r")) + 1 :]
    text = tail.decode("utf-8", errors="surrogateescape")
    try:
        end = json.JSONDecoder().raw_decode(text)[1]
    except ValueError:
        end = 0
    rest = text[end:]
    return rest.encode("utf-8", errors="surrogateescape") if rest.strip() else b""
