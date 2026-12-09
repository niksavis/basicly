from __future__ import annotations

from pathlib import Path

import pytest

from basicly import lane_deps


def test_provision_deps_selects_commands_by_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(lane_deps, "run", lambda args, **_kw: calls.append(args))

    both = tmp_path / "both"
    both.mkdir()
    (both / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    (both / "package.json").write_text("{}\n", encoding="utf-8")
    notes = lane_deps.provision_deps(both)
    assert calls == [["uv", "sync"], ["npm", "install"]]
    assert notes == [".venv: uv sync", "node_modules: npm install"]

    calls.clear()
    empty = tmp_path / "empty"
    empty.mkdir()
    assert lane_deps.provision_deps(empty) == []
    assert calls == []

    calls.clear()
    lock_only = tmp_path / "lock"
    lock_only.mkdir()
    (lock_only / "uv.lock").write_text("", encoding="utf-8")
    assert lane_deps.provision_deps(lock_only) == [".venv: uv sync"]
    assert calls == [["uv", "sync"]]


def test_provision_deps_removes_a_uv_lock_the_project_does_not_track(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_uv(_args: list[str], cwd: Path, **_kw: object) -> None:
        (cwd / "uv.lock").write_text("version = 1\n", encoding="utf-8")

    monkeypatch.setattr(lane_deps, "run", fake_uv)

    untracked = tmp_path / "untracked"
    untracked.mkdir()
    (untracked / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    notes = lane_deps.provision_deps(untracked)
    assert not (untracked / "uv.lock").exists()
    assert notes == [".venv: uv sync (removed the uv.lock it wrote; the project tracks none)"]

    tracked = tmp_path / "tracked"
    tracked.mkdir()
    (tracked / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    (tracked / "uv.lock").write_text("", encoding="utf-8")
    assert lane_deps.provision_deps(tracked) == [".venv: uv sync"]
    assert (tracked / "uv.lock").exists()


def _node_project(root: Path, lock: str) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "package.json").write_text("{}\n", encoding="utf-8")
    (root / "package-lock.json").write_text(lock, encoding="utf-8")
    return root


def _donor_with_node_modules(root: Path, lock: str) -> Path:
    donor = _node_project(root, lock)
    (donor / "node_modules" / "pkg").mkdir(parents=True)
    (donor / "node_modules" / "pkg" / "index.js").write_text("ok\n", encoding="utf-8")
    (donor / "node_modules" / ".bin").mkdir()
    try:
        (donor / "node_modules" / ".bin" / "cli").symlink_to(Path("..") / "pkg" / "index.js")
    except OSError, NotImplementedError:  # pragma: no cover - unprivileged Windows
        pytest.skip("symlinks not available on this platform")
    return donor


def test_provision_deps_copies_node_modules_from_a_lockfile_identical_donor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:

    calls: list[list[str]] = []
    monkeypatch.setattr(lane_deps, "run", lambda args, **_kw: calls.append(args))
    donor = _donor_with_node_modules(tmp_path / "donor", "lock-v1\n")
    lane = _node_project(tmp_path / "lane", "lock-v1\n")

    notes = lane_deps.provision_deps(lane, [donor])

    assert calls == []
    assert (lane / "node_modules" / "pkg" / "index.js").read_text(encoding="utf-8") == "ok\n"
    link = lane / "node_modules" / ".bin" / "cli"
    assert link.is_symlink()
    assert not Path(link.readlink()).is_absolute()
    assert notes == ["node_modules: copied from donor (identical package-lock.json)"]


def test_provision_deps_installs_when_no_donor_lockfile_matches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(lane_deps, "run", lambda args, **_kw: calls.append(args))
    changed = _donor_with_node_modules(tmp_path / "changed", "lock-v2\n")
    bare = _node_project(tmp_path / "bare", "lock-v1\n")
    lane = _node_project(tmp_path / "lane", "lock-v1\n")

    assert lane_deps.provision_deps(lane, [changed, bare]) == ["node_modules: npm install"]
    assert calls == [["npm", "install"]]
    assert not (lane / "node_modules").exists()

    calls.clear()
    unlocked = tmp_path / "unlocked"
    unlocked.mkdir()
    (unlocked / "package.json").write_text("{}\n", encoding="utf-8")
    assert lane_deps.provision_deps(unlocked, [changed]) == ["node_modules: npm install"]
    assert calls == [["npm", "install"]]


def test_provision_deps_discards_a_failed_copy_and_installs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:

    calls: list[list[str]] = []
    monkeypatch.setattr(lane_deps, "run", lambda args, **_kw: calls.append(args))
    donor = _donor_with_node_modules(tmp_path / "donor", "lock-v1\n")
    lane = _node_project(tmp_path / "lane", "lock-v1\n")

    def _die(_src: Path, dst: Path, **_kw: object) -> None:
        Path(dst).mkdir()
        (Path(dst) / "half").write_text("partial\n", encoding="utf-8")
        raise OSError("disk full")

    monkeypatch.setattr(lane_deps.shutil, "copytree", _die)

    notes = lane_deps.provision_deps(lane, [donor])

    assert calls == [["npm", "install"]]
    assert not (lane / "node_modules").exists()
    assert notes == ["node_modules: npm install (copy from donor failed: disk full)"]
