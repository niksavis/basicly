from __future__ import annotations

import json
import os
import subprocess  # nosec B404
import sys
from pathlib import Path
from typing import Any

from tests.pace_machine import KIT

OWN_HOOK = {"hooks": [{"type": "command", "command": "echo mine"}]}
SETTINGS: dict[str, Any] = {
    "model": "x",
    "statusLine": {"type": "command", "command": "bash ~/line.sh | cat", "padding": 1},
    "hooks": {"UserPromptSubmit": [OWN_HOOK]},
    "name": "é",
}


class Home:
    def __init__(self, root: Path, host: str) -> None:
        self.root, self.host = root, host
        self.folder = root / (".claude" if host == "claude" else ".codex")
        self.folder.mkdir(parents=True)
        self.settings = self.folder / ("settings.json" if host == "claude" else "hooks.json")
        (root / "line.sh").write_text("cat | wc -c\necho second; exit 3\n", encoding="utf-8")
        self.env = {"PATH": os.environ["PATH"], "HOME": str(root)}

    def run(self, *args: str, stdin: bytes = b"") -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(  # nosec B603
            [sys.executable, "-B", "-I", str(KIT / "cli.py"), *args],
            input=stdin,
            capture_output=True,
            env=self.env,
            timeout=30,
            check=False,
        )

    def verb(self, name: str, *more: str) -> subprocess.CompletedProcess[bytes]:
        return self.run(name, "--host", self.host, *more)

    def put(self, value: object, **style: Any) -> None:
        text = json.dumps(value, **{"indent": 2, "ensure_ascii": False, **style}) + "\n"
        self.settings.write_bytes(text.encode())

    def value(self) -> dict[str, Any]:
        return json.loads(self.settings.read_bytes())

    def files(self) -> dict[str, object]:
        found: dict[str, object] = {}
        for path in self.root.rglob("*"):
            name = str(path.relative_to(self.root))
            if path.is_symlink():
                found[name] = path.readlink()
            else:
                found[name] = path.read_bytes() if path.is_file() else "folder"
        return found

    def shell(
        self, command: str, stdin: bytes, shell: str = "sh"
    ) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(  # nosec B603 B607
            [shell, "-c", command],
            input=stdin,
            capture_output=True,
            env=self.env,
            timeout=30,
            check=False,
        )
