#!/usr/bin/env python3
"""Does Inkling's 5 zero-token failures recover when given budget slack?

Runs each failing task at multipliers of its published budget with think=false
(the mode the battery uses), grades with the same graders, and writes
/tmp/inkling_budget_slack.json. Also re-runs the two mermaid tasks that pass,
as controls.
"""
import json
import sys
import time
import urllib.request

sys.path.insert(0, "/home/eaguiar2015/findtorontoevents_antigravity.ca/.bench_scratch")
import run_smart21 as r  # noqa: E402
import smart3 as s3       # noqa: E402

FAILS = ["longctx_sum", "mm_state_note", "py_csv_quotes", "py_expr_eval", "py_version_cmp"]
CONTROLS = ["py_flatten"]
MULTS = [4]
OUT = "/tmp/inkling_budget_slack.json"


def call(prompt, num_predict, num_ctx=32768):
    payload = {"model": "inkling-2-mini:latest",
               "messages": [{"role": "user", "content": prompt}],
               "stream": False, "think": False, "keep_alive": "30m",
               "options": {"num_ctx": num_ctx, "num_predict": num_predict,
                           "temperature": 0}}
    t0 = time.time()
    req = urllib.request.Request("http://127.0.0.1:11435/api/chat",
                                 data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    d = json.loads(urllib.request.urlopen(req, timeout=1800).read())
    msg = d.get("message") or {}
    return {"content": msg.get("content") or "",
            "thinking_len": len(msg.get("thinking") or ""),
            "done_reason": d.get("done_reason"),
            "eval_count": d.get("eval_count"),
            "wall_s": round(time.time() - t0, 1)}


def main():
    tasks = r.all_tasks()
    rows = []
    for tid in FAILS + CONTROLS:
        spec = tasks[tid]
        for m in MULTS:
            budget = spec["max_tokens"] * m
            try:
                res = call(spec["prompt"], budget)
                ok, why = s3.GRADERS[spec["kind"]](res["content"], spec)
            except Exception as exc:  # noqa: BLE001
                res = {"content": "", "done_reason": None, "eval_count": None,
                       "thinking_len": 0, "wall_s": None}
                ok, why = False, f"api_error: {type(exc).__name__}: {exc}"[:160]
            row = {"task": tid, "mult": m, "budget": budget, "passed": ok, "reason": why,
                   "done_reason": res["done_reason"], "eval_tokens": res["eval_count"],
                   "content_len": len(res["content"]), "wall_s": res["wall_s"],
                   "answer_head": res["content"][:180].replace("\n", " | ")}
            print(json.dumps(row)[:400], flush=True)
            rows.append(row)
            json.dump(rows, open(OUT, "w"), indent=1)
    print(f"\nwrote {OUT}", flush=True)


if __name__ == "__main__":
    main()
