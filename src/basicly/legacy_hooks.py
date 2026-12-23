from __future__ import annotations

import re
from pathlib import Path

import yaml


def foreign_git_hook(stage: str, content: bytes) -> bytes:
    block = {"post-merge": "compact", "commit-msg": "claim"}.get(stage)
    if block is None:
        return content
    begin = f"# >>> basicly-tracker {block} >>>".encode()
    end = f"# <<< basicly-tracker {block} <<<".encode()
    kept = []
    inside = False
    for line in content.splitlines(keepends=True):
        if line.strip() == begin:
            if inside:
                raise ValueError(f"{stage} has a nested basicly tracker block")
            inside = True
        elif line.strip() == end:
            if not inside:
                raise ValueError(f"{stage} has an unmatched basicly tracker block end")
            inside = False
        elif not inside:
            kept.append(line)
    if inside:
        raise ValueError(f"{stage} has an unterminated basicly tracker block")
    return b"".join(kept)


_IDLE = r"(?:#[^\n]*|[ \t]*)\n"
_PLACES = r"(?:dir|osArch|cpuArch)=[^\n]+\n"
_BEFORE = "|".join((
    _IDLE,
    _PLACES,
    r'if \[ "\$LEFTHOOK_VERBOSE" = "1" -o "\$LEFTHOOK_VERBOSE" = "true" \]; then\n\s*set -x\nfi\n',
    r'if \[ "\$LEFTHOOK" = "0" \]; then\n\s*exit 0\nfi\n',
    r"if \[ -t 1 \] ; then\n\s*exec < /dev/tty[^\n]*\nfi\n",
    r"set -a\n",
    r"\[ -f (?P<rc>[^\n]+) \] && \. (?P=rc)\n",
))
_WITHIN = "|".join((
    r"(?:then|else|fi|exit 1)\n",
    r'echo "[^"\n]*"\n',
    _PLACES,
    r'(?:el)?if test -n "(?P<path>[^"\n]+)"\n\s*then\n\s*"?(?P=path)"? "\$@"\n',
    r'(?:el)?if test -f "[^"\n]+"\n',
    r"(?:el)?if [^\n;&|]*(?:-h|lefthook|command -v \w+) >/dev/null 2>&1\n",
    r"[^\n;&|]*lefthook[^\n;&|]*\$@\"?\n",
))
_LAUNCHER = re.compile(
    rf"(?>{_BEFORE})*+call_lefthook\(\)\n\{{\n(?>[ \t]*+(?:{_WITHIN}|\n))*+\}}\n(?>{_IDLE})*+"
    r'call_lefthook (?:run "(?P<stage>[\w-]+)" "\$@"|"run (?P<older>[\w-]+) \$@")\s*'
)


def lefthook_launcher(stage: str, content: bytes) -> bool:
    text = foreign_git_hook(stage, content).decode("utf-8", "replace").replace("\r\n", "\n")
    match = _LAUNCHER.fullmatch(text)
    return match is not None and stage in {match["stage"], match["older"]}


BACKUP = "basicly-backup"
UNREAD_LEFTOVERS = ("*.old",)


def _free_name(backup: Path, name: str) -> Path:
    target = backup / name
    number = 1
    while target.exists():
        target = backup / f"{name}.{number}"
        number += 1
    return target


def back_up(leftover: Path) -> Path:
    backup = leftover.parent / BACKUP
    backup.mkdir(exist_ok=True)
    target = _free_name(backup, leftover.name)
    leftover.rename(target)
    print(f"Moved {leftover.name} to {BACKUP}/{target.name}")
    return target


def back_up_leftovers(directory: Path) -> list[Path]:
    leftovers = sorted(
        path for pattern in UNREAD_LEFTOVERS for path in directory.glob(pattern) if path.is_file()
    )
    return [back_up(leftover) for leftover in leftovers]


def parse_config(path: Path, text: str) -> dict:
    value = yaml.safe_load(text)
    if not isinstance(value, dict):
        raise ValueError(f"{path}: not a valid pre-commit config (expected a mapping)")
    return value
