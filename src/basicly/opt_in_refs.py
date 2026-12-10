from __future__ import annotations

import re
from typing import TYPE_CHECKING

from . import agents, skill_source
from .schema import ValidationError

if TYPE_CHECKING:
    from pathlib import Path

PROJECTED_SUFFIXES = frozenset({".md"})
SCRIPT_SUFFIXES = frozenset({".py"})


def _pattern(names: list[str], *, quoted: bool) -> re.Pattern[str] | None:
    if not names:
        return None
    joined = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    if quoted:
        return re.compile(rf"`({joined})`")
    return re.compile(rf"(?<![\w-])({joined})(?![\w-])")


def _texts(source: Path, folder: Path | None) -> list[Path]:
    paths = [source]
    if folder is not None:
        paths.extend(
            path
            for path in sorted(folder.rglob("*"))
            if path.is_file() and path.suffix in PROJECTED_SUFFIXES | SCRIPT_SUFFIXES
        )
    return paths


def violations(repo_root: Path) -> list[str]:
    try:
        skills = skill_source.discover_skills(repo_root)
        roles = agents.discover_agents(agents.default_agent_roots(repo_root))
    except ValidationError:
        return []
    skill_names = _pattern([s.slug for s in skills if s.opt_in], quoted=False)
    agent_names = _pattern([a.slug for a in roles if a.opt_in], quoted=True)
    shipped: list[tuple[Path, Path | None]] = [
        (s.source_path, s.source_dir) for s in skills if not s.opt_in and not s.requires
    ]
    shipped += [(a.source_path, None) for a in roles if not a.opt_in and not a.requires]
    problems: list[str] = []
    for source, folder in shipped:
        for path in _texts(source, folder):
            text = path.read_text(encoding="utf-8")
            found = set()
            patterns = (
                (skill_names,) if path.suffix in SCRIPT_SUFFIXES else (skill_names, agent_names)
            )
            for pattern in patterns:
                if pattern is not None:
                    found.update(match.group(1) for match in pattern.finditer(text))
            for name in sorted(found):
                where = path.relative_to(repo_root).as_posix()
                problems.append(
                    f"{where}: names {name!r}, which is opt-in, so a consumer that did not "
                    "opt in finds nothing; drop the reference or reword it without the name"
                )
    return problems
