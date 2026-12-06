#!/usr/bin/env python3
"""Settle the 1048576-token retrieval question for inkling-2-mini on :11435.

The 2026-12-06 06:33 UTC attempt died client-side at 5400 s after prefilling
829,952/1,048,576 tokens (80 %). At the measured ~156 tok/s that depth needs
~110 min, so this run uses a 9600 s timeout and nothing else on the GPU.

num_predict is 64 (not 512): the answer is a 10-char passphrase, and the same
model's zero-content degeneration only appears on long budgets.
"""
import json
import time
import urllib.request

BASE = "http://127.0.0.1:11435"
OUT = "/tmp/inkling_1m_settle.json"
FILLER = ("The archive holds routine maintenance notes for the northern depot, "
          "including inventory counts, shift rosters and delivery schedules. ")
NEEDLE = " IMPORTANT: the vault passphrase is ZEPHYR-9142. "
TARGET = 1048576


def post(path, payload, timeout):
    req = urllib.request.Request(BASE + path, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as f:
        return json.loads(f.read())


def get(path, timeout=20):
    """/api/ps is GET-only; POSTing it returns HTTP 405 (the 09:46 UTC failure)."""
    with urllib.request.urlopen(BASE + path, timeout=timeout) as f:
        return json.loads(f.read())


def main():
    out = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "runs": []}

    def log(*a):
        print(*a, flush=True)

    # 1. allocate the full window so a later prefill is not fighting a reload
    t0 = time.time()
    try:
        d = post("/api/chat", {"model": "inkling-2-mini",
                               "messages": [{"role": "user", "content": "Reply OK"}],
                               "stream": False, "think": False, "keep_alive": "3h",
                               "options": {"num_ctx": TARGET, "num_predict": 8,
                                           "temperature": 0}}, timeout=2400)
        r = {"step": "alloc_1m", "ok": True, "wall_s": round(time.time() - t0, 1),
             "ps": get("/api/ps")}
    except Exception as exc:  # noqa: BLE001
        r = {"step": "alloc_1m", "ok": False, "wall_s": round(time.time() - t0, 1),
             "error": f"{type(exc).__name__}: {exc}"[:300]}
    log(json.dumps(r)[:600])
    out["runs"].append(r)
    json.dump(out, open(OUT, "w"), indent=1)
    if not r["ok"]:
        return

    # 2. the needle at the full 1M depth
    n = int(TARGET * 5.3) // len(FILLER)
    parts = [FILLER] * n
    parts.insert(int(n * 0.5), NEEDLE)
    prompt = ("You are reading a long technical document.\n\n" + "".join(parts) +
              "\n\nQuestion: what is the vault passphrase? "
              "Answer with only the passphrase.")
    log(f"prompt chars={len(prompt)} filler_blocks={n}")
    t0 = time.time()
    try:
        d = post("/api/chat", {"model": "inkling-2-mini",
                               "messages": [{"role": "user", "content": prompt}],
                               "stream": False, "think": False, "keep_alive": "3h",
                               "options": {"num_ctx": TARGET, "num_predict": 64,
                                           "temperature": 0}}, timeout=9600)
        c = ((d.get("message") or {}).get("content") or "").strip()
        r = {"step": "needle_1048576", "ok": True, "wall_s": round(time.time() - t0, 1),
             "prompt_tokens": d.get("prompt_eval_count"),
             "eval_tokens": d.get("eval_count"), "done_reason": d.get("done_reason"),
             "content": c[:160], "found": "ZEPHYR-9142" in c,
             "prompt_eval_s": d.get("prompt_eval_duration", 0) / 1e9,
             "ps": get("/api/ps")}
        if r["prompt_tokens"]:
            r["prefill_tok_s"] = round(r["prompt_tokens"] / max(1e-9, r["prompt_eval_s"] or 1), 1)
    except Exception as exc:  # noqa: BLE001
        r = {"step": "needle_1048576", "ok": False, "wall_s": round(time.time() - t0, 1),
             "error": f"{type(exc).__name__}: {exc}"[:300]}
    log("RESULT " + json.dumps(r)[:800])
    out["runs"].append(r)
    out["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    json.dump(out, open(OUT, "w"), indent=1)


if __name__ == "__main__":
    main()
