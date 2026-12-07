#!/usr/bin/env python3
"""Build the v3 dataset: letter counting gets the mass, but the four classes the
earlier passes fixed (multiply, primes, fraction, sqrt-sum) stay heavily
represented so a third adapter does not trade them away again.

Gate questions are still excluded, so every score stays out-of-distribution.
"""
import json
import random

import make_dataset as m

WEIGHTS = {
    m.item_multiply: 16,
    m.item_primes: 16,
    m.item_fraction: 14,
    m.item_sqrt_sum: 14,
    m.item_letter_count: 36,   # the item both earlier passes broke
    m.item_hex: 4,
    m.item_bin: 4,
    m.item_series: 3,
    m.item_gcd: 3,
    m.item_percent: 3,
    m.item_reverse: 3,
    m.item_power: 2,
    m.item_weekday: 2,
    m.item_months: 2,
}

rng = random.Random(23)
gens, weights = list(WEIGHTS), list(WEIGHTS.values())
seen, rows = set(), []
while len(rows) < 3000:
    q, a = rng.choices(gens, weights=weights, k=1)[0](rng)
    if q in m.GATE_QUESTIONS or (q, a) in seen:
        continue
    seen.add((q, a))
    rows.append({"messages": [
        {"role": "user", "content": m.PREFIX + q + m.SUFFIX},
        {"role": "assistant", "content": a},
    ]})
rng.shuffle(rows)
with open("train_letters.jsonl", "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
counts = {}
for r in rows:
    q = r["messages"][0]["content"]
    key = "letters" if "appear in the word" in q else "other"
    counts[key] = counts.get(key, 0) + 1
print(f"wrote {len(rows)} rows -> train_letters.jsonl  {counts}")
