from __future__ import annotations

import importlib.util
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(".basicly/core/kit/tracker")
OLDER = "v0.81.7"


def older_kit(folder: Path) -> Path:
    shown = subprocess.run(
        ["git", "archive", "--format=tar", OLDER, KIT.as_posix()],
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    if shown.returncode:
        pytest.skip(f"the checkout holds no tag {OLDER}")
    folder.mkdir()
    subprocess.run(["tar", "-x", "-C", str(folder)], input=shown.stdout, check=True)
    return folder / KIT


def run(kit: Path, verb: str, clone: Any, state: Path, *more: str) -> int:
    given = [sys.executable, __file__, str(kit), verb, clone.url, str(state), *more]
    return subprocess.run(given, check=False).returncode


def _module(kit: Path, name: str) -> Any:
    key = f"basicly_tracker_kit_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, kit / f"{name}.py")
        assert spec and spec.loader
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


def _die() -> None:
    os.kill(os.getpid(), getattr(signal, "SIGKILL", signal.SIGTERM))


def _stop_before(vault_clone: Any, point: str, half: bool) -> Any:
    vault_copy = vault_clone.vault_copy
    durable, write, unlink = vault_copy.durable, vault_copy.vault_sum.write, Path.unlink

    def stopping(path: Path, text: str, *, append: bool = False) -> None:
        if path.name == point:
            if half:
                durable(path, text[: len(text) // 2], append=append)
            _die()
        durable(path, text, append=append)

    def writing(folder: Path, held: Any) -> None:
        if point == vault_clone.vault_sum.NAME:
            _die()
        write(folder, held)

    def removing(path: Path, missing_ok: bool = False) -> None:
        if point == f"no {path.name}":
            _die()
        unlink(path, missing_ok=missing_ok)

    def running(args: list[str], cwd: Path, **options: Any) -> str:
        if point == "seen" and args[:2] == ["update-ref", vault_clone.SEEN_REF]:
            _die()
        return vault_clone.git_runner.run(args, cwd, **options)

    vault_copy.durable, vault_copy.vault_sum.write = stopping, writing
    mock.patch.object(Path, "unlink", removing).start()
    return running


def main(kit: Path, verb: str, url: str, state: Path, *more: str) -> int:
    vault_claim = _module(kit, "vault_claim")
    vault_clone = vault_claim.vault_clone
    clone = vault_clone.locate(state, url)
    if verb == "claim":
        record, session = more
        ask = vault_claim.Ask(clone, state, record, session, time.time, name="alex kim")
        return vault_claim.claim(ask)["exit"]
    if verb == "rebuild":
        with vault_clone.events.LedgerLock(clone.folder / "fetch"):
            vault_clone.rebuild(clone, vault_clone.git_runner.run, 30.0)
        return 0
    runner = _stop_before(vault_clone, more[0], "half" in more)
    if verb == "stopped fetch":
        vault_clone.fetch(clone, clock=time.time, runner=runner)
    else:
        vault_clone.rebuild(clone, runner, 30.0)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4]), *sys.argv[5:]))
