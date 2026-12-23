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
_PLACES = "|".join(
    re.escape(line)
    for line in (
        'dir="$(git rev-parse --show-toplevel)"',
        "osArch=$(uname | tr '[:upper:]' '[:lower:]')",
        "osArch=$(echo \"$(uname)\" | tr '[:upper:]' '[:lower:]')",
        "cpuArch=$(uname -m | sed 's/aarch64/arm64/;s/x86_64/x64/')",
        "cpuArch=$(echo \"$(uname -m)\" | sed 's/aarch64/arm64/')",
    )
)
_TEXTS = "|".join(
    re.escape(f'echo "{text}"')
    for text in (
        "Can't find lefthook in PATH",
        "ERROR: Operation is aborted due to lefthook settings.",
        "Make sure lefthook is available in your environment and re-try.",
        "To skip these checks use --no-verify git argument or set LEFTHOOK=0 env variable.",
    )
)
_PROGRAM = r"lefthook(?:\.exe|\.bat)?"
_RUNNER = (
    r"(?:bundle exec|yarn|pnpm|npx|go tool|uv run|composer exec|mise exec --|devbox run"
    r"|swift package(?: plugin| --disable-sandbox plugin"
    r"| --build-path \.build/lefthook --disable-sandbox)?) (?:@evilmartians/)?"
)
_MODULE = (
    r"\$dir/(?:[^\s\"'`$\\;&|<>()]+/)?node_modules/(?:"
    r"lefthook-\$\{osArch\}-\$\{cpuArch\}/bin/lefthook(?:\.exe)?"
    r"|@evilmartians/lefthook(?:-installer)?/bin/"
    r"(?:lefthook[_-]\$\{osArch\}[_-]\$\{cpuArch\}/)?lefthook(?:\.exe)?"
    r"|lefthook/bin/index\.js)"
)
_OWN = rf"(?:(?:[^\s\"'`$;&|<>()]*[/\\])?{_PROGRAM}|'(?:[^'\n]*[/\\])?{_PROGRAM}')"
_ASKED = rf"(?:(?:{_RUNNER})?{_PROGRAM}(?: --)?(?: -h)?|{_OWN} -h|command -v (?:mint|npx))"
_GIVEN = r'(?:"\$@"|\$@)'
_BEFORE = "|".join((
    _IDLE,
    rf"(?:{_PLACES})\n",
    r'if \[ "\$LEFTHOOK_VERBOSE" = "1" -o "\$LEFTHOOK_VERBOSE" = "true" \]; then\n\s*set -x\nfi\n',
    r'if \[ "\$LEFTHOOK" = "0" \]; then\n\s*exit 0\nfi\n',
    r"if \[ -t 1 \] ; then\n\s*exec < /dev/tty ; # <- enables interactive shell\nfi\n",
    r"set -a\n",
    r"\[ -f (?P<rc>[^\s;&|<>()`]+) \] && \. (?P=rc)\n",
))
_WITHIN = "|".join((
    rf"(?:then|else|fi|exit 1|{_TEXTS}|{_PLACES})\n",
    r'if test -n "\$LEFTHOOK_BIN"\n\s*then\n\s*"\$LEFTHOOK_BIN" "\$@"\n',
    rf'elif test -n "(?P<path>{_OWN})"\n\s*then\n\s*(?P=path) "\$@"\n',
    rf'(?:el)?if test -f "{_MODULE}"\n',
    rf"(?:el)?if {_ASKED} >/dev/null 2>&1\n",
    rf"(?:eval )?(?:{_RUNNER})?{_PROGRAM}(?: --)? {_GIVEN}\n",
    rf'(?:{_OWN}|"{_MODULE}"|mint run csjones/lefthook-plugin) "\$@"\n',
    rf'eval "(?:{_MODULE}|\\"{_MODULE}\\") \$@"\n',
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
