#!/usr/bin/env python3
"""Measure how often Inkling's zero-token loop clears on retry.

Same config as the published battery (think=false, num_ctx=32768, task budget,
temperature 0). An attempt that returns 0 characters is retried, up to 3 total.
Writes /tmp/inkling_retry.json.
"""
import json
import sys
import time
import urllib.request

sys.path.insert(0, "/home/eaguiar2015/findtorontoevents_antigravity.ca/.bench_scratch")
import run_smart21 as r  # noqa: E402
import smart3 as s3       # noqa: E402

TASKS = ["mm_state_note", "py_csv_quotes", "py_expr_eval", "py_version_cmp",
         "py_flatten"]
ATTEMPTS = 3
OUT = "/tmp/inkling_retry.json"


def call(prompt, num_predict):
    payload = {"model": "inkling-2-mini:latest",
               "messages": [{"role": "user", "content": prompt}],
               "stream": False, "think": False, "keep_alive": "30m",
               "options": {"num_ctx": 32768, "num_predict": num_predict,
                           "temperature": 0}}
    t0 = time.time()
    req = urllib.request.Request("http://127.0.0.1:11435/api/chat",
                                 data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    d = json.loads(urllib.request.urlopen(req, timeout=1800).read())
    msg = d.get("message") or {}
    return {"content": msg.get("content") or "", "done_reason": d.get("done_reason"),
            "eval_count": d.get("eval_count"), "wall_s": round(time.time() - t0, 1)}


def main():
    tasks = r.all_tasks()
    rows = []
    for tid in TASKS:
        spec = tasks[tid]
        attempts = []
        for i in range(ATTEMPTS):
            try:
                res = call(spec["prompt"], spec["max_tokens"])
            except Exception as exc:  # noqa: BLE001
                attempts.append({"attempt": i + 1, "error": f"{type(exc).__name__}: {exc}"[:150],
                                 "content_len": 0})
                continue
            ok, why = s3.GRADERS[spec["kind"]](res["content"], spec)
            attempts.append({"attempt": i + 1, "content_len": len(res["content"]),
                             "done_reason": res["done_reason"],
                             "eval_count": res["eval_count"], "wall_s": res["wall_s"],
                             "passed": ok, "reason": why,
                             "head": res["content"][:100].replace("\n", " | ")})
            if len(res["content"]) > 0:   # a real answer ends the retry loop
                break
        row = {"task": tid, "attempts": attempts,
               "passed_any": any(a.get("passed") for a in attempts),
               "empty_attempts": sum(1 for a in attempts if a.get("content_len") == 0)}
        print(json.dumps(row)[:500], flush=True)
        rows.append(row)
        json.dump(rows, open(OUT, "w"), indent=1)
    print(f"\nwrote {OUT}", flush=True)


if __name__ == "__main__":
    main()
