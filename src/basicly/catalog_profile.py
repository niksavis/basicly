from __future__ import annotations

import tomllib
from pathlib import Path

CONFIG_FILE = "basicly.toml"
KEY = "profile"
DEFAULT = "full"
FAMILIES = (
    "instructions",
    "skills",
    "output-styles",
    "agents",
    "hooks",
    "tier",
    "tracker",
    "permissions",
)
PROFILES: dict[str, frozenset[str]] = {
    "full": frozenset(FAMILIES),
    "gates-only": frozenset({"hooks", "tier", "tracker", "permissions"}),
}
EXCLUDED = "excluded by the installed profile"


class ProfileError(ValueError):
    pass


def checked(name: str) -> str:
    if name not in PROFILES:
        raise ProfileError(
            f"unknown profile {name!r}; choose one of: {', '.join(sorted(PROFILES))}"
        )
    return name


def recorded(repo_root: Path) -> str:
    path = repo_root / CONFIG_FILE
    if not path.is_file():
        return DEFAULT
    section = tomllib.loads(path.read_text(encoding="utf-8")).get("catalog", {})
    value = section.get(KEY, DEFAULT) if isinstance(section, dict) else DEFAULT
    if not isinstance(value, str):
        raise ProfileError(f"[catalog] {KEY} in {CONFIG_FILE} must be a string")
    return checked(value)


def includes(repo_root: Path, family: str) -> bool:
    return family in PROFILES[recorded(repo_root)]


def remove_empty(folder: Path, repo_root: Path) -> None:
    top = repo_root.resolve()
    while folder.is_dir() and folder.resolve() != top and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent


def _spliced(text: str, line: str) -> str:
    lines = text.splitlines(keepends=True)
    header: int | None = None
    inside = False
    for index, current in enumerate(lines):
        stripped = current.strip()
        if stripped.startswith("["):
            inside = stripped == "[catalog]"
            if inside and header is None:
                header = index
        elif inside and stripped.split("=", 1)[0].strip() == KEY:
            lines[index] = line
            return "".join(lines)
    if header is not None:
        lines.insert(header + 1, line)
        return "".join(lines)
    return text.rstrip("\n") + "\n\n[catalog]\n" + line


def record(repo_root: Path, name: str) -> None:
    path = repo_root / CONFIG_FILE
    line = f'{KEY} = "{checked(name)}"\n'
    text = _spliced(path.read_text(encoding="utf-8") if path.is_file() else "", line)
    try:
        written = tomllib.loads(text).get("catalog", {}).get(KEY)
    except tomllib.TOMLDecodeError as exc:
        written = exc
    if written != name:
        raise ProfileError(
            f"cannot record the profile in {CONFIG_FILE} (unsupported [catalog] layout); "
            f"set '{line.strip()}' under [catalog] by hand"
        )
    path.write_text(text, encoding="utf-8")
