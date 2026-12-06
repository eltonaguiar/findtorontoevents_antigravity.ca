#!/usr/bin/env python3
"""Probe the zero-content replies from inkling-2-mini on :11435.

Baseline (published) config: think=false, num_ctx=32768, num_predict=task budget,
temperature=0 -> message.content length 0, eval_count == budget, done_reason=length.

Variants test whether that is (a) a think-mode/chat-template artefact, (b) a budget
artefact, or (c) genuine degeneration independent of options.
"""
import json
import sys
import time
import urllib.request

sys.path.insert(0, "/home/eaguiar2015/findtorontoevents_antigravity.ca/.bench_scratch")
import run_smart21 as r  # noqa: E402

BASE = "http://127.0.0.1:11435/api/chat"
MODEL = "inkling-2-mini:latest"
OUT = "/tmp/inkling_empty_probe_v2.json"


def call(prompt, *, think="false", num_predict=1536, num_ctx=32768, system=None,
         suffix="", timeout=1200):
    msgs = []
    if system:
        msgs.append({"role": "system", "content": system})
    msgs.append({"role": "user", "content": prompt + suffix})
    opts = {"num_ctx": num_ctx, "num_predict": num_predict, "temperature": 0}
    payload = {"model": MODEL, "messages": msgs, "stream": False,
               "keep_alive": "20m", "options": opts}
    if think is not None:
        payload["think"] = think
    t0 = time.time()
    try:
        req = urllib.request.Request(BASE, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        d = json.loads(urllib.request.urlopen(req, timeout=timeout).read())
        msg = d.get("message") or {}
        content = msg.get("content") or ""
        thinking = msg.get("thinking") or ""
        return {"ok": True, "wall_s": round(time.time() - t0, 1),
                "done_reason": d.get("done_reason"), "eval_count": d.get("eval_count"),
                "prompt_tokens": d.get("prompt_eval_count"),
                "content_len": len(content), "content_stripped": len(content.strip()),
                "thinking_len": len(thinking), "content_head": content[:160],
                "keys": sorted(msg.keys())}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "wall_s": round(time.time() - t0, 1),
                "error": f"{type(exc).__name__}: {exc}"[:200]}


def main():
    tasks = r.all_tasks()
    results = []

    def run(label, tid, **kw):
        spec = tasks[tid]
        kw.setdefault("num_predict", spec["max_tokens"])
        res = call(spec["prompt"], **kw)
        res.update({"label": label, "task": tid,
                    "num_predict": kw.get("num_predict"),
                    "think": kw.get("think", "<omitted>"),
                    "system": bool(kw.get("system")), "suffix": kw.get("suffix", "")})
        print(json.dumps({k: res.get(k) for k in
                          ("label", "task", "num_predict", "think", "done_reason",
                           "eval_count", "content_len", "thinking_len", "wall_s",
                           "content_head", "error")}), flush=True)
        results.append(res)

    # 1. reproduce the published failure
    run("A_baseline_think_false", "mm_state_note", think=False)

    # 2. is it think-mode? (thinking is then stripped from content by the template)
    run("B_think_true", "mm_state_note", think=True)
    run("C_think_omitted", "mm_state_note", think=None)

    # 3. budget
    run("D_budget_6144", "mm_state_note", think=False, num_predict=6144)
    run("D2_budget_16384", "mm_state_note", think=True, num_predict=16384)

    # 4. prompt-shape nudges
    run("E_brevity_nudge", "mm_state_note", think=False,
        suffix="\n\nKeep the answer under 200 output tokens. Do not write any explanation.")
    run("F_system_format", "mm_state_note", think=False,
        system="You are a precise Mermaid formatter. Answer immediately and concisely.")

    # 5. other failing tasks, same budget/think ladder
    for tid in ("py_expr_eval", "py_version_cmp"):
        run(f"G_{tid}_budget_2x", tid, think=False,
            num_predict=tasks[tid]["max_tokens"] * 2)
        run(f"H_{tid}_think_true", tid, think=True)

    # 6. control: a task this model passes, under the same baseline options
    run("I_control_pass_py_flatten", "py_flatten", think=False)

    json.dump(results, open(OUT, "w"), indent=1)
    print(f"\nwrote {OUT}: {len(results)} runs", flush=True)


if __name__ == "__main__":
    main()
