from __future__ import annotations

import gzip
import platform
import re
from pathlib import Path

from . import checkout, lefthook_artifacts
from .projection import SyncResult, sync_file
from .scaffolds import UVX_COMMAND

VERSION = lefthook_artifacts.VERSION
PIN_CONFIG = Path(".basicly/lefthook.yml")
MIN_VERSION = re.compile(r"^(?:min_version:|# lefthook_pin:)\s*['\"]?([0-9][0-9.]*)", re.MULTILINE)
RELEASE_WHEEL = re.compile(r"https://[^\s'\"]+\.whl")


class OlderLefthookError(ValueError):
    pass


def version_of(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", text)[:3])


def _dotted(version: tuple[int, ...]) -> str:
    return ".".join(str(part) for part in version)


def pinned(text: str) -> tuple[int, ...]:
    found = MIN_VERSION.search(text)
    return version_of(found.group(1)) if found else ()


def _pin_text(repo_root: Path) -> str:
    try:
        return (repo_root / PIN_CONFIG).read_text(encoding="utf-8")
    except OSError:
        return ""


def checkout_pin(repo_root: Path) -> tuple[int, ...]:
    return pinned(_pin_text(repo_root))


def runs(place: Path, needed: tuple[int, ...]) -> bool:
    binary = binary_path(place)
    if not binary.is_file():
        return False
    done = checkout.run([str(binary), "version"], cwd=place, check=False, timeout=30)
    return done.returncode == 0 and version_of(done.stdout or "") >= needed


def _install_command(repo_root: Path, config: str, runtime_only: bool = False) -> str:
    suffix = " --runtime-only" if runtime_only else ""
    if (repo_root / "src" / "basicly" / "lefthook_assets").is_dir():
        return f"uv run basicly hooks-build{suffix}"
    wheel = RELEASE_WHEEL.search(config)
    if wheel:
        return f"uvx --from {wheel.group(0)} basicly hooks-build{suffix}"
    return f"basicly hooks-build{suffix}"


def build_command(repo_root: Path) -> str:
    return _install_command(repo_root, _pin_text(repo_root))


def running_command(repo_root: Path) -> str:
    return _install_command(repo_root, UVX_COMMAND)


def older_than_pin(repo_root: Path) -> str | None:
    needed = checkout_pin(repo_root)
    if not needed or version_of(VERSION) >= needed:
        return None
    return (
        f"this basicly bundles Lefthook {VERSION}, older than the min_version "
        f"{_dotted(needed)} in {PIN_CONFIG.as_posix()}; nothing was written; run "
        f"`{build_command(repo_root)}` with a basicly that bundles "
        f"Lefthook {_dotted(needed)} or newer"
    )


def refuse_cleanup(main: Path, name: str) -> None:
    refuse_older(main, f"worktree {name!r} not removed", unless_met=True)


def refuse_older(repo_root: Path, doing: str, *, unless_met: bool = False) -> None:
    older = older_than_pin(repo_root)
    if older and not (unless_met and runs(repo_root, checkout_pin(repo_root))):
        raise SystemExit(f"{doing}: {older}")


def _config_at(root: Path, revision: str) -> str:
    done = checkout.git(["show", f"{revision}:{PIN_CONFIG.as_posix()}"], cwd=root, check=False)
    return done.stdout or "" if done.returncode == 0 else ""


def prepare(root: Path, revision: str) -> str | None:
    config = _config_at(root, revision)
    needed = pinned(config)
    if not needed or runs(root, needed):
        return None
    if version_of(VERSION) < needed:
        return (
            f"{revision[:12]} pins Lefthook min_version {_dotted(needed)}, the Lefthook here "
            f"does not meet it and this basicly bundles Lefthook {VERSION}; nothing was "
            f"merged; run `{_install_command(root, config, runtime_only=True)}` here, then "
            f"land again"
        )
    try:
        sync_binary(root)
    except (OSError, ValueError) as error:
        return f"the Lefthook {VERSION} binary could not be prepared: {error}; nothing was merged"
    if runs(root, needed):
        return None
    return f"the prepared Lefthook does not report {_dotted(needed)} or newer; nothing was merged"


def asset_name(system: str, machine: str) -> str:
    systems = {"Linux": "Linux", "Darwin": "MacOS", "Windows": "Windows"}
    machines = {"x86_64": "x86_64", "amd64": "x86_64", "arm64": "arm64", "aarch64": "arm64"}
    if system not in systems or machine.lower() not in machines:
        raise ValueError(f"Lefthook {VERSION} does not support {system}/{machine}")
    return f"lefthook_{VERSION}_{systems[system]}_{machines[machine.lower()]}.gz"


def binary_path(repo_root: Path, system: str | None = None) -> Path:
    suffix = ".exe" if (system or platform.system()) == "Windows" else ""
    return repo_root / ".basicly/bin" / f"lefthook{suffix}"


def binary_bytes(system: str | None = None, machine: str | None = None) -> bytes:
    name = asset_name(system or platform.system(), machine or platform.machine())
    compressed = lefthook_artifacts.verified_bytes(lefthook_artifacts.artifact_directory(), name)
    return gzip.decompress(compressed)


def sync_binary(repo_root: Path) -> SyncResult:
    result = SyncResult()
    path = binary_path(repo_root)
    needed = checkout_pin(repo_root)
    if needed and version_of(VERSION) < needed:
        if runs(repo_root, needed):
            result.unchanged.append(path)
            return result
        raise OlderLefthookError(older_than_pin(repo_root) or "")
    sync_file(path, binary_bytes(), result)
    path.chmod(path.stat().st_mode | 0o111)
    source = lefthook_artifacts.METADATA / "LICENSE"
    sync_file(path.parent / "LICENSE.lefthook", source.read_bytes(), result)
    ignore = path.parent / ".gitignore"
    if not ignore.exists():
        sync_file(ignore, b"*\n", result)
    return result


def binary_mismatches(repo_root: Path) -> list[tuple[Path, str]]:
    path = binary_path(repo_root)
    found = []
    if not path.is_file():
        found.append((path, "missing bundled Lefthook binary"))
    elif path.read_bytes() != binary_bytes():
        found.append((path, "bundled Lefthook binary differs"))
    elif platform.system() != "Windows" and not path.stat().st_mode & 0o111:
        found.append((path, "bundled Lefthook binary is not executable"))
    license_path = path.parent / "LICENSE.lefthook"
    source = lefthook_artifacts.METADATA / "LICENSE"
    if not license_path.is_file() or license_path.read_bytes() != source.read_bytes():
        found.append((license_path, "bundled Lefthook license missing or differs"))
    return found


def remove_binary(repo_root: Path) -> int:
    directory = repo_root / ".basicly/bin"
    removed = 0
    for name in ("lefthook", "lefthook.exe", "LICENSE.lefthook"):
        path = directory / name
        if path.is_file():
            path.unlink()
            removed += 1
    ignore = directory / ".gitignore"
    if ignore.is_file() and ignore.read_bytes() == b"*\n":
        ignore.unlink()
        removed += 1
    if directory.is_dir() and not any(directory.iterdir()):
        directory.rmdir()
    return removed
