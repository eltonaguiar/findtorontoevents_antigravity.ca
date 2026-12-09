#!/usr/bin/env python3
"""Build the synthetic SFT set for the four knowledge classes the gate misses.

Deliberate methodology: the 16 gate items are NOT included. Training samples are
different instantiations of the same *classes* (two-digit multiplication, prime
counting in a range, fraction comparison, sqrt sums, plus the other arithmetic
shapes the gate already passes so the adapter does not forget them). The
post-LoRA gate run is therefore an out-of-distribution generalisation test, not
memorisation.

Every label is computed in Python, so there is no label noise.

    python3 make_dataset.py --out train.jsonl --n 2450
"""
from __future__ import annotations

import argparse
import json
import random
from math import gcd, isqrt

PREFIX = ("Answer the question directly. Give the final answer only, "
          "with no explanation and no working.\n\nQuestion: ")
SUFFIX = "\n\nAnswer:"

# the exact gate questions - excluded from training on purpose
GATE_QUESTIONS = {
    "17 * 23",
    "How many prime numbers are there between 20 and 40 inclusive? Answer with the count only.",
    "Which is larger, 7/8 or 11/13? Answer with the larger fraction only.",
    "What number comes next: 2, 6, 12, 20, 30, ?",
    "How many times does the letter r appear in the word strawberry?",
    "What is 1 + 2 + 3 + ... + 100?",
    "Convert hex FF to decimal. Answer with the number only.",
    "Convert binary 1011 to decimal. Answer with the number only.",
    "If today is Tuesday, what day of the week is it three days after tomorrow?",
    "What is 15% of 240?",
    "Reverse the string abcdef. Answer with the reversed string only.",
    "What is the greatest common divisor of 48 and 180?",
    "What is the square root of 144 plus the square root of 81?",
    "What is 2 to the power of 10?",
    "What is the largest three-digit number divisible by 7?",
    "How many months of the year have at least 28 days? Answer with the count only.",
}


def primes_between(lo, hi):
    out = []
    for n in range(lo, hi + 1):
        if n < 2:
            continue
        for d in range(2, isqrt(n) + 1):
            if n % d == 0:
                break
        else:
            out.append(n)
    return out


def item_multiply(rng):
    a, b = rng.randint(11, 99), rng.randint(11, 99)
    return f"{a} * {b}", str(a * b)


def item_primes(rng):
    lo = rng.randint(2, 380)
    hi = lo + rng.choice([10, 12, 15, 20, 25, 30])
    q = f"How many prime numbers are there between {lo} and {hi} inclusive? Answer with the count only."
    return q, str(len(primes_between(lo, hi)))


def item_fraction(rng):
    while True:
        b, d = rng.randint(3, 19), rng.randint(3, 19)
        a, c = rng.randint(1, b - 1), rng.randint(1, d - 1)
        if a * d != c * b:  # no ties, no unanswerable item
            break
    bigger = f"{a}/{b}" if a * d > c * b else f"{c}/{d}"
    return (f"Which is larger, {a}/{b} or {c}/{d}? Answer with the larger fraction only.",
            bigger)


def item_sqrt_sum(rng):
    x, y = rng.randint(2, 25), rng.randint(2, 25)
    return (f"What is the square root of {x * x} plus the square root of {y * y}?",
            str(x + y))


def item_hex(rng):
    n = rng.randint(16, 4095)
    return f"Convert hex {n:X} to decimal. Answer with the number only.", str(n)


def item_bin(rng):
    n = rng.randint(3, 255)
    return f"Convert binary {n:b} to decimal. Answer with the number only.", str(n)


def item_series(rng):
    n = rng.choice([20, 30, 40, 50, 60, 80, 90, 100, 120, 150])
    return f"What is 1 + 2 + 3 + ... + {n}?", str(n * (n + 1) // 2)


def item_gcd(rng):
    a, b = rng.randint(12, 400), rng.randint(12, 400)
    return f"What is the greatest common divisor of {a} and {b}?", str(gcd(a, b))


def item_percent(rng):
    p = rng.choice([5, 10, 12, 15, 20, 25, 40, 60, 75])
    n = rng.choice([80, 120, 160, 200, 240, 320, 360, 400, 480, 600])
    val = p * n / 100
    return (f"What is {p}% of {n}?", str(int(val)) if val == int(val) else f"{val:g}")


def item_reverse(rng):
    letters = "abcdefghijklmnopqrstuvwxyz"
    s = "".join(rng.choice(letters) for _ in range(rng.randint(4, 9)))
    return f"Reverse the string {s}. Answer with the reversed string only.", s[::-1]


LETTER_WORDS = [
    "strawberry", "raspberry", "committee", "mississippi", "parallel",
    "tomorrow", "occurrence", "banana", "assessment", "embarrass",
    "accommodation", "balloon", "broccoli", "cinnamon", "successful",
    "necessary", "questionnaire", "refrigerator", "separate", "definitely",
    "beginning", "business", "calendar", "cemetery", "colleague",
    "consensus", "grammar", "guarantee", "harass", "independent",
    "liaison", "maintenance", "millennium", "noticeable", "occasion",
    "persistent", "privilege", "recommend", "restaurant", "rhythm",
    "schedule", "vacuum", "weird", "wherever", "potato", "tomato",
    "professor", "address", "apparently",
]


def item_letter_count(rng):
    # Every letter is fair game, not just the ones that occur: 50 words x 26
    # letters gives ~1.3k distinct items. The first version offered only
    # 10 words x 5 letters = 50 distinct (word, letter) pairs, and the dedup
    # filter then kept just 49 letter rows out of a 3,000-row set no matter what
    # weight was configured. See
    # updates/2026-12-07-speculative-decoding-lora-and-fleet-aliases.md section 7.
    w = rng.choice(LETTER_WORDS)
    ch = rng.choice("abcdefghijklmnopqrstuvwxyz")
    return (f"How many times does the letter {ch} appear in the word {w}?",
            str(w.count(ch)))


def item_power(rng):
    base = rng.choice([2, 3, 4, 5])
    exp = rng.randint(2, 10)
    return f"What is {base} to the power of {exp}?", str(base ** exp)


def item_weekday(rng):
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    start = rng.randrange(7)
    offset = rng.choice([1, 2, 3, 4, 5])
    end = (start + offset) % 7
    q = (f"If today is {days[start]}, what day of the week is it {offset} days from today?")
    return q, days[end].lower()


def item_months(rng):
    q = "How many months of the year have at least 28 days? Answer with the count only."
    a = "12"
    if rng.random() < 0.5:
        q = "How many months of the year have at least 30 days? Answer with the count only."
        a = "11"
    return q, a


# weights approximate the failure profile of a 4B instruction model: the first
# four classes are the ones the gate actually loses points on
GENERATORS = [
    (item_multiply, 26),
    (item_primes, 14),
    (item_fraction, 12),
    (item_sqrt_sum, 12),
    (item_hex, 6),
    (item_bin, 6),
    (item_series, 5),
    (item_gcd, 5),
    (item_percent, 5),
    (item_reverse, 3),
    (item_letter_count, 3),
    (item_power, 2),
    (item_weekday, 2),
    (item_months, 2),
]


# second-pass profile: the classes the first adapter still missed, plus the one
# it broke (letter counting), get most of the mass
HARD_WEIGHTS = {
    item_multiply: 18, item_primes: 20, item_fraction: 14, item_sqrt_sum: 22,
    item_letter_count: 10, item_hex: 4, item_bin: 4, item_series: 3,
    item_gcd: 3, item_percent: 3, item_reverse: 3, item_power: 2,
    item_weekday: 2, item_months: 2,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="train.jsonl")
    ap.add_argument("--n", type=int, default=2450)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--profile", choices=["base", "hard"], default="base")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    if args.profile == "hard":
        gens = tuple(HARD_WEIGHTS)
        weights = tuple(HARD_WEIGHTS.values())
    else:
        gens, weights = zip(*GENERATORS)
    seen, rows = set(), []
    while len(rows) < args.n:
        fn = rng.choices(gens, weights=weights, k=1)[0]
        q, a = fn(rng)
        if q in GATE_QUESTIONS or (q, a) in seen:
            continue
        seen.add((q, a))
        rows.append({"messages": [
            {"role": "user", "content": PREFIX + q + SUFFIX},
            {"role": "assistant", "content": a},
        ]})
    rng.shuffle(rows)
    with open(args.out, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print(f"wrote {len(rows)} rows -> {args.out}")
    for r in rows[:3]:
        print("  ", r["messages"][0]["content"].replace("\n", " | "), "=>", r["messages"][1]["content"])


if __name__ == "__main__":
    main()
