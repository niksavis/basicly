from __future__ import annotations

from pathlib import Path

from basicly import verify_hook_lint


def _config(root: Path, checks: str) -> Path:
    (root / "basicly.toml").write_text(checks, encoding="utf-8")
    return root


def test_a_test_runner_in_a_hook_mode_and_a_folder_fix_command_are_refused_by_name(
    tmp_path: Path,
) -> None:
    (tmp_path / "mods").mkdir()
    root = _config(
        tmp_path,
        '[[verify.checks]]\nname = "unit"\ncommand = ["npm", "test"]\nmodes = ["fast"]\n'
        '\n[[verify.checks]]\nname = "prettier"\ncommand = ["prettier", "--check", "."]\n'
        'fix_command = ["prettier", "--write", "mods"]\nmodes = ["fast"]\n'
        '\n[[verify.checks]]\nname = "fixtests"\ncommand = ["true"]\n'
        'fix_command = ["uv", "run", "pytest", "-q"]\nmodes = ["full"]\n',
    )

    found = verify_hook_lint.findings(root)

    assert len(found) == 3
    assert "'unit' runs a test runner in mode fast" in found[0]
    assert 'set modes = ["full"]' in found[0]
    assert "'prettier' has a fix_command that names the folder 'mods'" in found[1]
    assert "'fixtests' has a fix_command that runs a test runner" in found[2]


def test_a_clean_consumer_config_passes(tmp_path: Path) -> None:
    root = _config(
        tmp_path,
        '[[verify.checks]]\nname = "unit"\ncommand = ["npm", "test"]\nmodes = ["full"]\n'
        '\n[[verify.checks]]\nname = "prettier"\ncommand = ["prettier", "--check", "."]\n'
        'fix_command = ["prettier", "--write"]\nmodes = ["fast"]\n',
    )

    assert verify_hook_lint.findings(root) == []


def test_this_repository_passes_its_own_hook_lint() -> None:
    assert verify_hook_lint.findings(Path(__file__).resolve().parents[1]) == []
