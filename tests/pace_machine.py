from __future__ import annotations

import importlib.util
import io
import json
import os
import subprocess  # nosec B404
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / ".basicly" / "core" / "kit" / "pace"
NOW = 1_800_000_000
HOUR = 3600
DAY = 24 * HOUR


def load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


cli = load(KIT / "cli.py", "basicly_pace_under_test")
Settings = cli.pace_config.Settings


class Machine:
    def __init__(self, root: Path) -> None:
        self.state = root / "state"
        self.codex = root / "codex"
        self.env = {
            "BASICLY_USAGE_SNAPSHOT_DIR": str(self.state),
            "CODEX_HOME": str(self.codex),
            "XDG_CONFIG_HOME": str(root / "config"),
        }

    def document(self, name: str, **fields: object) -> None:
        self.state.mkdir(parents=True, exist_ok=True)
        body = {
            "format": "basicly.usage-snapshot",
            "version": 1,
            "writer": name,
            "written_at": NOW,
            "windows": {},
            **fields,
        }
        (self.state / f"{name}.json").write_text(json.dumps(body), encoding="utf-8")

    def claude(self, five: dict | None = None, seven: dict | None = None) -> None:
        found = {"five_hour": five, "seven_day": seven}
        self.document("statusline", windows={k: v for k, v in found.items() if v is not None})

    def rollout(self, *lines: object, day: str = "2027/01/15", name: str = "a", at: int = NOW):
        folder = self.codex / "sessions" / day
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"rollout-{name}.jsonl"
        text = "".join((x if isinstance(x, str) else json.dumps(x)) + "\n" for x in lines)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (at, at))
        return path

    def show(self, *args: str, now: int = NOW, settings: object = None) -> str:
        out = io.StringIO()
        assert cli.show(cli.parse(["show", *args]), self.env, now, out, settings or Settings()) == 0
        return out.getvalue()

    def host(self, name: str, now: int = NOW, settings: object = None) -> dict:
        shown = json.loads(self.show("--host", name, "--json", now=now, settings=settings))
        assert shown["schema"] == "basicly.pace.v1"
        (only,) = shown["hosts"]
        return only

    def run(self, *args: str, stdin: bytes = b"") -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(  # nosec B603
            [sys.executable, "-I", "-S", str(KIT / "cli.py"), *args],
            input=stdin,
            capture_output=True,
            env={"PATH": "/usr/bin:/bin", **self.env},
            timeout=30,
            check=False,
        )

    def record(self, limits: object, now: int = NOW, session: str | None = None) -> int:
        named = {} if session is None else {"session_id": session}
        body = json.dumps({"model": {"id": "x"}, "rate_limits": limits, **named}).encode()
        return cli.record(body, self.env, now, io.StringIO())


def window(
    used: float, resets: int, *readings: tuple[int, float], read: int = NOW
) -> dict[str, object]:
    marks = [list(r) for r in readings] or [[read, used]]
    return {"used_percentage": used, "resets_at": resets, "read_at": read, "readings": marks}


def limit(used: object, minutes: object = None, resets: object = None) -> dict[str, object]:
    found = {"used_percent": used, "window_minutes": minutes, "resets_at": resets}
    return {key: value for key, value in found.items() if value is not None}


def event(at: int, primary: object, secondary: object = None, **more: object) -> dict[str, object]:
    stamp = datetime.fromtimestamp(at, UTC).isoformat().replace("+00:00", "Z")
    return {
        "timestamp": stamp,
        "type": "event_msg",
        "payload": {
            "type": "token_count",
            "rate_limits": {"primary": primary, "secondary": secondary, **more},
        },
    }
