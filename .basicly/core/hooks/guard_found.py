from __future__ import annotations

import os
from collections.abc import Callable

from guard_budget import ADVICE, NOTE_SECONDS, disarm, late, leave_after
from guard_shell import Outcome, combine_output

Reply = Callable[[Outcome], Outcome]


class Found:
    def __init__(self) -> None:
        self.code = 0
        self.outs: list[str] = []
        self.errs: list[str] = []
        self.stopped = False
        self.running = ""
        self.left: int | None = None

    def add(self, outcome: Outcome) -> None:
        self.outs.append(outcome.out)
        self.errs.append(outcome.err)
        self.code = self.code or outcome.code

    def fail(self, line: str, stopped: bool) -> None:
        self.errs.append(f"guard: {line}\n")
        self.stopped = self.stopped or stopped

    def outcome(self) -> Outcome:
        try:
            out = combine_output(self.outs)
        except ValueError:
            out = "".join(self.outs)
        advice = ADVICE * (self.stopped and self.code != 2)
        return Outcome(2 if self.stopped else self.code, out, "".join(self.errs) + advice)

    def leave(self, reply: Reply, note: Callable[[str], None]) -> None:
        if self.left is not None:
            os._exit(self.left)
        code = 2
        try:
            disarm()
            self.fail(f"stopped: {late()}", True)
            done = reply(self.outcome())
            put(1, done.out)
            put(2, done.err)
            code = self.left = done.code
            leave_after(NOTE_SECONDS, code)
            note(self.running)
        finally:
            os._exit(code)


def put(stream: int, text: str) -> None:
    data = text.encode("utf-8", "replace")
    while data:
        data = data[os.write(stream, data) :]
