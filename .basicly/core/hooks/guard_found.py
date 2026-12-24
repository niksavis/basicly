from __future__ import annotations

from collections.abc import Callable

from guard_budget import ADVICE
from guard_shell import Outcome, combine_output

Reply = Callable[[Outcome], Outcome]
Part = list[object]


def keep(_part: Part) -> None:
    return


class Found:
    def __init__(self, tell: Callable[[Part], None] = keep) -> None:
        self.tell = tell
        self.code = 0
        self.outs: list[str] = []
        self.errs: list[str] = []
        self.stopped = False
        self.running = ""
        self.ended = False

    def start(self, check_id: str) -> None:
        self.running = check_id
        self.tell(["start", check_id])

    def add(self, code: int, out: str, err: str) -> None:
        self.outs.append(out)
        self.errs.append(err)
        self.code = self.code or code
        self.tell(["add", code, out, err])

    def fail(self, line: str, stopped: bool) -> None:
        self.errs.append(f"guard: {line}\n")
        self.stopped = self.stopped or stopped
        self.tell(["fail", line, stopped])

    def end(self) -> None:
        self.ended = True
        self.tell(["end"])

    def hear(self, part: Part) -> None:
        name, *values = part
        getattr(self, str(name))(*values)

    def outcome(self) -> Outcome:
        try:
            out = combine_output(self.outs)
        except ValueError:
            out = "".join(self.outs)
        advice = ADVICE * (self.stopped and self.code != 2)
        return Outcome(2 if self.stopped else self.code, out, "".join(self.errs) + advice)
