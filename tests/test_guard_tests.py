from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

HOOKS = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "hooks"
NEW = [f"tests/test_new{index}.py" for index in range(1, 8)]
OLD = [f"tests/test_old{index}.py" for index in range(1, 4)]
RUN = f"uv run pytest {NEW[0]} -q"
SWEEP = """import subprocess
for number in range(5):
    subprocess.run(["uv", "run", "pytest", "tests/test_new1.py", "-q"])
"""
POOL = """import subprocess
from concurrent.futures import ThreadPoolExecutor
def one(number):
    subprocess.run("uv run pytest tests/test_new1.py -q", shell=True)
with ThreadPoolExecutor(8) as pool:
    list(pool.map(one, range(20)))
"""
HELPER = """import subprocess, sys
def one():
    subprocess.run([sys.executable, "-m", "pytest", "tests/test_new1.py"])
while True:
    one()
"""
ONCE = """import subprocess
FILES = ["tests/test_new1.py", "tests/test_new2.py"]
subprocess.run(["uv", "run", "pytest", *FILES, "-q"])
for name in FILES:
    subprocess.run(["uv", "run", "pytest", name])
for number in range(3):
    print(number)
"""


COPY = "timeout 60 taskset -c 16 python -m unittest tests.test_run_tests"
COPIES = f"""import subprocess
for number in range(1, 8):
    subprocess.run("{COPY}", shell=True, cwd=f"copy{{number}}")
"""

REFUSED = [
    (f"for c in 1 2 3 4 5 6 7; do (cd copy$c && {COPY}); done", "in a loop"),
    (
        f"cat > run.sh <<'EOF'\nfor c in copy1 copy2; do cd $c; {COPY}; done\nEOF\nbash run.sh",
        "in a loop",
    ),
    (f"python - <<'EOF'\n{COPIES}EOF", "in a loop"),
    ("; ".join(f"(cd copy{n} && {COPY})" for n in range(1, 8)), "more than 2 times"),
    (f"{RUN}; {RUN}; {RUN}", "more than 2 times"),
    (
        "python -m unittest "
        + " ".join(f"tests.test_{k}{n}" for k in ("old", "new") for n in (1, 2, 3)),
        "3 of them unchanged",
    ),
    ("npm test -- " + " ".join(f"web/{n}.test.ts" for n in range(6)), "6 test files"),
    ("for f in a b c d e f; do npm test -- web/$f.test.ts; done", "6 test files"),
    (f"(cd /tmp && ls); uv run pytest {OLD[0]} -q", "unchanged test file"),
    (f"cd /tmp && ls; cd - && uv run pytest {OLD[0]} -q", "unchanged test file"),
    (
        f'cat > "$SCRATCH/run.py" <<\'EOF\'\n{SWEEP}EOF\npython3 "$SCRATCH/run.py"',
        "in a loop",
    ),
    ("until false; do :; done", "artificial load"),
    ("for f in a b; do npm test; done", "npm test"),
    ("for i in 1 2; do npm test -- web/one.test.ts; done", "in a loop"),
    (f"for k in $(cat names); do uv run pytest {NEW[0]} -k $k; done", "does not show"),
    ("python -X utf8 -m pytest", "whole suite"),
    ("python -W ignore -m pytest -q", "whole suite"),
    ("python3 -B -I -m pytest", "whole suite"),
    ("python -Xutf8 -Bm pytest", "whole suite"),
    ("uv run python -X utf8 -m pytest -q", "whole suite"),
    ("python -m unittest", "whole suite"),
    ("python -X utf8 -m unittest -v", "whole suite"),
    ("python -m unittest discover", "test set"),
    ("python -m unittest discover -s tests -p 'test_*.py'", "test set"),
    ("python -m unittest tests", "test set"),
    ("unittest-parallel -j 8", "test set"),
    ("python -m unittest_parallel", "test set"),
    ("coverage run -m pytest", "whole suite"),
    (f"uv run pytest {OLD[0]} -q", "unchanged test file"),
    (f"uv run pytest {NEW[0]} {OLD[0]} -q", "1 of them unchanged"),
    (f"cd tests; cd .. && uv run pytest {OLD[0]}", "unchanged test file"),
    (f"for i in 1 2 3; do {RUN}; done", "in a loop"),
    (f"for i in $(seq 20); do {RUN} || break; done", "in a loop"),
    (f"for ((i=0;i<5;i++)); do {RUN}; done", "in a loop"),
    (f"while true; do {RUN}; sleep 1; done", "in a loop"),
    (f"until {RUN}; do sleep 1; done", "in a loop"),
    (f"while {RUN}; do :; done", "in a loop"),
    (f"repeat 5 {RUN}", "in a loop"),
    (f"repeat 5; do {RUN}; done", "in a loop"),
    (f"for i in 1 2; do timeout 60 bash -c '{RUN}'; done", "in a loop"),
    ("for i in 1 2; do python -m unittest tests.test_new1; done", "in a loop"),
    (f"uv run pytest {NEW[0]} --count 5", "--count"),
    (f"uv run pytest {NEW[0]} --count=5", "--count"),
    (f"uv run pytest {NEW[0]} --flake-finder", "--flake-finder"),
    (f"seq 5 | xargs -I{{}} {RUN}", "in a loop"),
    (f"seq 5 | parallel {RUN}", "in a loop"),
    (f"watch -n 5 '{RUN}'", "in a loop"),
    (f"for t in {OLD[0]} {OLD[1]}; do uv run pytest $t; done", "unchanged"),
    ("for t in $(ls tests); do uv run pytest $t; done", "does not show"),
    ("for t in tests/test_*.py; do uv run pytest $t; done", "does not show"),
    ("while read -r t; do uv run pytest $t; done < list", "does not show"),
    (f"for t in {NEW[0]} {NEW[0]}; do uv run pytest $t; done", "more than once"),
    (f"{RUN} -n 5", "with 5 workers"),
    (f"{RUN} -n16", "with 16 workers"),
    (f"{RUN} -n auto", "with auto workers"),
    (f"{RUN} --numprocesses=logical", "with logical workers"),
    (f"{RUN} -n $(nproc)", "workers"),
    ("cargo test one -j 8", "with 8 workers"),
    ("stress-ng --cpu 8", "artificial load"),
    ("timeout 60 stress -c 4", "artificial load"),
    ("while :; do :; done", "artificial load"),
    ("while true; do true; done &", "artificial load"),
    ("for ((;;)); do :; done", "artificial load"),
    ("for i in 1 2; do (while :; do :; done) & done", "artificial load"),
    ("yes > /dev/null &", "artificial load"),
    ("python -c 'while True: pass'", "artificial load"),
    (f"bash <<'EOF'\nfor i in 1 2 3; do {RUN}; done\nEOF", "in a loop"),
    (f"python - <<'EOF'\n{SWEEP}EOF", "in a loop"),
    (f"python - <<'EOF'\n{POOL}EOF", "in a loop"),
    (f"python - <<'EOF'\n{HELPER}EOF", "in a loop"),
    (f"cat > run.sh <<'EOF'\nfor i in 1 2 3; do {RUN}; done\nEOF\nbash run.sh", "in a loop"),
    (f"cat > run.py <<'EOF'\n{SWEEP}EOF\nuv run python run.py", "in a loop"),
    ("bash sweep.sh", "started by 'bash sweep.sh'"),
    ("./sweep.sh", "in a loop"),
    ("timeout 900 bash ./sweep.sh", "in a loop"),
    ("python sweep.py", "in a loop"),
    ("uv run sweep.py", "in a loop"),
    ("bash whole.sh", "whole suite"),
    ("bash -c 'uv run pytest'", "whole suite"),
    ("env A=1 timeout 60 nice taskset -c 0-3 uv run pytest -q", "whole suite"),
]

ALLOWED = [
    COPY,
    f"(cd copy1 && {COPY}); (cd copy2 && {COPY})",
    f"uv run pytest {NEW[0]} -k one; uv run pytest {NEW[0]} -k two; uv run pytest {NEW[0]} -k six",
    "python -m unittest tests.test_old1 tests.test_old2 tests.test_new1",
    "python -m unittest tests.test_old1.Case.test_one",
    "python -m unittest " + " ".join(f"tests.test_new{n}" for n in range(1, 8)),
    "npm test -- " + " ".join(NEW),
    "python -m unittest discover -s tests -p test_old1.py",
    "for t in tests.test_old1 tests.test_old2; do python -m unittest $t; done",
    f"n=$(cd tests && ls | wc -l); {RUN}",
    f"(cd tests && ls) && {RUN}",
    f"bash -c 'cd tests && ls'; {RUN}",
    f"pushd tests; ls; popd; {RUN}",
    f"cd tests && ls; cd - && {RUN}",
    f"cd tests && cd .. && {RUN}",
    f"cat <(cd tests && ls); {RUN}",
    f't() {{ uv run pytest "$1" -q; }}; t {NEW[0]}',
    f't() {{ uv run pytest "$@" -q; }}; t {NEW[0]}',
    f'while read -r l; do echo "$l"; done < <({RUN})',
    f'while read -r l; do echo "$l"; done <<< "$({RUN})"',
    f"uv run pytest {NEW[0]} -k help",
    "yes 2>/dev/null | head -3",
    "for f in moved placed; do npm test -- --file web/$f.test.ts; done",
    f"for k in one two; do uv run pytest {NEW[0]} -k $k; done",
    "python -m unittest " + " ".join(f"tests.test_new1.Case.test_{n}" for n in range(9)),
    "cd ~nosuchuser; ls",
    f"{RUN} -n 4",
    f"uv run pytest {' '.join(NEW)} -q -n 4",
    f"uv run pytest {NEW[0]}::test_one {NEW[1]}::test_two -q",
    f"uv run pytest '{NEW[0]}::test_one[a=1]' -q",
    f"python -m pytest -q -p no:cacheprovider {NEW[0]}",
    f"python -X utf8 -m pytest -q {NEW[0]}",
    f"uv run --with pytest python -B -m pytest -q {NEW[0]}",
    "python -m unittest tests.test_new1",
    "python -m unittest tests.test_new1.Case.test_one tests.test_new2",
    f"python -m unittest {NEW[0]}",
    "python -m unittest discover -p test_new1.py",
    "python -m unittest discover -s tests -p test_new1.py",
    f"{RUN}; {RUN}",
    f"for t in {NEW[0]} {NEW[1]}; do uv run pytest $t -q; done",
    f'for t in {NEW[0]} {NEW[1]}; do uv run pytest "${{t}}::test_one" -q; done',
    "for t in tests.test_new1 tests.test_new2; do python -m unittest $t; done",
    f"for i in 1 2 3; do echo $i; done; {RUN}",
    f"until curl -s localhost; do sleep 1; done; {RUN}",
    "for f in *.txt; do wc -l $f; done",
    "while [ ! -f done.txt ]; do sleep 2; done",
    "for i in 1 2; do total=$((total+i)); done",
    "uv run pytest --help",
    "python -m unittest -h",
    "yes | head -3",
    "echo 'for i in 1 2; do pytest; done'",
    "rg -n 'python -m pytest' docs",
    "git commit -m 'run pytest in a loop later'",
    "cat > notes.md <<'EOF'\nfor i in 1 2; do pytest; done\nEOF",
    f"python - <<'EOF'\n{ONCE}EOF",
    "bash held.sh",
    "bash once.sh",
    "bash missing.sh",
    "bash large.sh",
    f"uv run pytest tests/test_module_one.py {NEW[0]} -q",
    f"cd tests && cd .. && {RUN}",
    "which stress-ng",
    "command -v pytest uv; command -V pytest",
    'for p in $(pgrep -f "[i]dle"); do kill "$p"; done',
    "for d in */; do :; done",
    "python - <<'EOF'\nprint(\"\\$\")\nEOF",
]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("basicly_guard_tests_test", HOOKS / "guard.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load()


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=root,
        check=True,
        capture_output=True,
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
    )


def _files(root: Path, texts: dict[str, str]) -> None:
    for name, text in texts.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")


@pytest.fixture(scope="module")
def checkout(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("checkout")
    loop = f"for i in 1 2 3; do\n  {RUN}\ndone\n"
    held = {**dict.fromkeys([*OLD, "tests/test_module_one.py"], "x = 1\n"), "held.sh": loop}
    _files(root, held)
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    _files(root, dict.fromkeys(NEW, "x = 1\n"))
    _files(root, {"src/module.py": "x = 1\n", "sweep.sh": "#!/bin/sh\n" + loop, "sweep.py": SWEEP})
    _files(root, {"whole.sh": "uv run pytest -q\n", "once.sh": f"set -e\n{RUN}\n"})
    _files(root, {"large.sh": loop + "#" * 600_000})
    return root


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    monkeypatch.delenv("BASICLY_HOLDER", raising=False)


def _answer(command: str, cwd: Path, **fields: str) -> str:
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd), **fields}
    checks = tuple(one for one in guard.PRE_CHECKS if one.check_id == "local-test-guard")
    outcome = guard.evaluate(checks, payload)
    assert "failed" not in outcome.err.partition(":")[0]
    assert "local-test-guard failed" not in outcome.err
    return outcome.err if outcome.code == 2 else ""


@pytest.mark.parametrize(("command", "case"), REFUSED)
def test_a_large_or_repeated_run_is_refused(checkout: Path, command: str, case: str) -> None:
    assert case in _answer(command, checkout)


@pytest.mark.parametrize("command", ALLOWED)
def test_a_small_run_is_allowed(checkout: Path, command: str) -> None:
    assert _answer(command, checkout) == ""


@pytest.mark.parametrize(
    "command", ["uv run pytest", f"for i in 1 2; do {RUN}; done", "stress -c 2"]
)
def test_the_refusal_names_the_case_the_right_command_and_github(
    checkout: Path, command: str
) -> None:
    text = _answer(command, checkout)

    assert text.startswith("local-test-guard: refusing ")
    assert "run each test file that you changed once" in text or "with sleep" in text
    assert "belong to GitHub" in text


def test_more_than_five_files_are_refused_when_git_shows_no_change(tmp_path: Path) -> None:
    six = "uv run pytest " + " ".join(NEW[:6])

    assert "6 test files" in _answer(six, tmp_path)
    assert _answer("uv run pytest " + " ".join(NEW[:5]), tmp_path) == ""


def test_more_than_five_files_pass_when_each_is_the_test_of_a_changed_module(
    checkout: Path,
) -> None:
    names = [f"unit{letter}" for letter in "abcdef"]
    _files(checkout, {f"src/{name}.py": "x = 1\n" for name in names})
    _files(checkout, {f"tests/test_{name}.py": "x = 1\n" for name in names})
    changed = frozenset(f"src/{name}.py" for name in names)
    place = sys.modules["guard_tests"].Place(checkout)
    place.changed, place.planned = changed, frozenset()
    run = sys.modules["guard_runners"].Run("pytest", [f"tests/test_{name}.py" for name in names])
    gone = sys.modules["guard_runners"].Run("pytest", ["tests/test_gone.py"])

    assert sys.modules["guard_tests"].lt_file_case(run, place) == ""
    place.changed = frozenset({"src/gone.py"})
    assert "missing test file" in sys.modules["guard_tests"].lt_file_case(gone, place)


def test_a_session_on_a_github_runner_may_run_everything(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")

    assert _answer("uv run pytest", checkout, session_id="s-1") == ""
    assert _answer("uv run pytest", checkout, session_id="fixture")


@pytest.mark.parametrize(
    "command",
    [
        f"foreach ($i in 1..5) {{ {RUN} }}",
        f"1..5 | % {{ {RUN} }}",
        f"while ($true) {{ {RUN} }}",
        f"do {{ {RUN} }} while ($LASTEXITCODE -eq 0)",
        "while ($true) {}",
        "python -X utf8 -m pytest",
    ],
)
def test_a_powershell_loop_is_refused(checkout: Path, command: str) -> None:
    payload = {"tool_name": "PowerShell", "tool_input": {"command": command}, "cwd": str(checkout)}

    outcome = guard.evaluate(guard.PRE_CHECKS, payload)

    assert outcome.code == 2
    assert "local-test-guard: refusing" in outcome.err


@pytest.mark.parametrize(
    "command",
    [
        f"do {{ Start-Sleep 1 }} while (-not (Test-Path x)); if (Test-Path x) {{ {RUN} }}",
        f"Get-ChildItem | % Name; if ($?) {{ {RUN} }}",
    ],
)
def test_a_powershell_run_after_a_loop_is_allowed(checkout: Path, command: str) -> None:
    payload = {"tool_name": "PowerShell", "tool_input": {"command": command}, "cwd": str(checkout)}

    assert guard.evaluate(guard.PRE_CHECKS, payload).err == ""


@pytest.mark.parametrize("start", ["uv run --directory", "uv --directory", "env -C"])
def test_a_run_is_judged_in_the_folder_that_the_command_names(
    checkout: Path, tmp_path: Path, start: str
) -> None:
    run = "uv run pytest" if start != "uv run --directory" else "pytest"
    run = "run pytest" if start == "uv --directory" else run

    assert _answer(f"{start} {checkout} {run} {NEW[0]} -q", tmp_path) == ""
    assert "unchanged" in _answer(f"{start} {checkout} {run} {OLD[0]} -q", tmp_path)
    code = f'import subprocess; subprocess.run(["pytest", "{OLD[0]}"], cwd="{checkout}")'
    assert "unchanged" in _answer(f"python -c '{code}'", tmp_path)


def test_a_powershell_loop_over_changed_files_is_allowed(checkout: Path) -> None:
    command = f"foreach ($t in '{NEW[0]}','{NEW[1]}') {{ uv run pytest $t -q }}"
    payload = {"tool_name": "PowerShell", "tool_input": {"command": command}, "cwd": str(checkout)}

    assert guard.evaluate(guard.PRE_CHECKS, payload).code == 0


def test_the_guard_modules_are_the_ones_of_this_checkout() -> None:
    assert Path(str(sys.modules["guard_tests"].__file__)).parent == HOOKS
