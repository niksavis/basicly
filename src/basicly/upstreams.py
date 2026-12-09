from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

UPSTREAMS_FILE = Path(".basicly/core/upstreams.yaml")
SKILLS_DIR = Path(".basicly/core/skills")
_PART_KINDS = ("file", "section", "text")


@dataclass(frozen=True)
class Upstream:
    key: str
    name: str
    short: str
    url: str
    folder: str
    commit: str
    license: str
    copyright: str
    license_text: str


@dataclass(frozen=True)
class Part:
    kind: str
    value: str
    origin: tuple[str, ...]


@dataclass(frozen=True)
class Entry:
    skill: str
    source: str
    whole: str
    parts: tuple[Part, ...]


def rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def load_yaml(path: Path) -> object:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError, yaml.YAMLError:
        return None


def load_upstreams(repo_root: Path) -> tuple[dict[str, Upstream], list[str]]:
    path = repo_root / UPSTREAMS_FILE
    if not path.is_file():
        return {}, []
    data = load_yaml(path)
    table = data.get("upstreams") if isinstance(data, dict) else None
    if not isinstance(table, dict):
        return {}, [f"{rel(path, repo_root)}: needs an 'upstreams' mapping of source keys"]
    upstreams: dict[str, Upstream] = {}
    problems: list[str] = []
    required = ("name", "short", "url", "commit", "license", "copyright", "license_text")
    for key, item in table.items():
        if not isinstance(item, dict):
            problems.append(f"{rel(path, repo_root)}: upstream {key!r} must be a mapping")
            continue
        missing = [field for field in required if not str(item.get(field) or "").strip()]
        if missing:
            problems.append(f"{rel(path, repo_root)}: upstream {key!r} misses {', '.join(missing)}")
            continue
        upstreams[str(key)] = Upstream(
            key=str(key),
            name=str(item["name"]),
            short=str(item["short"]),
            url=str(item["url"]),
            folder=str(item.get("folder") or ""),
            commit=str(item["commit"]),
            license=str(item["license"]),
            copyright=str(item["copyright"]),
            license_text=str(item["license_text"]).rstrip("\n") + "\n",
        )
    return upstreams, problems


def _origin(value: object) -> tuple[str, ...]:
    if isinstance(value, str) and value.strip():
        return (value.strip(),)
    if isinstance(value, list):
        return tuple(str(item).strip() for item in value if str(item).strip())
    return ()


def _part(item: object, where: str) -> tuple[Part | None, str | None]:
    if not isinstance(item, dict):
        return None, f"{where}: a part must be a mapping with file, section or text, and from"
    kinds = [kind for kind in _PART_KINDS if kind in item]
    origin = _origin(item.get("from"))
    if len(kinds) != 1 or not str(item[kinds[0]] or "").strip() or not origin:
        return None, f"{where}: a part needs exactly one of file, section or text, and from"
    return Part(kinds[0], str(item[kinds[0]]).strip(), origin), None


def skill_entries(skill_dir: Path, data: object, root: Path) -> tuple[list[Entry], list[str]]:
    raw = data.get("upstream") if isinstance(data, dict) else None
    if raw is None:
        return [], []
    where = rel(skill_dir / "skill.yaml", root)
    if not isinstance(raw, list):
        return [], [f"{where}: 'upstream' must be a list of entries"]
    entries: list[Entry] = []
    problems: list[str] = []
    for item in raw:
        if not isinstance(item, dict) or not str(item.get("source") or "").strip():
            problems.append(f"{where}: an upstream entry needs a 'source' key")
            continue
        parts: list[Part] = []
        for raw_part in item.get("parts") or []:
            part, problem = _part(raw_part, where)
            if problem:
                problems.append(problem)
            elif part:
                parts.append(part)
        whole = str(item.get("whole") or "").strip()
        if not whole and not parts and not item.get("parts"):
            problems.append(
                f"{where}: the upstream entry for {item['source']!r} lists no parts; "
                "name the adapted files, sections or text, or 'whole' for a whole adoption"
            )
        entries.append(Entry(skill_dir.name, str(item["source"]).strip(), whole, tuple(parts)))
    return entries, problems


def skill_dirs(repo_root: Path) -> list[Path]:
    folder = repo_root / SKILLS_DIR
    if not folder.is_dir():
        return []
    return sorted(path.parent for path in folder.glob("*/skill.yaml"))


def all_entries(repo_root: Path) -> list[Entry]:
    entries: list[Entry] = []
    for skill_dir in skill_dirs(repo_root):
        found, _ = skill_entries(skill_dir, load_yaml(skill_dir / "skill.yaml"), repo_root)
        entries.extend(found)
    return entries
