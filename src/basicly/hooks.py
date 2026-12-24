from __future__ import annotations

import itertools
import os
import shlex
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import yaml

from . import checkout, git_launchers, lefthook_binary, lefthook_config
from .catalog import bundled_catalog_root, iter_catalog_files
from .lefthook_config import (
    CLAUDE_MANAGER,
    CODEX_MANAGER,
    COPILOT_MANAGER,
    GIT_MANAGER,
    HOOK_MANAGERS,
    HookSpec,
    hook_dispatch,
)
from .legacy_hooks import back_up, foreign_git_hook, parse_config
from .projection import SyncResult, atomic_write_text, write_if_changed
from .schema import ValidationError, technology_selected

HOOKS_MANIFEST = "hooks.yaml"
PRECOMMIT_CONFIG = ".pre-commit-config.yaml"

AGENT_HOOK_HOSTS = {CLAUDE_MANAGER: "claude", CODEX_MANAGER: "codex", COPILOT_MANAGER: "copilot"}


def _catalog_hooks_dir() -> Path:
    return bundled_catalog_root() / "hooks"


def load_hook_specs(hooks_dir: Path | None = None) -> list[HookSpec]:
    hooks_dir = hooks_dir or _catalog_hooks_dir()
    manifest = hooks_dir / HOOKS_MANIFEST
    data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
    entries = data.get("hooks")
    if not isinstance(entries, list):
        raise ValueError(f"{manifest}: 'hooks' must be a list")

    specs: list[HookSpec] = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError(f"{manifest}: each hook must be a mapping")
        missing = [key for key in ("id", "script", "stage") if key not in entry]
        if missing:
            raise ValueError(f"{manifest}: hook entry is missing {', '.join(missing)}")
        manager = str(entry.get("manager", GIT_MANAGER))
        if manager not in HOOK_MANAGERS:
            raise ValueError(
                f"{manifest}: hook '{entry['id']}' has unknown manager {manager!r}; "
                f"allowed: {list(HOOK_MANAGERS)}"
            )
        technologies = entry.get("technologies") or []
        if not isinstance(technologies, list) or not all(
            isinstance(item, str) for item in technologies
        ):
            raise ValueError(
                f"{manifest}: hook '{entry['id']}' technologies must be a list of strings"
            )
        specs.append(
            HookSpec(
                id=str(entry["id"]),
                script=str(entry["script"]),
                stage=str(entry["stage"]),
                pass_filenames=bool(entry.get("pass_filenames", False)),
                always_run=bool(entry.get("always_run", False)),
                files=str(entry.get("files", "")),
                manager=manager,
                technologies=tuple(technologies),
                matcher=str(entry.get("matcher", "")),
                setting=str(entry.get("setting", "")),
                dispatch=hook_dispatch(entry, manager, manifest),
            )
        )
    return specs


def selected_hook_specs(specs: list[HookSpec], selection: frozenset[str] | None) -> list[HookSpec]:
    return [spec for spec in specs if technology_selected(spec.technologies, selection)]


def git_hook_specs(specs: list[HookSpec]) -> list[HookSpec]:
    return [spec for spec in specs if spec.manager == GIT_MANAGER]


def claude_hook_specs(specs: list[HookSpec]) -> list[HookSpec]:
    return [spec for spec in specs if spec.manager == CLAUDE_MANAGER]


def copilot_hook_specs(specs: list[HookSpec]) -> list[HookSpec]:
    return [spec for spec in specs if spec.manager == COPILOT_MANAGER]


def agent_hook_surface_present(
    manager: str, *, which: Callable[[str], str | None] | None = None
) -> bool:

    which = which or shutil.which
    host = AGENT_HOOK_HOSTS.get(manager)
    return host is not None and which(host) is not None


def sync_hooks(
    repo_root: Path, core_hooks_dir: Path, selection: frozenset[str] | None = None
) -> SyncResult:
    if older := lefthook_binary.older_than_pin(repo_root):
        raise lefthook_binary.OlderLefthookError(older)
    dst = repo_root / core_hooks_dir
    if not dst.is_dir():
        raise ValidationError("core hooks are not materialized; run `basicly install` first", dst)
    specs = selected_hook_specs(load_hook_specs(), selection)
    legacy = repo_root / PRECOMMIT_CONFIG
    secret_exclude = None
    if legacy.exists():
        parsed = parse_config(legacy, legacy.read_text(encoding="utf-8"))
        secret_exclude = parsed.get("exclude", "")
        ids = {spec.id for spec in load_hook_specs()}
        for block in parsed.get("repos", []):
            if block.get("repo") != "local" or any(
                hook.get("id") not in ids
                and f"{core_hooks_dir.as_posix()}/" not in hook.get("entry", "")
                for hook in block.get("hooks", [])
            ):
                raise ValueError(
                    "foreign pre-commit hooks need migration to lefthook.yml; "
                    "move those checks first, then run `basicly hooks-build`; no hooks changed"
                )
    result = lefthook_config.sync_config(
        repo_root, specs, core_hooks_dir.as_posix(), secret_exclude
    )
    binary = lefthook_binary.sync_binary(repo_root)
    result.written.extend(binary.written)
    result.unchanged.extend(binary.unchanged)
    if legacy.exists():
        legacy.unlink()
        result.written.append(legacy)
    return result


def hook_stages(specs: list[HookSpec]) -> list[str]:

    stages: list[str] = []
    for spec in git_hook_specs(specs):
        if spec.stage not in stages:
            stages.append(spec.stage)
    return stages


def _git_hooks_dir(repo_root: Path) -> Path:

    try:
        result = subprocess.run(
            ["git", "rev-parse", "--git-path", "hooks"],  # noqa: S607 — PATH git, see above
            cwd=repo_root,
            capture_output=True,
            check=False,
        )
    except OSError:
        return repo_root / ".git" / "hooks"
    rel = os.fsdecode(result.stdout).strip()
    if not rel:
        return repo_root / ".git" / "hooks"
    path = Path(rel)
    return path if path.is_absolute() else checkout.hooks_owner(repo_root) / path


NO_CHOICE = git_launchers.Choice()


def missing_hook_installations(repo_root: Path, stages: list[str]) -> list[str]:
    return git_launchers.missing_launchers(_git_hooks_dir(repo_root), stages)


def launcher_report(repo_root: Path, stages: list[str]) -> tuple[bool, str]:
    command = lefthook_binary.build_command(repo_root)
    return git_launchers.report(_git_hooks_dir(repo_root), stages, command)


def launcher_refusal(
    repo_root: Path, stages: list[str], choice: git_launchers.Choice = NO_CHOICE
) -> str | None:
    if not (repo_root / ".git").exists():
        return None
    command = lefthook_binary.running_command(repo_root)
    return git_launchers.refusal(_git_hooks_dir(repo_root), stages, command, choice)


def _refuse_unlike_saved(saved: Path, body: bytes, stage: str) -> None:
    if not saved.exists():
        return
    same = saved.read_bytes() == body
    if same and os.access(saved, os.X_OK):
        return
    found = (
        "is not executable, so git checks cannot start it. "
        if same
        else "holds another hook, and that hook will not run any more after the move. "
    )
    names = (saved.with_name(f"{saved.name}.{number}") for number in itertools.count(1))
    moved = next(name for name in names if not name.exists())
    raise ValueError(
        f"cannot save the {stage} hook: {saved.name} already exists and {found}"
        "Move it with the command below, then run the same basicly command again:\n"
        f"mv {shlex.quote(str(saved))} {shlex.quote(str(moved))}"
    )


def _backed_up(directory: Path, choice: git_launchers.Choice) -> list[Path]:
    stages = dict.fromkeys(choice.back_up)
    return [path for stage in stages for path in git_launchers.to_back_up(directory, stage)]


def _hook_installation_plan(
    repo_root: Path, stages: list[str], core_hooks_dir: Path, choice: git_launchers.Choice
) -> list[tuple[Path, bytes, int]]:
    directory = _git_hooks_dir(repo_root)
    if refused := launcher_refusal(repo_root, stages, choice):
        raise ValueError(refused)
    if empty := git_launchers.nothing_to_back_up(directory, choice):
        raise ValueError(empty)
    gone = _backed_up(directory, choice)
    writes: list[tuple[Path, bytes, int]] = []
    for stage in stages:
        path = directory / stage
        saved = directory / f"{stage}.basicly-original"
        foreign = directory / f"{stage}.basicly-foreign"
        present, held = path.exists() and path not in gone, saved.exists() and saved not in gone
        current = path.read_bytes() if present else b""
        managed = git_launchers.wrote_launcher(path)
        if present and not managed:
            _refuse_unlike_saved(saved, current, stage)
        if not managed and path not in gone:
            _refuse_unlike_saved(foreign, foreign_git_hook(stage, current), stage)
        saved_body = saved.read_bytes() if held else current if not managed else b""
        cleaned = foreign_git_hook(stage, saved_body)
        mode = saved.stat().st_mode if held else path.stat().st_mode if present else 0o755
        if current and not managed:
            writes.append((saved, current, mode))
        if cleaned != saved_body and b"# File generated by pre-commit" not in saved_body:
            writes.append((foreign, cleaned, mode))
        launcher_mode = (path.stat().st_mode if present else 0o644) | 0o111
        writes.append((
            path,
            lefthook_config.render_git_launcher(stage, core_hooks_dir, saved_body),
            launcher_mode,
        ))
    return [
        (path, content, mode)
        for path, content, mode in writes
        if not path.is_file()
        or path.read_bytes() != content
        or (os.name != "nt" and (path.stat().st_mode & 0o777) != (mode & 0o777))
    ]


def hook_installation_writes(
    repo_root: Path,
    stages: list[str],
    core_hooks_dir: Path,
    choice: git_launchers.Choice = NO_CHOICE,
) -> list[Path]:
    if not (repo_root / ".git").exists():
        return []
    plan = _hook_installation_plan(repo_root, stages, core_hooks_dir, choice)
    return [path for path, _content, _mode in plan]


def install_hooks(
    repo_root: Path,
    stages: list[str],
    core_hooks_dir: Path = Path(".basicly/core/hooks"),
    choice: git_launchers.Choice = NO_CHOICE,
) -> tuple[bool, str]:
    if not (repo_root / ".git").exists():
        return False, "not a git repository; run `git init`, then `basicly hooks-build`"
    if shutil.which("uv") is None:
        return False, "uv is not on PATH; install uv, then `basicly hooks-build`"
    try:
        writes = _hook_installation_plan(repo_root, stages, core_hooks_dir, choice)
        lefthook_binary.sync_binary(repo_root)
    except ValueError as exc:
        return False, str(exc)
    directory = _git_hooks_dir(repo_root)
    for path in _backed_up(directory, choice):
        back_up(path)
    for path, content, mode in writes:
        write_if_changed(path, content)
        path.chmod(mode & 0o777)
    for path in sorted(directory.glob("*.old")):
        if git_launchers.wrote_launcher(path):
            back_up(path)
    return True, "repository-local Lefthook hooks installed"


def uninstall_hooks(repo_root: Path, stages: list[str]) -> tuple[bool, str]:
    directory = _git_hooks_dir(repo_root)
    for stage in stages:
        path = directory / stage
        if not git_launchers.wrote_launcher(path):
            continue
        saved = directory / f"{stage}.basicly-original"
        if saved.exists():
            content = saved.read_bytes()
            legacy = directory / f"{stage}.legacy"
            if b"# File generated by pre-commit" in content:
                if legacy.exists():
                    shutil.copy2(legacy, path)
                    legacy.unlink()
                else:
                    path.unlink()
            else:
                shutil.copy2(saved, path)
                foreign_body = foreign_git_hook(stage, content)
                if foreign_body != content:
                    path.write_bytes(foreign_body)
            saved.unlink()
        else:
            path.unlink()
        foreign = directory / f"{stage}.basicly-foreign"
        if foreign.exists():
            foreign.unlink()
    return True, "managed Lefthook hooks uninstalled"


def remove_managed_hooks(repo_root: Path) -> str | None:
    config = repo_root / lefthook_config.CONFIG
    if not config.exists():
        return None
    parsed = yaml.safe_load(config.read_text(encoding="utf-8"))
    extends = parsed.get("extends", [])
    if lefthook_config.MANAGED_CONFIG not in extends:
        return None
    parsed["extends"] = [path for path in extends if path != lefthook_config.MANAGED_CONFIG]
    if not parsed["extends"]:
        parsed.pop("extends")
    if parsed:
        atomic_write_text(config, yaml.safe_dump(parsed, sort_keys=False))
    else:
        config.unlink()
    managed = repo_root / lefthook_config.MANAGED_CONFIG
    if managed.exists():
        managed.unlink()
    uninstall_hooks(repo_root, hook_stages(load_hook_specs()))
    return "Removed managed Lefthook configuration (foreign hooks preserved)"


def _tracked_identity(path: Path, cwd: Path) -> tuple[Path, str] | None:

    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--git-common-dir", "--show-toplevel"],  # noqa: S607 — as above
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    if proc.returncode != 0 or len(lines) != 2:
        return None
    common = Path(lines[0])
    if not common.is_absolute():
        common = cwd / common
    try:
        relative = path.resolve().relative_to(Path(lines[1]).resolve())
    except ValueError:
        return None
    return common.resolve(), relative.as_posix()


def _is_same_tracked_path(src: Path, dst: Path, repo_root: Path) -> bool:

    if src.resolve() == dst.resolve():
        return True
    catalog = _tracked_identity(src, src if src.is_dir() else src.parent)
    return catalog is not None and catalog == _tracked_identity(dst, repo_root)


def check_hooks(
    repo_root: Path, core_hooks_dir: Path, selection: frozenset[str] | None = None
) -> list[tuple[Path, str]]:
    mismatches: list[tuple[Path, str]] = []
    src = _catalog_hooks_dir()
    dst = repo_root / core_hooks_dir

    if not _is_same_tracked_path(src, dst, repo_root):
        for path in iter_catalog_files(src):
            target = dst / path.relative_to(src)
            if not target.exists():
                mismatches.append((target, "missing"))
            elif target.read_bytes() != path.read_bytes():
                mismatches.append((target, "differs from catalog"))

    specs = selected_hook_specs(load_hook_specs(src), selection)
    mismatches.extend(
        lefthook_config.config_mismatches(repo_root, specs, core_hooks_dir.as_posix())
    )
    mismatches.extend(lefthook_binary.binary_mismatches(repo_root))
    return mismatches
