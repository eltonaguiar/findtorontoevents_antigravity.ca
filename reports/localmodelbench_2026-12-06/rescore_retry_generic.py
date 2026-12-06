#!/usr/bin/env python3
"""Retry-normalised score for any model on the 21-task battery.

Retries only the tasks that failed *empty* (or with an API error) in the published run:
an empty attempt is an infrastructure/model-loop artefact, a wrong answer is a real fail.
Budget and temperature match the published battery.

Usage: python3 rescore_retry_generic.py <model-tag> <port> <task,task,...> [--slug name]
"""
import json
import sys
import time
import urllib.request

sys.path.insert(0, "/home/eaguiar2015/findtorontoevents_antigravity.ca/.bench_scratch")
import smart2 as s2      # noqa: E402
import smart3 as s3      # noqa: E402

ATTEMPTS = 3


def call(port, model, prompt, num_predict):
    payload = {"model": model, "messages": [{"role": "user", "content": prompt}],
               "stream": False, "think": False, "keep_alive": "20m",
               "options": {"num_ctx": 32768, "num_predict": num_predict, "temperature": 0}}
    t0 = time.time()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/chat",
                                data=json.dumps(payload).encode(),
                                headers={"Content-Type": "application/json"})
    d = json.loads(urllib.request.urlopen(req, timeout=2400).read())
    msg = d.get("message") or {}
    return ({"message": {"content": msg.get("content") or ""},
             "timings": {"predicted_n": d.get("eval_count")},
             "done_reason": d.get("done_reason")}, round(time.time() - t0, 1))


def main():
    model, port, tasks_arg = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    slug = model.replace(":", "_").replace("/", "_")
    tasks = {k: v for k, v in s3.make_tasks().items() if k in tasks_arg.split(",")}
    rows = []
    for tid, spec in tasks.items():
        attempts = []
        for i in range(ATTEMPTS):
            try:
                data, wall = call(port, model, spec["prompt"], spec["max_tokens"])
                content = (data["message"]["content"] or "")
                ok, why = s3.GRADERS[spec["kind"]](content, spec)
                attempts.append({"attempt": i + 1, "content_len": len(content),
                                 "eval_count": data["timings"]["predicted_n"],
                                 "done_reason": data.get("done_reason"),
                                 "wall_s": wall, "passed": ok, "reason": why,
                                 "head": content[:100].replace("\n", " | ")})
            except Exception as exc:  # noqa: BLE001
                attempts.append({"attempt": i + 1, "content_len": 0,
                                 "error": f"{type(exc).__name__}: {exc}"[:150]})
                continue
            if content:
                break
        row = {"task": tid, "attempts": attempts,
               "passed_any": any(a.get("passed") for a in attempts),
               "empty_attempts": sum(1 for a in attempts if a.get("content_len") == 0)}
        rows.append(row)
        print(json.dumps({"task": tid, "passed_any": row["passed_any"],
                          "empty": row["empty_attempts"],
                          "lens": [a.get("content_len") for a in attempts]}), flush=True)
    out = {"model": model, "port": port, "tasks": rows,
           "recovered": [r["task"] for r in rows if r["passed_any"]],
           "recovered_count": sum(1 for r in rows if r["passed_any"]),
           "empty_attempts": sum(r["empty_attempts"] for r in rows),
           "total_attempts": sum(len(r["attempts"]) for r in rows)}
    with open(f"/tmp/retry_{slug}.json", "w") as fh:
        json.dump(out, fh, indent=1)
    print("SUMMARY " + json.dumps({k: v for k, v in out.items() if k != "tasks"}), flush=True)


if __name__ == "__main__":
    main()
