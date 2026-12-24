from __future__ import annotations

import math
import os
import signal
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from types import FrameType

SECONDS = 8.0
LETTERS = 2_000_000
ADVICE = (
    "guard: refusing, because a check could not finish. Split the command into several "
    "commands, or give a long text from a file.\n"
)


class BudgetError(Exception):
    pass


class LateError(Exception):
    pass


class Budget:
    def __init__(self) -> None:
        self.letters = math.inf
        self.end = math.inf

    def refill(self, really: bool = True) -> None:
        self.letters = LETTERS if really else math.inf

    def spend(self, letters: int) -> None:
        self.letters -= letters
        if self.letters < 0:
            raise BudgetError(f"the command grows to more than {LETTERS:,} letters")
        if time.monotonic() > self.end:
            raise LateError(late())


BUDGET = Budget()
spend = BUDGET.spend


def late() -> str:
    return f"the checks need more than {SECONDS:g} seconds"


def ring(_number: int, _frame: FrameType | None) -> None:
    raise LateError(late())


def fault(error: Exception) -> str:
    return str(error) if isinstance(error, BudgetError) else type(error).__name__


def leave() -> None:
    os.write(sys.stderr.fileno(), f"guard: stopped: {late()}\n{ADVICE}".encode())
    os._exit(2)


@contextmanager
def alarmed() -> Iterator[None]:
    if hasattr(signal, "setitimer") and threading.current_thread() is threading.main_thread():
        before = signal.signal(signal.SIGALRM, ring)
        signal.setitimer(signal.ITIMER_REAL, SECONDS, 0.5)
        try:
            yield
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, before)
        return
    watchdog = threading.Timer(SECONDS, leave)
    watchdog.daemon = True
    watchdog.start()
    try:
        yield
    finally:
        watchdog.cancel()


@contextmanager
def limited(really: bool = True) -> Iterator[None]:
    if not really:
        yield
        return
    BUDGET.end = time.monotonic() + SECONDS
    try:
        with alarmed():
            yield
    finally:
        BUDGET.letters = BUDGET.end = math.inf
