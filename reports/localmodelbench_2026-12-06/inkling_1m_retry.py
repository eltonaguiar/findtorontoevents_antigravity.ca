#!/usr/bin/env python3
"""Re-ask the 1M needle with a 2048-token budget.

The 12:26 UTC run prefilled 1,036,885 tokens in 8346 s (124 tok/s) and then emitted
64 tokens of empty content, which is the known intermittent zero-output loop of this
model - it usually needs 1000-2800 invisible tokens before visible text. The prompt is
built byte-identically here so Ollama's prefix cache can be reused if the 1M-context
runner is still resident.
"""
import json
import time
import urllib.request

BASE = "http://127.0.0.1:11435"
OUT = "/tmp/inkling_1m_retry.json"
FILLER = ("The archive holds routine maintenance notes for the northern depot, "
          "including inventory counts, shift rosters and delivery schedules. ")
NEEDLE = " IMPORTANT: the vault passphrase is ZEPHYR-9142. "
TARGET = 1048576
BUDGET = 2048

n = int(TARGET * 5.3) // len(FILLER)
parts = [FILLER] * n
parts.insert(int(n * 0.5), NEEDLE)
prompt = ("You are reading a long technical document.\n\n" + "".join(parts) +
          "\n\nQuestion: what is the vault passphrase? "
          "Answer with only the passphrase.")

payload = {"model": "inkling-2-mini",
           "messages": [{"role": "user", "content": prompt}],
           "stream": False, "think": False, "keep_alive": "3h",
           "options": {"num_ctx": TARGET, "num_predict": BUDGET, "temperature": 0}}
t0 = time.time()
req = urllib.request.Request(BASE + "/api/chat", data=json.dumps(payload).encode(),
                             headers={"Content-Type": "application/json"})
try:
    d = json.loads(urllib.request.urlopen(req, timeout=12000).read())
    c = ((d.get("message") or {}).get("content") or "").strip()
    r = {"step": "needle_1048576_budget2048", "ok": True,
         "wall_s": round(time.time() - t0, 1),
         "prompt_tokens": d.get("prompt_eval_count"),
         "eval_tokens": d.get("eval_count"), "done_reason": d.get("done_reason"),
         "prompt_eval_s": round(d.get("prompt_eval_duration", 0) / 1e9, 1),
         "content": c[:200], "found": "ZEPHYR-9142" in c}
except Exception as exc:  # noqa: BLE001
    r = {"step": "needle_1048576_budget2048", "ok": False,
         "wall_s": round(time.time() - t0, 1), "error": f"{type(exc).__name__}: {exc}"[:300]}
print("RESULT " + json.dumps(r)[:900], flush=True)
json.dump({"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "runs": [r]},
          open(OUT, "w"), indent=1)
