from __future__ import annotations

import os
import subprocess  # nosec B404
import sys
from pathlib import Path

import pytest

from basicly import hooks, lefthook_artifacts, lefthook_binary
from tests.markdownlint_runtime_fixture import provision_markdownlint_double
from tests.test_install_baseline import _basicly


def test_binary_selection_covers_six_platforms_and_refuses_unsupported() -> None:
    for system in ("Linux", "Darwin", "Windows"):
        for machine in ("x86_64", "arm64"):
            assert lefthook_binary.binary_bytes(system, machine)
    assert lefthook_binary.asset_name("Windows", "AMD64").endswith("Windows_x86_64.gz")
    with pytest.raises(ValueError, match="does not support"):
        lefthook_binary.asset_name("Linux", "riscv64")


def test_installed_binary_checks_license_and_preserves_foreign_ignore(tmp_path: Path) -> None:
    lefthook_binary.sync_binary(tmp_path)
    license_path = tmp_path / ".basicly/bin/LICENSE.lefthook"
    license_path.unlink()
    assert lefthook_binary.binary_mismatches(tmp_path) == [
        (license_path, "bundled Lefthook license missing or differs")
    ]
    ignore = license_path.parent / ".gitignore"
    ignore.write_text("consumer-specific\n", encoding="utf-8")
    lefthook_binary.remove_binary(tmp_path)
    assert ignore.read_text(encoding="utf-8") == "consumer-specific\n"


def test_install_replaces_the_previous_release_binary_without_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse_download(*_args, **_kwargs):
        pytest.fail("Consumer binary upgrade attempted a network download")

    monkeypatch.setattr(
        lefthook_binary.lefthook_artifacts.urllib.request, "urlopen", refuse_download
    )
    lefthook_binary.sync_binary(tmp_path)
    path = lefthook_binary.binary_path(tmp_path)
    previous = path.read_bytes()
    consumer_file = path.parent / "consumer.txt"
    consumer_file.write_text("retain this", encoding="utf-8")
    replacement = b"the executable bundled in the next basicly release"
    assert previous != replacement
    monkeypatch.setattr(lefthook_binary, "binary_bytes", lambda *_args: replacement)

    lefthook_binary.sync_binary(tmp_path)
    lefthook_binary.sync_binary(tmp_path)

    assert path.read_bytes() == replacement
    assert consumer_file.read_text(encoding="utf-8") == "retain this"
    assert lefthook_binary.binary_mismatches(tmp_path) == []


def _pin(repo: Path, version: str) -> Path:
    config = repo / lefthook_binary.PIN_CONFIG
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(f"min_version: {version}\n", encoding="utf-8")
    return config


def _reporting(repo: Path, version: str) -> Path:
    binary = lefthook_binary.binary_path(repo)
    binary.parent.mkdir(parents=True, exist_ok=True)
    binary.write_text(f"#!/bin/sh\necho {version}\n", encoding="utf-8")
    binary.chmod(0o755)
    (binary.parent / ".gitignore").write_text("*\n", encoding="utf-8")
    return binary


@pytest.mark.skipif(sys.platform == "win32", reason="a POSIX shell stands in for Lefthook")
@pytest.mark.parametrize(("installed", "kept"), [("99.0.0", True), ("2.0.0", False)])
def test_sync_never_writes_an_older_binary_over_a_newer_pin(
    tmp_path: Path, installed: str, kept: bool
) -> None:
    _pin(tmp_path, "99.0.0")
    binary = _reporting(tmp_path, installed)
    before = binary.read_bytes()

    if kept:
        assert lefthook_binary.sync_binary(tmp_path).unchanged == [binary]
    else:
        with pytest.raises(lefthook_binary.OlderLefthookError, match="nothing was written"):
            lefthook_binary.sync_binary(tmp_path)

    assert binary.read_bytes() == before


@pytest.mark.skipif(sys.platform == "win32", reason="the hook runtime fixture needs POSIX")
def test_hooks_build_refuses_before_writing_when_the_pin_is_newer_than_the_bundled_binary(
    tmp_path: Path,
) -> None:
    provision_markdownlint_double(tmp_path)
    installed = _basicly(tmp_path, "install")
    assert installed.returncode == 0, installed.stdout + installed.stderr
    config = tmp_path / lefthook_binary.PIN_CONFIG
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            lefthook_artifacts.pin_line(), "# lefthook_pin: 99.0.0\n"
        ),
        encoding="utf-8",
    )
    written = (config, tmp_path / "lefthook.yml", lefthook_binary.binary_path(tmp_path))
    before = [path.read_bytes() for path in written]

    result = _basicly(tmp_path, "hooks-build")

    assert result.returncode != 0
    assert f"bundles Lefthook {lefthook_binary.VERSION}" in result.stdout + result.stderr
    assert "min_version 99.0.0" in result.stdout + result.stderr
    assert [path.read_bytes() for path in written] == before


@pytest.mark.skipif(sys.platform == "win32", reason="a POSIX shell stands in for Lefthook")
@pytest.mark.parametrize("form", ["# lefthook_pin:", "min_version:"])
def test_install_refuses_a_pin_newer_than_the_bundled_and_the_installed_lefthook(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form: str
) -> None:
    monkeypatch.setattr(lefthook_binary, "VERSION", "2.2.2")
    config = tmp_path / lefthook_binary.PIN_CONFIG
    config.parent.mkdir(parents=True)
    config.write_text(f"{form} 2.2.3\n", encoding="utf-8")
    binary = _reporting(tmp_path, "2.2.2")
    before = binary.read_bytes()
    remedy = (
        "nothing was written; run `basicly hooks-build` with a basicly that bundles Lefthook 2.2.3"
    )

    older = lefthook_binary.older_than_pin(tmp_path)
    with pytest.raises(lefthook_binary.OlderLefthookError) as built:
        hooks.sync_hooks(tmp_path, Path(".basicly/core/hooks"))
    with pytest.raises(lefthook_binary.OlderLefthookError) as synced:
        lefthook_binary.sync_binary(tmp_path)

    assert older is not None
    assert "bundles Lefthook 2.2.2" in older
    assert remedy in older
    assert str(built.value) == older
    assert str(synced.value) == older
    assert binary.read_bytes() == before


def _committed_pin(repo: Path, text: str) -> None:
    clean = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    config = repo / lefthook_binary.PIN_CONFIG
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(text, encoding="utf-8")
    for args in (
        ["init", "-q", "-b", "main"],
        ["add", "-A"],
        ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "pin"],
    ):
        subprocess.run(["git", *args], cwd=repo, env=clean, check=True)  # nosec B603 B607


@pytest.mark.skipif(sys.platform == "win32", reason="a POSIX shell stands in for Lefthook")
def test_prepare_installs_the_bundled_binary_when_it_meets_the_needed_pin(tmp_path: Path) -> None:
    _reporting(tmp_path, "2.0.0")
    _committed_pin(tmp_path, f"min_version: {lefthook_binary.VERSION}\n")

    assert lefthook_binary.prepare(tmp_path, "HEAD") is None

    assert lefthook_binary.binary_path(tmp_path).read_bytes() == lefthook_binary.binary_bytes()


@pytest.mark.skipif(sys.platform == "win32", reason="a POSIX shell stands in for Lefthook")
def test_prepare_refuses_a_pin_newer_than_the_bundled_binary_and_names_the_pinned_release(
    tmp_path: Path,
) -> None:
    binary = _reporting(tmp_path, "2.0.0")
    wheel = "https://example.invalid/releases/download/v9.0.0/basicly-9.0.0-py3-none-any.whl"
    _committed_pin(tmp_path, f'min_version: 99.0.0\nfold: \'["uvx", "--from", "{wheel}"]\'\n')
    before = binary.read_bytes()

    said = lefthook_binary.prepare(tmp_path, "HEAD")

    assert said is not None
    assert "min_version 99.0.0" in said
    assert "nothing was merged" in said
    assert f"uvx --from {wheel} basicly hooks-build --runtime-only" in said
    assert binary.read_bytes() == before
