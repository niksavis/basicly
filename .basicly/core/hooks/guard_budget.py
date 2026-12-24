from __future__ import annotations

import math

SECONDS = 8.0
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


def fault(error: Exception) -> str:
    return str(error) if isinstance(error, BudgetError) else type(error).__name__
