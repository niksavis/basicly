from __future__ import annotations

import contextlib
import json
import os
import select
import signal
import sys
import threading
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, NoReturn

import guard_budget
from guard_found import Found

if TYPE_CHECKING:
    from guard_shell import Outcome

NOTE_SECONDS = 1.0
DEEPER = 200
Work = Callable[[Found], None]


def put(stream: int, text: str) -> None:
    data = text.encode("utf-8", "backslashreplace")
    while data:
        data = data[os.write(stream, data) :]


def dig() -> None:
    sys.setrecursionlimit(sys.getrecursionlimit() + DEEPER)


def kill(child: int) -> None:
    if sys.platform != "win32":
        for end in (os.killpg, os.kill):
            with contextlib.suppress(OSError):
                end(child, signal.SIGKILL)


def end_with_parent(alive: int) -> None:
    os.read(alive, 1)
    kill(os.getpid())


def judge(work: Work, report: int, alive: int, others: tuple[int, int]) -> NoReturn:
    try:
        for other in others:
            os.close(other)
        if sys.platform != "win32":
            os.setpgid(0, 0)
            signal.signal(signal.SIGALRM, signal.SIG_DFL)
            signal.signal(signal.SIGPIPE, signal.SIG_DFL)
            signal.setitimer(signal.ITIMER_REAL, guard_budget.SECONDS + NOTE_SECONDS)
        dig()
        threading.Thread(target=end_with_parent, args=(alive,), daemon=True).start()
        found = Found(lambda part: put(report, json.dumps(part) + "\n"))
        work(found)
        sys.stdout.flush()
        sys.stderr.flush()
        found.end()
    finally:
        os._exit(0)


def listen(report: int, found: Found) -> None:
    end, held = time.monotonic() + guard_budget.SECONDS, b""
    while not found.ended and (left := end - time.monotonic()) > 0:
        if not select.select([report], [], [], left)[0]:
            return
        heard = os.read(report, 65_536)
        if not heard:
            return
        *lines, held = (held + heard).split(b"\n")
        for line in lines:
            found.hear(json.loads(line))


class Limited:
    def __init__(self) -> None:
        self.found = Found()
        self.child = 0
        self.error: Exception | None = None

    def stop(self, began: float) -> None:
        if self.found.ended:
            return
        late = time.monotonic() - began >= guard_budget.SECONDS
        self.error = TimeoutError() if late else ChildProcessError()
        said = f"the checks need more than {guard_budget.SECONDS:g} seconds"
        self.found.fail(f"stopped: {said if late else 'a check ended the guard'}", True)

    def in_child(self, work: Work) -> None:
        if sys.platform == "win32":
            return
        report, tell = os.pipe()
        alive, life = os.pipe()
        self.child = os.fork()
        if not self.child:
            judge(work, tell, alive, (report, life))
        os.close(tell)
        os.close(alive)
        try:
            listen(report, self.found)
        finally:
            kill(self.child)
            os.close(report)
            os.close(life)

    def in_thread(self, work: Work) -> None:
        def run() -> None:
            with contextlib.suppress(BaseException):
                dig()
                work(self.found)
                self.found.end()

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        worker.join(guard_budget.SECONDS)

    def run(self, work: Work) -> None:
        began = time.monotonic()
        with contextlib.suppress(Exception):
            if sys.platform == "win32":
                self.in_thread(work)
            else:
                self.in_child(work)
        self.stop(began)
        if self.found.ended:
            self.wait()

    def wait(self) -> None:
        if self.child:
            os.waitpid(self.child, 0)

    def leave(self, done: Outcome, note: Callable[[], None]) -> NoReturn:
        def last() -> None:
            self.wait()
            note()

        code = 2
        try:
            put(1, done.out)
            put(2, done.err)
            code = done.code
            writer = threading.Thread(target=last, daemon=True)
            writer.start()
            writer.join(NOTE_SECONDS)
        finally:
            os._exit(code)
