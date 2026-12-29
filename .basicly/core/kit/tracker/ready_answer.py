from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import runpy
import stat
import sys
import time
import zlib
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

VERB = "ready"
FOLDER = "answers"
FORM = 1
FRESH_S = 30.0
SETTLED_NS = 100_000_000
KEPT_S = 86_400.0
STARTS_WITH = ("BASICLY", "XDG_", "HOME", "USERPROFILE", "LOCALAPPDATA", "GIT_")
LASTS_S = 60.0
SLOW_S = 1.0
SECOND = "SECOND_LOOK"
MODULES = "basicly_tracker"
FETCHED_NAME = "fetched"
TOP_NAMES = (".basicly-tracker.toml", ".git")
AGE = "the tracker view is {:.0f} s old"
_HERE = str(Path(__file__).absolute().parent)


def _files() -> Any:
    name = "basicly_tracker_kit_ledger_files"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(_HERE) / "ledger_files.py")
        if spec is None or spec.loader is None:
            raise ImportError("tracker lacks ledger_files.py")
        sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[name])
    return sys.modules[name]


def state(path: str) -> list[int] | None:
    try:
        at = Path(path).stat()
    except OSError:
        return None
    return [
        at.st_dev,
        at.st_ino,
        at.st_size,
        at.st_mtime_ns,
        at.st_ctime_ns,
        stat.S_IFMT(at.st_mode),
    ]


class Watch:
    def __init__(self) -> None:
        self.inputs: dict[str, list[int] | None] = {}
        self.on, self.doubt, self.wrote = True, False, False
        self.begun = time.monotonic()

    def see(self, path: str) -> None:
        full = Path(path).absolute()
        for one in (str(full), str(full.parent)):
            if one not in self.inputs:
                self.inputs[one] = state(one)

    def look_up(self, start: Path) -> None:
        for folder in (start, *start.parents):
            if not folder.exists():
                self.inputs[str(folder)] = None
            named = [str(folder / name) for name in TOP_NAMES]
            absent = [name for name in named if not Path(name).exists()]
            self.inputs |= dict.fromkeys(absent)
            if absent != named:
                return

    def __call__(self, event: str, args: tuple[Any, ...]) -> None:
        if not self.on:
            return
        if event in ("subprocess.Popen", "os.posix_spawn", "os.fork", "socket.connect"):
            self.doubt = True
        elif event == "os.rename":
            self.wrote = True
        elif event in ("open", "os.listdir", "os.scandir"):
            path = args[0] if args else None
            if isinstance(path, (str, bytes, os.PathLike)):
                name = os.fsdecode(path)
                if not name.endswith((".py", ".pyc", ".so")) and name != os.devnull:
                    self.see(name)

    def unchanged(self, started: int) -> bool:
        return not self.doubt and all(
            state(path) == held and (held is None or max(held[3:5]) < started - SETTLED_NS)
            for path, held in self.inputs.items()
        )


_WATCHED: list[tuple[Watch, Path, list[Any], int]] = []
_AGAIN: list[bool] = []


def _root(environ: Mapping[str, str]) -> Path:
    if named := environ.get("BASICLY_TRACKER_STATE", ""):
        return Path(named)
    base = environ.get("LOCALAPPDATA" if os.name == "nt" else "XDG_STATE_HOME", "")
    if not Path(base).is_absolute():
        base = "~/.local/state"
    return Path(base).expanduser() / "basicly-tracker"


def _plain(words: Sequence[str]) -> bool:
    return len(words) == 1 or (len(words) == 3 and words[1] == "--limit")


def _key(words: Sequence[str], environ: Mapping[str, str]) -> list[Any]:
    chosen = sorted([name, held] for name, held in environ.items() if name.startswith(STARTS_WITH))
    return [FORM, list(words), str(Path.cwd()), state(_HERE), sys.version, chosen]


def _held(path: Path, key: list[Any], now: float) -> str | None:
    held = json.loads(path.read_text(encoding="utf-8"))
    if held["key"] != key or not held["until"] - LASTS_S <= now < held["until"]:
        return None
    if any(state(name) != known for name, known in held["inputs"].items()):
        return None
    if held["note"]:
        return held["text"].replace(held["note"], AGE.format(max(0.0, now - held["fetched"])))
    return str(held["text"])


def _age(inputs: Mapping[str, Any], text: str) -> tuple[float, str]:
    for name in inputs:
        if Path(name).name == FETCHED_NAME:
            fetched = float(Path(name).read_text(encoding="utf-8"))
            start, end = AGE.split("{:.0f}")
            found = text.partition(start)[2].partition(end)
            return fetched, f"{start}{found[0]}{end}" if found[1] else ""
    return 0.0, ""


def _print(text: str) -> None:
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8")
    print(text)


def show(report: Any, publish: Callable[[Path, str], None] | None) -> None:
    text = json.dumps(report, sort_keys=True, indent=2, ensure_ascii=False)
    _print(text)
    if publish is not None:
        keep(text, publish)


def early(name: str, argv: Sequence[str], environ: Mapping[str, str]) -> None:
    if name != "__main__" or list(argv[1:2]) != [VERB] or not _plain(argv[2:]):
        return
    started, text = int(_files().wall_clock()() * 1e9), None
    with contextlib.suppress(OSError, ValueError, KeyError, TypeError, AttributeError):
        key = json.loads(json.dumps(_key(argv[2:], environ)))
        folder = _root(environ) / FOLDER
        path = folder / f"{zlib.crc32(json.dumps(key).encode()):08x}.json"
        with contextlib.suppress(FileNotFoundError):
            text = _held(path, key, started / 1e9)
        if text is None and folder.is_absolute():
            watch = Watch()
            watch.look_up(Path(argv[2]).absolute())
            sys.addaudithook(watch)
            _WATCHED.append((watch, path, key, started))
    if text is not None:
        _print(text)
        sys.exit(0)


def _forget_old(folder: Path, now: float) -> None:
    for path in folder.iterdir():
        with contextlib.suppress(FileNotFoundError):
            if now - path.stat().st_mtime > KEPT_S:
                path.unlink()


def keep(text: str, publish: Callable[[Path, str], None]) -> None:
    while _WATCHED:
        watch, path, key, started = _WATCHED.pop()
        watch.on = False
        if not watch.unchanged(started):
            if watch.wrote and time.monotonic() - watch.begun > SLOW_S:
                _AGAIN.append(True)
        elif watch.inputs:
            with contextlib.suppress(OSError, ValueError):
                fetched, note = _age(watch.inputs, text)
                until = started / 1e9 + LASTS_S
                if fetched and not note:
                    until = min(until, fetched + FRESH_S)
                held = {
                    "key": key,
                    "until": until,
                    "fetched": fetched,
                    "note": note,
                    "inputs": watch.inputs,
                    "text": text,
                }
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                publish(path, json.dumps(held))
                _forget_old(path.parent, started / 1e9)


def ended(code: int, command: Mapping[str, Any]) -> int:
    if _AGAIN and SECOND not in command:
        _look_again(command["__file__"])
    return code


def _look_again(command: str) -> None:
    sys.stdout.flush()
    time.sleep(2 * SETTLED_NS / 1e9)
    for name in [name for name in sys.modules if name.startswith(MODULES)]:
        del sys.modules[name]
    unseen = io.StringIO()
    with (
        contextlib.redirect_stdout(unseen),
        contextlib.redirect_stderr(unseen),
        contextlib.suppress(SystemExit, Exception),
    ):
        runpy.run_path(command, init_globals={SECOND: True}, run_name="__main__")
