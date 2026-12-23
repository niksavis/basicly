from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from basicly import worktree


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


@dataclass
class Repo:
    root: Path
    origin: Path
    main: Path
    other: Path

    def lane(self, name: str, commits: int = 1, push: bool = True, saved: bool = True) -> Path:
        path = self.main.parent / f"{self.main.name}.worktrees" / name
        base = git(self.main, "rev-parse", "HEAD")
        git(self.main, "worktree", "add", "-q", "-b", f"harness/{name}", str(path), base)
        if saved:
            worktree.save_session(
                worktree.Session(name, f"harness/{name}", "main", base, str(path), ""), self.main
            )
        for number in range(commits):
            (path / f"{name}-{number}.txt").write_text(f"{number}\n", encoding="utf-8")
            git(path, "add", ".")
            git(path, "commit", "-q", "-m", f"work {number}")
        if push and commits:
            git(path, "push", "-q", "origin", f"harness/{name}")
        return path

    def land(self, name: str) -> None:
        git(self.other, "fetch", "-q", "origin")
        git(self.other, "merge", "-q", "--no-ff", "-m", f"land {name}", f"origin/harness/{name}")
        git(self.other, "push", "-q", "origin", "main")

    def pull(self) -> None:
        git(self.main, "pull", "-q", "--ff-only")

    def branches(self) -> str:
        return git(self.main, "branch", "--list", "harness/*")


def make_repo(tmp_path: Path) -> Repo:
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(origin, "config", "maintenance.auto", "false")
    main = tmp_path / "proj"
    git(tmp_path, "clone", "-q", "-c", "maintenance.auto=false", str(origin), str(main))
    (main / "README.md").write_text("x\n", encoding="utf-8")
    git(main, "add", ".")
    git(main, "commit", "-q", "-m", "start")
    git(main, "push", "-q", "-u", "origin", "main")
    git(main, "remote", "set-head", "origin", "main")
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", "-c", "maintenance.auto=false", str(origin), str(other))
    return Repo(tmp_path, origin, main, other)


def no_records(_main: Path) -> tuple[dict[str, str], tuple[tuple[str, str], ...]]:
    return {}, ()
