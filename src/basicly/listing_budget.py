from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from . import catalog_profile, claude_settings, skill_source, skills
from .config import load_enabled_features, load_opt_in_skills, load_technology_selection
from .context_window import ADAPTER_WINDOWS, CODEX_FALLBACK_WINDOW
from .schema import ValidationError

DISABLE_MODEL_INVOCATION = "disable-model-invocation"
CODEX_SOURCE = "openai/codex 342ed2d7, codex-rs/ext/skills/src/render.rs"
CODEX_LINE_SOURCE = (
    "each line is '- NAME: DESCRIPTION (file: ABSOLUTE PATH)', openai/codex 342ed2d7 "
    "codex-rs/ext/skills/src/catalog.rs:310-314 and render.rs:50-62 and 333-346"
)
CODEX_LISTING_FRACTION = 0.02
CODEX_CHARACTER_BUDGET = 8000
CODEX_OWN_SKILLS_RESERVE = 400
CODEX_BYTES_PER_TOKEN = 4
CODEX_SKILL_ROOT = ".agents/skills"


@dataclass(frozen=True)
class _Host:
    name: str
    line: str
    budget: int
    unit: str
    budget_source: str
    entry: Callable[[skill_source.SkillDefinition, str], str]
    cost: Callable[[str], int]
    listed: Callable[[skill_source.SkillDefinition], bool]
    overflow: str
    remedy: str


def _claude_entry(skill: skill_source.SkillDefinition, description: str) -> str:
    return f"{skill.name}\n{description}\n"


def _codex_entry(repo_root: Path) -> Callable[[skill_source.SkillDefinition, str], str]:
    root = repo_root.resolve()

    def entry(skill: skill_source.SkillDefinition, description: str) -> str:
        path = root / CODEX_SKILL_ROOT / skill.name / "SKILL.md"
        return f"- {skill.name}: {description} (file: {path.as_posix()})\n"

    return entry


def _codex_tokens(line: str) -> int:
    return -(-len(line.encode("utf-8")) // CODEX_BYTES_PER_TOKEN)


def model_invoked(skill: skill_source.SkillDefinition) -> bool:
    return dict(skill.claude).get(DISABLE_MODEL_INVOCATION) is not True


_CODEX_OVERFLOW = "shortens descriptions first, then leaves skills out"
_CODEX_REMEDY = (
    f"Retire a dead skill or shorten a description. Codex lists a skill marked "
    f"{DISABLE_MODEL_INVOCATION} too, so that key does not shrink this listing."
)


def hosts(repo_root: Path) -> tuple[_Host, ...]:
    claude_window = ADAPTER_WINDOWS["claude"].tokens
    claude_fraction = claude_settings.skill_listing_budget(repo_root)
    codex_entry = _codex_entry(repo_root)
    return (
        _Host(
            "Claude Code",
            "each entry is its name and description",
            int(claude_window * claude_fraction),
            "characters",
            f"{claude_fraction:.0%} of the {claude_window}-token window, "
            f"{claude_settings.SKILL_LISTING_BUDGET_KEY} in {claude_settings.CLAUDE_SETTINGS_PATH}",
            _claude_entry,
            len,
            model_invoked,
            "drops descriptions least-invoked first",
            f"Retire a dead skill, shorten a description, or set {DISABLE_MODEL_INVOCATION} "
            "on a skill that only a person starts.",
        ),
        _Host(
            "Codex",
            f"{CODEX_LINE_SOURCE}, measured with the root {repo_root.resolve().as_posix()}",
            CODEX_CHARACTER_BUDGET - CODEX_OWN_SKILLS_RESERVE,
            "characters",
            f"{CODEX_CHARACTER_BUDGET} characters when Codex knows no context window, less "
            f"an estimated {CODEX_OWN_SKILLS_RESERVE} kept for the skills Codex ships "
            "(basicly's estimate, not a Codex value), "
            f"{CODEX_SOURCE}:23 and 201, called without a window at extension.rs:237",
            codex_entry,
            len,
            lambda _skill: True,
            _CODEX_OVERFLOW,
            _CODEX_REMEDY,
        ),
        _Host(
            "Codex",
            f"{CODEX_LINE_SOURCE}, measured with the root {repo_root.resolve().as_posix()}",
            int(CODEX_FALLBACK_WINDOW * CODEX_LISTING_FRACTION),
            "tokens",
            f"{CODEX_LISTING_FRACTION:.0%} of basicly's fallback window of {CODEX_FALLBACK_WINDOW} "
            "tokens (the window is not a Codex value), "
            f"{CODEX_BYTES_PER_TOKEN} bytes per token, {CODEX_SOURCE}:26 and 178-212, "
            "with the model window at extension.rs:364-368",
            codex_entry,
            _codex_tokens,
            lambda _skill: True,
            _CODEX_OVERFLOW,
            _CODEX_REMEDY,
        ),
    )


def listing_cost(entries: Sequence[skill_source.SkillDefinition], host: _Host) -> int:
    return sum(
        host.cost(host.entry(skill, skills.skill_description(skill)))
        for skill in entries
        if host.listed(skill)
    )


def listing_budget_warnings(repo_root: Path) -> list[str]:

    if not catalog_profile.includes(repo_root, "skills"):
        return []
    features = load_enabled_features(repo_root)
    try:
        selection = load_technology_selection(repo_root)
        opted = load_opt_in_skills(repo_root)
    except ValueError:
        return []
    entries = [
        skill
        for skill in skill_source.discover_skills(repo_root)
        if skills.skill_selected(skill, repo_root, selection, features, opted)
    ]
    if not entries:
        return []
    warnings: list[str] = []
    for host in hosts(repo_root):
        try:
            cost = listing_cost(entries, host)
        except ValidationError:
            return []
        if cost <= host.budget:
            continue
        listed = sum(1 for skill in entries if host.listed(skill))
        warnings.append(
            f"{host.name} skill listing is {cost} {host.unit} against a "
            f"{host.budget}-{host.unit.removesuffix('s')} budget ({host.budget_source}), "
            f"from {listed} entries ({host.line}). The host {host.overflow}, "
            "so the entries this overrun silences are the ones already hardest to reach. "
            f"{host.remedy}"
        )
    return warnings
