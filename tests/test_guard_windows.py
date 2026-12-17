from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from basicly.config import unknown_config_keys

HOOKS = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "hooks"
PS = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
TRAP = f"{PS} -ExecutionPolicy Bypass -Command Get-Date"


def _load():
    spec = importlib.util.spec_from_file_location("basicly_guard_windows_test", HOOKS / "guard.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load()
windows = sys.modules["guard_windows"]


@pytest.fixture(autouse=True)
def _from_wsl(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(windows, "ON_LINUX", True)


def _answer(command: str, cwd: Path) -> str:
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}
    checks = tuple(one for one in guard.PRE_CHECKS if one.check_id == "windows-program-guard")
    outcome = guard.evaluate(checks, payload)
    assert "failed" not in outcome.err
    return outcome.err if outcome.code == 2 else ""


@pytest.mark.parametrize(
    ("command", "reason"),
    [
        (TRAP, "Bypass or Unrestricted"),
        ("powershell.exe -ep unrestricted -c Get-Date", "Bypass or Unrestricted"),
        ("powershell.exe -NoP -exec bypass -c dir", "Bypass or Unrestricted"),
        ("POWERSHELL.EXE -Ex ByPass dir", "Bypass or Unrestricted"),
        ('pwsh.exe -Command "Set-ExecutionPolicy -Scope Process Bypass"', "Bypass or Unrestricted"),
        ("cmd.exe /c powershell -ExecutionPolicy Bypass -c dir", "Bypass or Unrestricted"),
        ("powershell.exe -EncodedCommand ZABpAHIA", "encoded"),
        ("powershell.exe -e ZABpAHIA", "encoded"),
        ("cmd.exe /c powershell -enc ZABpAHIAZABpAHIA", "encoded"),
        ("powershell.exe -w hidden -c dir", "hidden"),
        ('powershell.exe "Start-Process notepad -WindowStyle Hidden"', "hidden"),
        ("powershell.exe -File C:\\\\x\\\\run.ps1", "script file"),
        ("pwsh.exe ./run.ps1", "script file"),
        ("powershell.exe -Command \"& 'C:/a b/run.ps1' -Fast\"", "script file"),
        ("cat run.ps1 | powershell.exe -Command -", "script file"),
        ("powershell.exe - < run.ps1", "script file"),
        ("cmd.exe /c run.bat", "script file"),
        ("cmd.exe /d /c 'call run.cmd'", "script file"),
    ],
)
def test_a_dangerous_start_is_refused_with_its_reason(
    tmp_path: Path, command: str, reason: str
) -> None:
    answer = _answer(command, tmp_path)

    assert reason in answer
    assert "Ask the person to run it on Windows" in answer


@pytest.mark.parametrize(
    "command",
    [
        f"bash -c '{TRAP}'",
        f"timeout 5 {TRAP}",
        f"echo a && sudo {TRAP}",
        f"sleep 1 & {TRAP}",
        f"X=1 {TRAP}",
        f"P={PS}; $P -ep bypass -c dir",
        f'P={PS}\n"' + "$" + '{P}" -ep bypass -c dir',
        f"out=$({TRAP})",
        f"if true; then {TRAP}; fi",
        f"bash <<'EOF'\n{TRAP}\nEOF",
        f"cat > run.sh <<'EOF'\n{TRAP}\nEOF\nbash run.sh",
        f"({TRAP})",
    ],
)
def test_a_wrapped_start_is_refused_like_the_direct_one(tmp_path: Path, command: str) -> None:
    assert "Bypass or Unrestricted" in _answer(command, tmp_path)


@pytest.mark.parametrize(
    "command", ["bash sub/run.sh", "sub/run.sh", ". sub/run.sh", "cd sub && sh ./run.sh -x"]
)
def test_a_script_file_that_the_call_runs_is_read(tmp_path: Path, command: str) -> None:
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "run.sh").write_text(f"#!/bin/bash\ncd /tmp\n{TRAP}\n", encoding="utf-8")

    assert "Bypass or Unrestricted" in _answer(command, tmp_path)


def test_a_script_that_calls_itself_ends(tmp_path: Path) -> None:
    (tmp_path / "loop.sh").write_text("bash loop.sh\n", encoding="utf-8")

    assert not _answer("bash loop.sh", tmp_path)


@pytest.mark.parametrize(
    "command",
    [
        "powershell.exe -NoProfile -Command Get-Date",
        "powershell.exe -NoProfile -Command 'Get-ChildItem -File'",
        "powershell.exe -ExecutionPolicy RemoteSigned -Command Get-Date",
        "cmd.exe /c ver",
        "pwsh.exe -Command \"[IO.File]::ReadAllText('C:/x/run.ps1')\"",
        "powershell.exe -Command 'Get-Content C:/x/run.ps1'",
        f"rg -n '{TRAP}' docs",
        f"echo '{TRAP}'",
        f"git commit -m 'docs: name {TRAP}'",
        f"cat > notes.md <<'EOF'\n{TRAP}\nEOF",
        "which powershell.exe",
        "pwsh -ExecutionPolicy Bypass -File run.ps1",
        "bash missing.sh",
        "cat run.sh",
    ],
)
def test_normal_work_and_plain_text_pass(tmp_path: Path, command: str) -> None:
    (tmp_path / "run.sh").write_text(f"{TRAP}\n", encoding="utf-8")

    assert not _answer(command, tmp_path)


def test_native_windows_is_not_affected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(windows, "ON_LINUX", False)

    assert not _answer(TRAP, tmp_path)


@pytest.mark.parametrize("name", ["basicly.toml", "basicly.d/harness.toml", "basicly.local.toml"])
def test_the_project_setting_refuses_every_start(tmp_path: Path, name: str) -> None:
    (tmp_path / "basicly.d").mkdir()
    (tmp_path / "inner").mkdir()
    (tmp_path / name).write_text(
        "[hooks.windows-programs]\nrefuse_every_start = true\n", encoding="utf-8"
    )

    for command in ("cmd.exe /c ver", "powershell.exe -Command Get-Date", "pwsh.exe"):
        assert "refuse_every_start" in _answer(command, tmp_path / "inner")
    assert not _answer("rg 'cmd.exe /c ver' .", tmp_path)


def test_a_broken_setting_keeps_the_fixed_rule(tmp_path: Path) -> None:
    (tmp_path / "basicly.toml").write_text("[hooks", encoding="utf-8")

    assert "Bypass or Unrestricted" in _answer(TRAP, tmp_path)


def test_the_docs_name_the_limit() -> None:
    text = (HOOKS / "README.md").read_text(encoding="utf-8")

    assert "a program that starts the `.exe` by itself" in text


@pytest.mark.parametrize(
    "command",
    [
        "powershell.exe -NoProfile ./run.ps1",
        "powershell.exe -NoProfile 'C:/My Dir/run.ps1'",
        "powershell.exe -NoProfile 'Start-Process notepad -WindowStyle Hidden'",
        "cat run.ps1 | powershell.exe -NoProfile -Command - 2>&1",
        "powershell.exe -Command - < run.ps1",
        "powershell.exe -Command - <<'EOF'\nGet-Date\nEOF",
        "cmd.exe //c run.bat",
        "cmd.exe /c start /min run.bat",
        'cmd.exe /c "C:/My Dir/run.bat"',
        'cmd.exe /c "$(wslpath -w run.bat)"',
        f"cd /mnt/c && \\\n  {TRAP}",
        f"# don't stop here\n{TRAP}",
        'PS=$(command -v powershell.exe); "$PS" -ep bypass -c dir',
        "PS=$(command -v powershell.exe 2>/dev/null); $PS -ep bypass -c dir",
        "function run { " + TRAP + "; }; run",
        "powershell.exe -NoProfile <run.ps1",
        '"$HOME/x.sh" </dev/null; cmd.exe /c "$DIR/My Dir/run.bat"',
        "run() { " + TRAP + "; }; run",
        f"sudo -E {TRAP}",
        f"sudo -u me {TRAP}",
        f"cat <<EOF | bash\n{TRAP}\nEOF",
        "bash -o pipefail x.sh",
    ],
)
def test_the_gaps_of_the_review_are_closed(tmp_path: Path, command: str) -> None:
    (tmp_path / "x.sh").write_text(f"# don't stop here\n{TRAP}\n", encoding="utf-8")

    assert _answer(command, tmp_path)


@pytest.mark.parametrize(
    "command",
    [
        f"# don't push\ngit commit -m 'x; {TRAP} refused'",
        "powershell.exe -NoProfile -Command 'Get-Content a.txt -Encoding BigEndianUnicode'",
        "cmd.exe /c ping -n 1 -w 1 host",
        "powershell.exe -Command 'Get-ChildItem -File *.ps1'",
        "powershell.exe -NoProfile -Command Get-Date 2>/dev/null",
        "cmd.exe /c ver > out.txt",
        "cmd.exe /c ver </dev/null",
        "powershell.exe -NoProfile -Command Get-Date < /dev/null",
        "powershell.exe -Command '$f = Get-Item C:/x/a.ps1'",
    ],
)
def test_the_false_refusals_of_the_review_are_gone(tmp_path: Path, command: str) -> None:
    assert not _answer(command, tmp_path)


def test_a_lookup_of_the_program_passes_the_strict_setting(tmp_path: Path) -> None:
    (tmp_path / "basicly.toml").write_text(
        "[hooks.windows-programs]\nrefuse_every_start = true\n", encoding="utf-8"
    )

    assert not _answer("command -v powershell.exe", tmp_path)
    assert _answer("cd /tmp && \\\n powershell.exe -Command Get-Date", tmp_path)


def test_a_script_is_read_once_in_a_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "loop.sh").write_text("bash loop.sh\n" * 40, encoding="utf-8")
    read: list[Path] = []
    real = Path.read_text

    def counting(self: Path, *args, **options) -> str:
        read.append(self)
        return real(self, *args, **options)

    monkeypatch.setattr(Path, "read_text", counting)

    assert not _answer("bash loop.sh", tmp_path)
    assert [path.name for path in read].count("loop.sh") == 1


def test_the_setting_is_known_to_the_project_config(tmp_path: Path) -> None:
    (tmp_path / "basicly.toml").write_text(
        "[hooks.windows-programs]\nrefuse_every_start = true\n", encoding="utf-8"
    )

    assert not unknown_config_keys(tmp_path)
