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


def last_line(data: bytes) -> tuple[int, bytes, bytes]:
    begin = max(data.rfind(b"\n"), data.rfind(b"\r")) + 1
    rest = data[begin:].decode("utf-8", errors="surrogateescape")
    decoder = json.JSONDecoder()
    kept = ""
    while rest := rest.lstrip():
        try:
            end = decoder.raw_decode(rest)[1]
        except ValueError:
            break
        kept += rest[:end] + "\n"
        rest = rest[end:]
    return begin, *(part.encode("utf-8", errors="surrogateescape") for part in (kept, rest))
