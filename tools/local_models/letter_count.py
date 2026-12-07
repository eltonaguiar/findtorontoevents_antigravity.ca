#!/usr/bin/env python3
"""Character-level facts in code, because the tokenizer cannot see them.

Measured 2026-12-07 (updates/2026-12-07-speculative-decoding-lora-and-fleet-aliases.md §7):
`qwen3-4b` — base and LoRA, rank 16 and rank 64 — all answer "2" when asked how
many r's are in "strawberry". Asked to spell the word it emits
`r,s,t,r,w,r,b,y`, dropping the `a` and both `e`s. It never sees the characters
inside the tokens `straw` / `berry`, so no prompt, rank or dataset fixes this.

Callers that need letter counts should call this instead of the model.

    python3 tools/local_models/letter_count.py strawberry r        # 3
    python3 tools/local_models/letter_count.py --json "mississippi" s
    python3 tools/local_models/letter_count.py --explain strawberry r
    python3 tools/local_models/letter_count.py --self-test

Exit codes: 0 ok, 2 bad usage. The count is 0 when the letter is absent.
"""

from __future__ import annotations

import argparse
import json
import sys

# Characters that count as "letters" for --explain's ignore-non-letters default.
# Deliberately generous: accented and non-Latin characters are letters too.
NON_LETTERS = set(" \t\n\r.,;:!?'\"-_()[]{}<>/\\|@#$%^&*+=~`")


def count_letters(word: str, letter: str, ignore_non_letters: bool = True) -> int:
    """Count occurrences of `letter` in `word`, case-sensitively after lowering.

    `letter` must be exactly one character. Raises ValueError otherwise.
    """
    if len(letter) != 1:
        raise ValueError(f"letter must be one character, got {letter!r}")
    target = letter.lower()
    hits = 0
    for ch in word:
        if ignore_non_letters and ch in NON_LETTERS:
            continue
        if ch.lower() == target:
            hits += 1
    return hits


def explain(word: str, letter: str, ignore_non_letters: bool = True) -> dict:
    """Return positions too, so a caller can show its work instead of asserting."""
    target = letter.lower()
    positions = [
        i
        for i, ch in enumerate(word)
        if ch.lower() == target and not (ignore_non_letters and ch in NON_LETTERS)
    ]
    return {"word": word, "letter": letter, "count": len(positions), "positions": positions}


SELF_TEST_CASES = [
    ("strawberry", "r", 3),
    ("strawberry", "a", 1),
    ("strawberry", "e", 1),
    ("mississippi", "s", 4),
    ("mississippi", "i", 4),
    ("banana", "a", 3),
    ("tomorrow", "o", 3),
    ("academic", "a", 2),
    ("Hello, world!", "l", 3),
    ("banana", "z", 0),
    ("BANANA", "a", 3),
]


def _self_test() -> int:
    failures = 0
    for word, letter, want in SELF_TEST_CASES:
        got = count_letters(word, letter)
        if got != want:
            failures += 1
            print(f"FAIL {word!r}/{letter!r}: want {want}, got {got}")
        else:
            print(f"ok   {word!r}/{letter!r} = {got}")
    print(f"\n{len(SELF_TEST_CASES) - failures}/{len(SELF_TEST_CASES)} passed")
    return 0 if failures == 0 else 1


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description="Count a character in a string, exactly.")
    p.add_argument("word", nargs="?")
    p.add_argument("letter", nargs="?")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--explain", action="store_true", help="include match positions")
    p.add_argument(
        "--keep-punctuation",
        action="store_true",
        help="also count matches on punctuation/whitespace characters",
    )
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args(argv)

    if args.self_test:
        return _self_test()

    if not args.word or not args.letter:
        p.error("word and letter are required (or pass --self-test)")
    if len(args.letter) != 1:
        p.error(f"letter must be exactly one character, got {args.letter!r}")

    ignore_non_letters = not args.keep_punctuation
    if args.explain or args.json:
        out = explain(args.word, args.letter, ignore_non_letters)
        print(json.dumps(out) if args.json else out["count"])
        return 0

    print(count_letters(args.word, args.letter, ignore_non_letters))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
