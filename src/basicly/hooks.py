from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import yaml

from . import checkout, lefthook_binary, lefthook_config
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
from .legacy_hooks import (
    BACKUP,
    back_up,
    back_up_leftovers,
    foreign_git_hook,
    lefthook_launcher,
    parse_config,
)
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
            text=True,
            check=False,
        )
    except OSError:
        return repo_root / ".git" / "hooks"
    rel = result.stdout.strip()
    if not rel:
        return repo_root / ".git" / "hooks"
    path = Path(rel)
    return path if path.is_absolute() else checkout.hooks_owner(repo_root) / path


INSTALLED = "repository-local Lefthook hooks installed"
HOOK_MARKER = lefthook_config.GIT_HOOK_MARKER


def missing_hook_installations(repo_root: Path, stages: list[str]) -> list[str]:
    directory = _git_hooks_dir(repo_root)
    return [
        stage
        for stage in stages
        if not (directory / stage).is_file()
        or HOOK_MARKER.encode() not in (directory / stage).read_bytes()
    ]


def replaced_hook_installations(repo_root: Path, stages: list[str]) -> list[str]:
    directory = _git_hooks_dir(repo_root)
    missing = missing_hook_installations(repo_root, stages)
    return [stage for stage in missing if (directory / stage).is_file()]


def _launcher_was_installed(directory: Path, stages: list[str]) -> bool:
    kept = [f"{stage}.basicly-{kind}" for stage in stages for kind in ("original", "foreign")]
    if any((directory / name).exists() for name in kept):
        return True
    held = [directory / f"{stage}{end}" for stage in stages for end in ("", ".old")]
    held += [path for stage in stages for path in (directory / BACKUP).glob(f"{stage}*")]
    return any(path.is_file() and HOOK_MARKER.encode() in path.read_bytes() for path in held)


def launcher_report(repo_root: Path, stages: list[str]) -> tuple[bool, str]:
    named = missing_hook_installations(repo_root, stages)
    if not named:
        return False, ""
    if os.environ.get("CI"):
        replaced = replaced_hook_installations(repo_root, stages)
        installed = _launcher_was_installed(_git_hooks_dir(repo_root), stages)
        fails = bool(replaced) and installed
        named = replaced if fails else named
    else:
        fails = (repo_root / ".git").exists()
    if not fails:
        return False, (
            f"Note: git hooks are not installed for stages: {', '.join(named)}. "
            "Run `basicly hooks-build` to activate them locally."
        )
    return True, (
        f"No basicly launcher in the git hooks {', '.join(named)}. The basicly checks of these "
        "stages do not run. Run `basicly hooks-build`; it keeps a hook that you wrote and runs "
        "it together with the checks."
    )


def _over_basicly_launcher(path: Path) -> bool:
    saved = path.with_name(f"{path.name}.basicly-original")
    renamed = path.with_name(f"{path.name}.old")
    return (
        path.is_file()
        and lefthook_launcher(path.name, path.read_bytes())
        and (saved.exists() or (renamed.is_file() and HOOK_MARKER.encode() in renamed.read_bytes()))
    )


def _refuse_hook_conflict(path: Path, saved: Path, foreign: Path) -> None:
    held = next((kept for kept in (saved, foreign) if path.exists() and kept.exists()), foreign)
    if not held.exists():
        return
    if _over_basicly_launcher(path):
        raise ValueError(
            f"Lefthook replaced the basicly launcher of the {path.name} hook, and {held.name} "
            "holds the hook that basicly keeps; no hook changed; run "
            "`basicly hooks-build --repair` to put the launcher back"
        )
    raise ValueError(
        f"the git hooks folder holds {held.name} and no basicly launcher for {path.name}; "
        "no hook changed; move the file that you do not need out of that folder, then run "
        "`basicly hooks-build`"
    )


def _hook_installation_plan(
    repo_root: Path, stages: list[str], core_hooks_dir: Path, *, repair: bool = False
) -> list[tuple[Path, bytes, int]]:
    directory = _git_hooks_dir(repo_root)
    writes: list[tuple[Path, bytes, int]] = []
    for stage in stages:
        path = directory / stage
        saved = directory / f"{stage}.basicly-original"
        foreign = directory / f"{stage}.basicly-foreign"
        current = path.read_bytes() if path.exists() else b""
        replaced = _over_basicly_launcher(path)
        managed = HOOK_MARKER.encode() in current or (replaced and (repair or not saved.exists()))
        if not managed:
            _refuse_hook_conflict(path, saved, foreign)
        saved_body = saved.read_bytes() if saved.exists() else current if not managed else b""
        cleaned = foreign_git_hook(stage, saved_body)
        mode = (
            saved.stat().st_mode
            if saved.exists()
            else path.stat().st_mode
            if path.exists()
            else 0o755
        )
        if current and not managed:
            writes.append((saved, current, mode))
        if cleaned != saved_body and b"# File generated by pre-commit" not in saved_body:
            writes.append((foreign, cleaned, mode))
        launcher_mode = (path.stat().st_mode if path.exists() else 0o644) | 0o111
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
    repo_root: Path, stages: list[str], core_hooks_dir: Path, *, repair: bool = False
) -> list[Path]:
    if not (repo_root / ".git").exists():
        return []
    plan = _hook_installation_plan(repo_root, stages, core_hooks_dir, repair=repair)
    return [path for path, _content, _mode in plan]


def install_hooks(
    repo_root: Path,
    stages: list[str],
    core_hooks_dir: Path = Path(".basicly/core/hooks"),
    *,
    repair: bool = False,
) -> tuple[bool, str]:
    if not (repo_root / ".git").exists():
        return False, "not a git repository; run `git init`, then `basicly hooks-build`"
    if shutil.which("uv") is None:
        return False, "uv is not on PATH; install uv, then `basicly hooks-build`"
    try:
        writes = _hook_installation_plan(repo_root, stages, core_hooks_dir, repair=repair)
        lefthook_binary.sync_binary(repo_root)
    except ValueError as exc:
        return False, str(exc)
    replaced = [path for path, _content, _mode in writes if _over_basicly_launcher(path)]
    note = lefthook_config.kept_launcher_note(writes, replaced)
    note += lefthook_config.private_config_note(repo_root, writes)
    for path in replaced:
        back_up(path)
    for path, content, mode in writes:
        write_if_changed(path, content)
        path.chmod(mode & 0o777)
    back_up_leftovers(_git_hooks_dir(repo_root))
    return True, f"{INSTALLED}{note}"


def activation_note(message: str) -> str:
    note = message.removeprefix(INSTALLED).lstrip("; ")
    return f"\nNote: {note}." if note else ""


def uninstall_hooks(repo_root: Path, stages: list[str]) -> tuple[bool, str]:
    directory = _git_hooks_dir(repo_root)
    for stage in stages:
        path = directory / stage
        if not path.exists() or HOOK_MARKER.encode() not in path.read_bytes():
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
