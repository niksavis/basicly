from __future__ import annotations

import math
import os
import signal
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager

SECONDS = 8.0
NOTE_SECONDS = 1.0
LETTERS = 2_000_000
ADVICE = (
    "guard: refusing, because a check could not finish. Split the command into several "
    "commands, or give a long text from a file.\n"
)


class BudgetError(Exception):
    pass


class Budget:
    def __init__(self) -> None:
        self.letters = math.inf

    def refill(self, really: bool = True) -> None:
        self.letters = LETTERS if really else math.inf

    def spend(self, letters: int) -> None:
        self.letters -= letters
        if self.letters < 0:
            raise BudgetError(f"the command grows to more than {LETTERS:,} letters")


BUDGET = Budget()
spend = BUDGET.spend


def late() -> str:
    return f"the checks need more than {SECONDS:g} seconds"


def fault(error: Exception) -> str:
    return str(error) if isinstance(error, BudgetError) else type(error).__name__


def disarm() -> None:
    if sys.platform != "win32":
        signal.setitimer(signal.ITIMER_REAL, 0)


def leave_after(seconds: float, code: int) -> None:
    if sys.platform != "win32" and threading.current_thread() is threading.main_thread():
        signal.setitimer(signal.ITIMER_REAL, seconds)
        return
    last = threading.Timer(seconds, os._exit, (code,))
    last.daemon = True
    last.start()


@contextmanager
def alarmed(stop: Callable[[], None]) -> Iterator[None]:
    if sys.platform != "win32" and threading.current_thread() is threading.main_thread():
        before = signal.signal(signal.SIGALRM, lambda _number, _frame: stop())
        signal.setitimer(signal.ITIMER_REAL, SECONDS, 0.5)
        try:
            yield
        finally:
            disarm()
            signal.signal(signal.SIGALRM, before)
        return
    watchdog = threading.Timer(SECONDS, stop)
    watchdog.daemon = True
    watchdog.start()
    try:
        yield
    finally:
        watchdog.cancel()


@contextmanager
def limited(stop: Callable[[], None], really: bool = True) -> Iterator[None]:
    if not really:
        yield
        return
    try:
        with alarmed(stop):
            yield
    finally:
        BUDGET.letters = math.inf
