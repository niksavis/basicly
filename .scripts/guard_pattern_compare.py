import importlib
import random
import sys

PIECES = (
    *(
        "((",
        "$((",
        "))",
        ")",
        "(",
        "a",
        "b1",
        "9",
        "9a",
        "_",
        "é",
        "éa",
        "1a1",
        " ",
        "\t",
        "-",
        "-a",
    ),
    *(".", "/", "a b", "a -b", "1 a", "\n", "+", ";", "'", '"', "$x", "x++", "i<9", " a", "a/b"),
    *("٣", "٣a", "ab ", "ab \t-", "\\", "`", "&&", "|", chr(160), "\r", "a.", "a_1 .", "0x1f", ","),
)
TEXTS = 1_000_000


def load(folder: str, module: str) -> object:
    for name in [name for name in sys.modules if name.startswith("guard_")]:
        del sys.modules[name]
    sys.path.insert(0, folder)
    found = importlib.import_module(module)
    sys.path.pop(0)
    return found


def main() -> int:
    base, head, seed = sys.argv[1], sys.argv[2], int(sys.argv[3])
    old = load(base, "guard_words").ARITHMETIC
    new = load(head, "guard_memory").ARITHMETIC
    source = random.Random(seed)
    matched = different = 0
    for _ in range(TEXTS):
        middle = "".join(source.choice(PIECES) for _ in range(source.randint(0, 16)))
        text = source.choice(("((", "$((")) + middle + source.choice(("))", "", ")) x", "a))"))
        before, after = old.match(text), new.match(text)
        matched += before is not None
        if (before and before.span()) != (after and after.span()):
            different += 1
            if different <= 5:
                print(repr(text), before, after)
    print(f"texts {TEXTS} matched {matched} different {different}")
    return 1 if different or not matched else 0


if __name__ == "__main__":
    sys.exit(main())
