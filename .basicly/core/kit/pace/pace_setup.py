from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shlex
import stat
import sys
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO

import pace_hosts as hosts
import pace_json
from pace_hosts import Place

HERE = Path(__file__).resolve().parent
SKILL = "usage-pace"
MARK = "<!-- basicly-pace init --host -->"
KIT_COMMAND = re.compile(r"python3 \S+/cli\.py")
NOT_WRITTEN = 3
TRUST = {
    "claude": "a running Claude Code session reads the new settings by itself",
    "codex": "Codex skips a new hook until you trust it: start codex, run /hooks and trust both",
}


class SetupError(Exception):
    pass


@dataclass(frozen=True)
class Job:
    where: Place
    out: TextIO
    agree: Callable[[], bool]


def _writable(target: Path) -> None:
    real = target.resolve()
    if real.exists() and not os.access(real, os.R_OK | os.W_OK):
        raise SetupError(f"{target} is not readable and writable; nothing was changed")
    if not real.parent.is_dir() or not os.access(real.parent, os.W_OK):
        raise SetupError(f"the folder {real.parent} is not writable; nothing was changed")


def _bytes(target: Path) -> bytes | None:
    try:
        return target.read_bytes()
    except FileNotFoundError:
        return None


def _value(target: Path, data: bytes | None) -> dict[str, Any]:
    try:
        return pace_json.parse(data or b"")
    except ValueError as error:
        raise SetupError(f"{target} is not usable JSON: {error}; nothing was changed") from None


def _put(target: Path, data: bytes, mode: int) -> None:
    handle, name = tempfile.mkstemp(dir=target.parent, prefix=".basicly-pace.", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        Path(name).chmod(mode)
        Path(name).replace(target)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def write(target: Path, data: bytes, mode: int = 0o644) -> None:
    real = target.resolve()
    if real.exists():
        mode = stat.S_IMODE(real.stat().st_mode)
    _put(real, data, mode)


def _swap(target: Path, before: bytes | None, after: bytes | None) -> None:
    if _bytes(target) != before:
        raise SetupError(f"{target} changed while this command ran; run it again")
    if after is None:
        target.resolve().unlink()
    elif after != before:
        write(target, after, 0o600)


def _folders(target: Path, made: list[str]) -> None:
    missing = []
    while not target.is_dir():
        missing.append(target)
        target = target.parent
    for folder in reversed(missing):
        folder.mkdir()
        made.append(str(folder))


def _note(where: Place) -> dict[str, Any]:
    data = _bytes(where.note)
    if data is None:
        return {}
    try:
        found = json.loads(data)
    except ValueError:
        found = None
    if not isinstance(found, dict):
        raise SetupError(f"{where.note} is damaged; move it aside and run this command again")
    return found


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sources(kit: Path) -> list[Path]:
    return sorted(p for p in kit.iterdir() if p.is_file() and p.suffix in {".py", ".md"})


def skill_text(where: Place) -> bytes:
    text = (HERE / "GUIDANCE.md").read_text(encoding="utf-8")
    command = shlex.join([hosts.interpreter(), where.cli])
    text = KIT_COMMAND.sub(lambda _: command, text).replace("\n---\n", f"\n---\n{MARK}\n", 1)
    return text.encode("utf-8")


def _skill(where: Place) -> Path:
    return where.skills / SKILL / "SKILL.md"


def _free(target: Path) -> bool:
    data = _bytes(target)
    return data is None or MARK.encode() in data


def _stale(where: Place) -> list[Path]:
    if where.kit.resolve() == HERE:
        return []
    return [p for p in sources(HERE) if _bytes(where.kit / p.name) != p.read_bytes()]


def _has_shell(environ: Mapping[str, str], platform: str = sys.platform) -> bool:
    if platform != "win32" or environ.get("CLAUDE_CODE_GIT_BASH_PATH"):
        return True
    roots = [environ.get(n) for n in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    places = [Path(r) / part for r in roots if r for part in ("Git", "Programs/Git")]
    return any((p / "bin" / "bash.exe").is_file() for p in places)


def _copy_kit(where: Place, stale: list[Path], made: list[str]) -> None:
    _folders(where.kit, made)
    for source in stale:
        write(where.kit / source.name, source.read_bytes())


def init(job: Job, environ: Mapping[str, str]) -> int:
    where, out = job.where, job.out
    if not where.folder.is_dir():
        raise SetupError(f"no folder {where.folder}; start {where.host} once, then run this again")
    _writable(where.settings)
    before = _bytes(where.settings)
    value = _value(where.settings, before)
    line = where.host != "claude" or _has_shell(environ)
    try:
        fresh, shown = hosts.add(value, where, hosts.interpreter(), line=line)
    except ValueError as error:
        raise SetupError(f"{where.settings}: {error}; nothing was changed") from None
    if not line:
        out.write("claude: no Git Bash here, so the status line stays and the usage is unknown\n")
    stale, skill, text = _stale(where), _skill(where), skill_text(where)
    if not _free(skill):
        raise SetupError(f"{skill} is not from this kit; move it aside and run this again")
    new_skill = _bytes(skill) != text
    if not shown and not stale and not new_skill:
        out.write(f"{where.host}: installed and current; nothing to change\n")
        return 0
    if shown:
        state = "change" if before is not None else "create"
        out.write(f"{where.host}: {state} {where.settings}; each other key stays\n")
        out.writelines(f"  {x}\n" for x in shown)
    if stale:
        out.write(f"{where.host}: write {len(stale)} file(s) of the kit to {where.kit}\n")
    if new_skill:
        out.write(f"{where.host}: write the skill {skill}\n")
    if not job.agree():
        return NOT_WRITTEN
    note = _note(where)
    made = [str(x) for x in note.get("folders", [])]
    _copy_kit(where, stale, made)
    _folders(skill.parent, made)
    if new_skill:
        write(skill, text)
    style = pace_json.exact(before, value) if before is not None else pace_json.Style()
    after = before
    if shown or after is None:
        after = pace_json.render(fresh, style or pace_json.near(before or b""))
    same = before is not None and note.get("written") == _digest(before)
    if not same:
        keep = before is not None and style is None and not note
        note = {
            "created": note.get("created", before is None),
            "empty": note.get("empty", hosts.empties(value)),
            "original": base64.b64encode(before or b"").decode() if keep else None,
        }
    _put(
        where.note,
        json.dumps({**note, "folders": made, "written": _digest(after)}, indent=2).encode(),
        0o600,
    )
    _swap(where.settings, before, after)
    out.write(f"{where.host}: done; {TRUST[where.host]}\n")
    return 0


def _restored(
    note: Mapping[str, Any], before: bytes, value: dict[str, Any], fresh: dict[str, Any]
) -> bytes | None:
    if note.get("written") == _digest(before) and isinstance(note.get("original"), str):
        return base64.b64decode(note["original"])
    if note.get("created") and not fresh:
        return None
    return pace_json.render(fresh, pace_json.exact(before, value) or pace_json.near(before))


def _drop(targets: list[Path]) -> None:
    for target in targets:
        target.unlink(missing_ok=True)


def _prune(folders: list[str]) -> list[str]:
    left = []
    for folder in reversed(folders):
        try:
            Path(folder).rmdir()
        except FileNotFoundError:
            continue
        except OSError:
            left.append(folder)
    return left[::-1]


def uninstall(job: Job, state: Path) -> int:
    where, out = job.where, job.out
    if where.folder.is_dir():
        _writable(where.settings)
    note, before = _note(where), _bytes(where.settings)
    value = _value(where.settings, before)
    try:
        fresh, shown = hosts.strip(value, where, note.get("empty", []))
    except ValueError as error:
        raise SetupError(f"{where.settings}: {error}; nothing was changed") from None
    skill = _skill(where)
    has_skill = _bytes(skill) is not None and _free(skill)
    if not shown and not note and not has_skill:
        out.write(f"{where.host}: not installed; nothing to remove\n")
        return 0
    others = [p for p in where.data.glob("*.json") if p != where.note]
    if shown:
        out.write(f"{where.host}: change {where.settings}; each other key stays\n")
        out.writelines(f"  {x}\n" for x in shown)
    if has_skill:
        out.write(f"{where.host}: remove the skill {skill}\n")
    if not others:
        out.write(f"{where.host}: remove the kit folder {where.kit}\n")
    if not job.agree():
        return NOT_WRITTEN
    if shown and before is not None:
        _swap(where.settings, before, _restored(note, before, value, fresh))
    if has_skill:
        skill.unlink()
    _drop(sorted((state / "sessions").glob(f"{where.host}-*")))
    _prune([str(state / "sessions")])
    folders = [str(x) for x in note.get("folders", [])]
    if not others:
        cache = where.kit / "__pycache__"
        _drop([*(sources(where.kit) if where.kit.is_dir() else []), *cache.glob("*.pyc")])
        _prune([str(where.kit), str(cache)])
    _drop([where.note])
    left = _prune(folders)
    if others and left:
        other = json.loads(others[0].read_bytes())
        other["folders"] = [*left, *(x for x in other.get("folders", []) if x not in left)]
        _put(others[0], json.dumps(other, indent=2).encode(), 0o600)
    out.write(f"{where.host}: removed; the usage readings stay in {state}\n")
    return 0


def status(job: Job, environ: Mapping[str, str]) -> int:
    where = job.where
    value = _value(where.settings, _bytes(where.settings))
    try:
        _, shown = hosts.add(value, where, hosts.interpreter(), line=_has_shell(environ))
    except ValueError as error:
        raise SetupError(f"{where.settings}: {error}") from None
    current = not shown and not _stale(where) and _bytes(_skill(where)) == skill_text(where)
    if current:
        job.out.write(f"{where.host}: installed and current\n")
        return 0
    state = "not current" if where.note.is_file() else "not installed"
    job.out.write(f"{where.host}: {state}; run 'basicly-pace init --host {where.host}'\n")
    return 1


def agree(out: TextIO, *, yes: bool) -> Callable[[], bool]:
    def ask() -> bool:
        if yes:
            return True
        if sys.stdin.isatty() and sys.stdout.isatty():
            out.write("Write these changes? [y/N] ")
            out.flush()
            if sys.stdin.readline().strip().lower() in {"y", "yes"}:
                return True
            out.write("Nothing was written.\n")
            return False
        out.write("Nothing was written. Run the same command with --yes to write these changes.\n")
        return False

    return ask
