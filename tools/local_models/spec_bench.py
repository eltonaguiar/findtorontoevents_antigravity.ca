#!/usr/bin/env python3
"""Measure llama-server decode throughput, with or without a draft model.

    python3 spec_bench.py --url http://127.0.0.1:8081 --label "target only"
    python3 spec_bench.py --url http://127.0.0.1:8081 --label "target+draft"

Reports median tok/s over three prompts and, when llama.cpp returns them, the
speculative counters (draft_n / draft_n_accepted) so the acceptance rate is
visible rather than inferred from the speedup.
"""
from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.request

PROMPTS = {
    "code": ("Write a Python function `def merge(intervals):` that merges overlapping "
             "closed intervals given as a list of [start, end] and returns the merged "
             "list sorted by start. Return only the code.\n```python\n", 320),
    "prose": ("Explain in about 150 words why a small draft model can speed up a large "
              "target model without changing its output distribution.\n\n", 320),
    "completion": ("import json\n\n\ndef load_config(path: str) -> dict:\n"
                   "    \"\"\"Read a JSON config file, returning an empty dict when the "
                   "file is missing.\"\"\"\n", 320),
}


def one(url, prompt, n_predict, seed=42):
    body = {"prompt": prompt, "n_predict": n_predict, "temperature": 0.0,
            "top_p": 1.0, "seed": seed, "cache_prompt": False, "stream": False}
    req = urllib.request.Request(url.rstrip("/") + "/completion",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=1200) as r:
        d = json.load(r)
    wall = time.time() - t0
    t = d.get("timings") or {}
    return {
        "wall_s": round(wall, 2),
        "tok_s": round(t.get("predicted_per_second") or (t.get("predicted_n", 0) / wall), 2),
        "predicted_n": t.get("predicted_n"),
        "prompt_n": t.get("prompt_n"),
        "draft_n": t.get("draft_n"),
        "draft_n_accepted": t.get("draft_n_accepted"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8081")
    ap.add_argument("--label", default="")
    ap.add_argument("--out")
    args = ap.parse_args()

    rows, tps = [], []
    for name, (prompt, n) in PROMPTS.items():
        r = one(args.url, prompt, n)
        r["prompt_name"] = name
        rows.append(r)
        tps.append(r["tok_s"])
        extra = ""
        if r.get("draft_n"):
            acc = (r["draft_n_accepted"] or 0) / r["draft_n"]
            extra = f"  draft {r['draft_n_accepted']}/{r['draft_n']} accepted ({acc:.1%})"
        print(f"  {name:11} {r['tok_s']:7.2f} tok/s  {r['predicted_n']} tok  "
              f"{r['wall_s']:5.1f}s{extra}", flush=True)

    med = statistics.median(tps)
    print(f"{args.label or args.url}: median {med:.2f} tok/s  ({', '.join(f'{x:.1f}' for x in tps)})")
    if args.out:
        with open(args.out, "w") as f:
            json.dump({"label": args.label, "median_tok_s": med, "runs": rows}, f, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
