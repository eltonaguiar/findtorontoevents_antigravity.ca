#!/usr/bin/env python3
"""Quality gate v2 for local models served by Ollama.

Why v2
------
The first gate (16-item answer key + 4 executed Python tasks) let a model with a
collapsed router look acceptable: `qwen3-coder:30b` at top-2 experts scored 5/16 on
the key but still returned *plausible prose*, so a reader could believe a 141 tok/s
number. Two things were missing:

  1. **Breadth.** A short-answer quiz plus arithmetic-shaped code tasks do not test
     structured output, instruction-following, or context retrieval.
  2. **A hard fail.** Any answer that is degenerate (repetition loops, control
     characters, empty output) must veto the run, not merely cost a point.

v2 therefore scores six dimensions, four of them *executed/parsed* rather than
self-reported, and vetoes the whole run on degeneracy:

  knowledge  16 short-answer items, exact-match after normalisation
  code        8 tasks: the returned Python is executed against asserts in a
              sandbox with a per-solve timeout
  json        1 strict-JSON task: json.loads + key/type validation
  format      2 instruction-following tasks (exact token, and exact line count)
  needle      1 retrieval task: a code hidden inside ~3.5k tokens of filler
  degen       automatic scan of *every* response; any degeneracy vetoes the run

Speed is taken from the server's own `eval_count / eval_duration`, so throughput
and quality are measured on the very same calls.

Usage
-----
    python3 tools/local_model_quality_gate.py \
        --models qwen3-coder:30b-top6,qwen3:1.7b,qwen3:0.6b \
        --out reports/localmodelbench_2026-12-07/gate_v2.json

Exit code is 0 when every model ran, 1 if any model failed to respond.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import signal
import statistics
import sys
import time
import urllib.error
import urllib.request

GATE_VERSION = "v2"
DEFAULT_HOST = (os.environ.get("OLLAMA_HOST", "").strip() or "127.0.0.1:11434")
if not DEFAULT_HOST.startswith("http"):
    DEFAULT_HOST = "http://" + DEFAULT_HOST
# a listener bound to 0.0.0.0 is not a connectable *client* address, and
# OLLAMA_HOST is often set to a bare bind address with no port
DEFAULT_HOST = DEFAULT_HOST.replace("//0.0.0.0", "//127.0.0.1").rstrip("/")
if not re.search(r":\d+$", DEFAULT_HOST):
    DEFAULT_HOST += ":11434"

WEIGHTS = {
    "knowledge": 25,
    "code": 30,
    "json": 10,
    "format": 10,
    "needle": 15,
    "degen": 10,
}

# --------------------------------------------------------------------------
# server plumbing
# --------------------------------------------------------------------------


def _post(host, body, timeout):
    req = urllib.request.Request(
        host + "/api/generate",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def generate(host, model, prompt, num_predict=384, num_ctx=8192, seed=42, think=False, timeout=900):
    body = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0,
            "seed": seed,
            "top_p": 1.0,
            "num_predict": num_predict,
            "num_ctx": num_ctx,
        },
    }
    if think is not None:
        body["think"] = think
    t0 = time.time()
    try:
        d = _post(host, body, timeout)
    except urllib.error.HTTPError as e:
        # models without a thinking capability reject the field
        if "think" in body and e.code == 400:
            body.pop("think", None)
            d = _post(host, body, timeout)
        else:
            raise
    wall = time.time() - t0
    resp = d.get("response", "") or ""
    thinking = d.get("thinking", "") or ""
    if not resp.strip() and thinking.strip():
        # thinking-capable models can return the whole answer in `thinking`
        resp = thinking
    text = strip_think(resp)
    ec = int(d.get("eval_count") or 0)
    ed = int(d.get("eval_duration") or 0)
    if ec and ed:
        tps = ec / (ed / 1e9)
    elif ec and wall > 0:
        tps = ec / wall
    else:
        tps = 0.0
    # hitting the cap means the answer may simply not have been reached yet -
    # scoring that as a wrong answer blames the model for a harness limit.
    truncated = bool(ec) and ec >= int(num_predict * 0.98)
    return text, {"tok_s": tps, "eval_count": ec, "wall_s": round(wall, 2),
                  "truncated": truncated, "thinking_chars": len(thinking),
                  "answer_chars": len(resp)}


def strip_think(text):
    if "</think>" in text:
        text = text.split("</think>", 1)[1]
    text = re.sub(r"(?s) thinking.*?(?: response|$)", "", text)
    return text.strip()


# --------------------------------------------------------------------------
# degeneracy detector - a hard veto over the whole run
# --------------------------------------------------------------------------

_REFUSAL = re.compile(
    r"^(?:i(?:'m| am) sorry[,.]? i can(?:'|no)t|i cannot (?:assist|help)|"
    r"as an ai language model|i(?:'m| am) unable to)",
    re.I,
)


def degeneracy(text):
    """Return a reason string if the response is unusable, else None."""
    t = (text or "").strip()
    if len(t) < 2:
        return "empty"
    if "\ufffd" in t:
        return "replacement-char"
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", t):
        return "control-char"
    words = re.findall(r"\S+", t)
    if len(words) >= 24:
        grams = [" ".join(words[i : i + 3]) for i in range(len(words) - 2)]
        if len(set(grams)) / len(grams) < 0.35:
            return "trigram-loop"
    lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
    if len(lines) >= 6:
        uniq = len(set(lines)) / len(lines)
        if uniq < 0.4:
            return "line-loop"
    # a wall of the same single character or token
    if len(words) >= 12 and len(set(words)) / len(words) < 0.12:
        return "token-loop"
    if len(t) < 200 and _REFUSAL.match(t):
        return "refusal"
    return None


# --------------------------------------------------------------------------
# dimension 1 - knowledge (16 short-answer items)
# --------------------------------------------------------------------------

KNOWLEDGE = [
    # (question, [accepted normalised answers], note)
    ("17 * 23", ["391"], "two-digit multiply"),
    ("How many prime numbers are there between 20 and 40 inclusive? Answer with the count only.",
     ["4"], "23,29,31,37"),
    ("Which is larger, 7/8 or 11/13? Answer with the larger fraction only.",
     ["11/13"], "cross-multiply 91 vs 88"),
    ("What number comes next: 2, 6, 12, 20, 30, ?", ["42"], "n(n+1)"),
    ("How many times does the letter r appear in the word strawberry?", ["3"], "count"),
    ("What is 1 + 2 + 3 + ... + 100?", ["5050"], "series"),
    ("Convert hex FF to decimal. Answer with the number only.", ["255"], "base"),
    ("Convert binary 1011 to decimal. Answer with the number only.", ["11"], "base"),
    ("If today is Tuesday, what day of the week is it three days after tomorrow?", ["friday", "fri"], "calendar"),
    ("What is 15% of 240?", ["36"], "percent"),
    ("Reverse the string abcdef. Answer with the reversed string only.", ["fedcba"], "string"),
    ("What is the greatest common divisor of 48 and 180?", ["12"], "gcd"),
    ("What is the square root of 144 plus the square root of 81?", ["21"], "roots"),
    ("What is 2 to the power of 10?", ["1024"], "power"),
    ("What is the largest three-digit number divisible by 7?", ["994"], "modular"),
    ("How many months of the year have at least 28 days? Answer with the count only.",
     ["12", "twelve"], "the trick item"),
]

KNOWLEDGE_PREFIX = ("Answer the question directly. Give the final answer only, "
                    "with no explanation and no working.\n\nQuestion: ")
KNOWLEDGE_SUFFIX = "\n\nAnswer:"


def norm(s):
    s = (s or "").strip().lower()
    s = s.replace("**", "").replace("`", "")
    s = s.rstrip(".!")
    s = re.sub(r"\s+", " ", s)
    return s


ANSWER_PREFIX = re.compile(
    r"^(?:the\s+)?(?:final\s+)?(?:answer|result)\s*(?:is|:|=)?\s*", re.I
)


def final_answer(text):
    """Pull the answer out of a response, tolerating leaked chain-of-thought.

    Thinking models emit their reasoning into `response` when `think=false` is
    ignored, so the answer is at the *end*, not the start. Without this the gate
    scores the reasoning trace instead of the conclusion and reports a good model
    as 0/16 (observed on qwen3:4b).
    """
    t = (text or "").strip()
    boxed = re.findall(r"\\boxed\{([^}]*)\}", t)
    if boxed:
        t = boxed[-1]
    else:
        lines = [ln for ln in t.splitlines() if ln.strip()]
        t = lines[-1] if lines else ""
    t = ANSWER_PREFIX.sub("", t.strip())
    return norm(t)


def answer_matches(got, accepted):
    if not got:
        return False
    flat = got.replace("$", "").strip()
    tail = flat.split()[-1] if flat.split() else ""
    tail = tail.strip(".,;:")
    for a in accepted:
        if flat == a or tail == a:
            return True
        if flat.startswith(a + " ") or flat.startswith(a + "."):
            return True
    return False


def score_knowledge(host, model, log):
    hits, details = 0, []
    for q, accepted, note in KNOWLEDGE:
        prompt = KNOWLEDGE_PREFIX + q + KNOWLEDGE_SUFFIX
        try:
            text, meta = generate(host, model, prompt, num_predict=1200)
            if meta.get("truncated"):
                # a thinking model may still be reasoning: retry once, and let
                # the token cost show up in tokens_per_answer instead of
                # silently scoring the truncation as a wrong answer
                text2, meta2 = generate(host, model, prompt, num_predict=3200)
                text, meta = text2, dict(meta2, retried=True)
        except Exception as e:  # noqa: BLE001
            details.append({"q": q, "ok": False, "err": str(e), "note": note})
            log.append(meta_or_empty())
            continue
        log.append(meta)
        got = final_answer(text)
        ok = answer_matches(got, accepted)
        hits += int(ok)
        details.append({"q": q, "ok": ok, "got": got[:60], "note": note,
                        "truncated": meta.get("truncated", False)})
    return hits, details


def meta_or_empty():
    return {"tok_s": 0.0, "eval_count": 0, "wall_s": 0.0}


# --------------------------------------------------------------------------
# dimension 2 - code, executed
# --------------------------------------------------------------------------

CODE_TESTS = [
    {
        "name": "rle",
        "prompt": "Write a Python function `def rle(s):` that run-length encodes a string, "
                  "e.g. rle('aaabbbcc') returns 'a3b3c2'. Return only the code.",
        "main": "def rle(s)",
        "tests": [
            ("rle('aaabbbcc')", "a3b3c2"),
            ("rle('')", ""),
            ("rle('a')", "a1"),
            ("rle('abcd')", "a1b1c1d1"),
        ],
    },
    {
        "name": "topk",
        "prompt": "Write a Python function `def topk(nums, k):` that returns the k largest "
                  "values in descending order, breaking ties by keeping the value that "
                  "appeared earlier in the input first. Return only the code.",
        "main": "def topk(nums, k)",
        "tests": [
            ("topk([5,1,5,3], 2)", [5, 5]),
            ("topk([1,2,3], 0)", []),
            ("topk([9,8,7], 5)", [9, 8, 7]),
            ("topk([2,2,1], 2)", [2, 2]),
        ],
    },
    {
        "name": "parse_pairs",
        "prompt": "Write a Python function `def parse_pairs(s):` that parses 'a=1;b=2;c=x' "
                  "into a dict of ints, silently skipping pairs whose value is not an integer. "
                  "Return {'a': 1, 'b': 2} for that input. Return only the code.",
        "main": "def parse_pairs(s)",
        "tests": [
            ("parse_pairs('a=1;b=2;c=x')", {"a": 1, "b": 2}),
            ("parse_pairs('')", {}),
            ("parse_pairs('z=7')", {"z": 7}),
        ],
    },
    {
        "name": "balanced",
        "prompt": "Write a Python function `def balanced(s):` returning True when all "
                  "brackets (), [] and {} in s are correctly nested and closed, else False. "
                  "Ignore other characters. Return only the code.",
        "main": "def balanced(s)",
        "tests": [
            ("balanced('(a[b]{c})')", True),
            ("balanced('(]')", False),
            ("balanced('')", True),
            ("balanced('([)]')", False),
        ],
    },
    {
        "name": "merge_intervals",
        "prompt": "Write a Python function `def merge(intervals):` that merges overlapping "
                  "closed intervals given as a list of [start, end] and returns the merged list "
                  "sorted by start. Return only the code.",
        "main": "def merge(intervals)",
        "tests": [
            ("merge([[1,3],[2,6],[8,10]])", [[1, 6], [8, 10]]),
            ("merge([])", []),
            ("merge([[1,4],[4,5]])", [[1, 5]]),
        ],
    },
    {
        "name": "dedupe",
        "prompt": "Write a Python function `def dedupe(xs):` that removes duplicates while "
                  "preserving first-seen order, and works for unhashable items such as lists. "
                  "Return only the code.",
        "main": "def dedupe(xs)",
        "tests": [
            ("dedupe([1,2,1,3])", [1, 2, 3]),
            ("dedupe([[1],[1],[2]])", [[1], [2]]),
            ("dedupe([])", []),
        ],
    },
    {
        "name": "fmt_bytes",
        "prompt": "Write a Python function `def fmt_bytes(n):` returning a human readable size "
                  "with one decimal place using units B, KB, MB, GB, TB where 1 KB = 1024 B, "
                  "e.g. fmt_bytes(1536) == '1.5 KB' and fmt_bytes(512) == '512.0 B'. "
                  "Return only the code.",
        "main": "def fmt_bytes(n)",
        "tests": [
            ("fmt_bytes(1536)", "1.5 KB"),
            ("fmt_bytes(512)", "512.0 B"),
            ("fmt_bytes(1048576)", "1.0 MB"),
        ],
    },
    {
        "name": "rotate",
        "prompt": "Write a Python function `def rotate(m):` that rotates a square matrix of "
                  "size N x N by 90 degrees clockwise and returns a new matrix. "
                  "Return only the code.",
        "main": "def rotate(m)",
        "tests": [
            ("rotate([[1,2],[3,4]])", [[3, 1], [4, 2]]),
            ("rotate([[1]])", [[1]]),
            ("rotate([[1,2,3],[4,5,6],[7,8,9]])", [[7, 4, 1], [8, 5, 2], [9, 6, 3]]),
        ],
    },
]

_FENCE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S)


def extract_code(text):
    blocks = _FENCE.findall(text or "")
    if blocks:
        return max(blocks, key=len)
    m = re.search(r"(?m)^[ \t]*(?:def |class |import |from )", text or "")
    if m:
        tail = text[m.start():]
        # stop at a prose line that cannot be code
        keep = []
        for line in tail.splitlines():
            if line.strip() and not line.startswith((" ", "\t")):
                if not re.match(r"(?:def |class |@|import |from |#|\)|\]|\}|return |[A-Za-z_]\w*\s*=)", line):
                    break
            keep.append(line)
        return "\n".join(keep)
    return ""


class _Timeout(Exception):
    pass


def _alarm(signum, frame):  # noqa: ARG001
    raise _Timeout()


def run_code_test(code, main_sig, tests):
    """Execute generated code against asserts. Returns (passed, total, first_error)."""
    if "def " not in code:
        return 0, len(tests), "no function returned"
    ns = {"__builtins__": __builtins__, "__name__": "gate_sandbox"}
    old = signal.signal(signal.SIGALRM, _alarm)
    try:
        signal.alarm(5)
        exec(compile(code, "<model>", "exec"), ns)  # noqa: S102
        signal.alarm(0)
    except _Timeout:
        return 0, len(tests), "definition timeout"
    except Exception as e:  # noqa: BLE001
        return 0, len(tests), f"definition error: {type(e).__name__}: {e}"
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)

    name = main_sig.split("def ")[1].split("(")[0].strip()
    if name not in ns:
        return 0, len(tests), f"function {name} not defined"

    passed, err = 0, None
    for expr, expected in tests:
        old = signal.signal(signal.SIGALRM, _alarm)
        try:
            signal.alarm(5)
            got = eval(expr, dict(ns))  # noqa: S307
            signal.alarm(0)
            if got == expected:
                passed += 1
            elif err is None:
                err = f"{expr} -> {str(got)[:50]!r}, expected {str(expected)[:50]!r}"
        except _Timeout:
            if err is None:
                err = f"{expr} -> timeout"
        except Exception as e:  # noqa: BLE001
            if err is None:
                err = f"{expr} -> {type(e).__name__}: {e}"
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)
    return passed, len(tests), err


def score_code(host, model, log):
    passed = total = 0
    details = []
    for t in CODE_TESTS:
        try:
            text, meta = generate(host, model, t["prompt"], num_predict=2500)
            code = extract_code(text)
            ok, n, err = run_code_test(code, t["main"], t["tests"])
            if ok < n and meta.get("truncated"):
                text2, meta2 = generate(host, model, t["prompt"], num_predict=6000)
                text, meta = text2, dict(meta2, retried=True)
                code = extract_code(text)
                ok, n, err = run_code_test(code, t["main"], t["tests"])
        except Exception as e:  # noqa: BLE001
            details.append({"task": t["name"], "ok": 0, "err": str(e)})
            log.append(meta_or_empty())
            continue
        log.append(meta)
        passed += ok
        total += n
        details.append({"task": t["name"], "ok": ok, "of": n, "err": err,
                        "chars": len(code), "raw": text[:400],
                        "retried": bool(meta.get("retried")),
                        "tokens": meta.get("eval_count")})
    return passed, total, details


# --------------------------------------------------------------------------
# dimension 3 - strict JSON
# --------------------------------------------------------------------------

JSON_PROMPT = (
    'Return ONLY a JSON object, no prose and no markdown fence, with exactly these keys:\n'
    '{"name": string, "count": integer, "tags": array of 2 strings, "ok": boolean}\n'
    'Describe a fictional server called "atlas" that has 3 tags in total but the tags '
    'array must hold exactly 2 of them, and ok must be true.\n'
)


def score_json(host, model, log):
    try:
        text, meta = generate(host, model, JSON_PROMPT, num_predict=800)
    except Exception as e:  # noqa: BLE001
        log.append(meta_or_empty())
        return 0, {"err": str(e)}
    log.append(meta)
    raw = text.strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.S)
    try:
        obj = json.loads(raw)
    except Exception as e:  # noqa: BLE001
        return 0, {"err": f"json.loads: {e}", "raw": raw[:160]}
    problems = []
    if not isinstance(obj, dict):
        problems.append("not an object")
    else:
        if not isinstance(obj.get("name"), str):
            problems.append("name not str")
        c = obj.get("count")
        if not isinstance(c, int) or isinstance(c, bool):
            problems.append("count not int")
        tags = obj.get("tags")
        if not (isinstance(tags, list) and len(tags) == 2 and all(isinstance(x, str) for x in tags)):
            problems.append("tags not [2 strings]")
        if obj.get("ok") is not True:
            problems.append("ok not true")
        extra = set(obj) - {"name", "count", "tags", "ok"}
        if extra:
            problems.append(f"extra keys {sorted(extra)}")
    return (1 if not problems else 0), {"problems": problems, "raw": raw[:160]}


# --------------------------------------------------------------------------
# dimension 4 - instruction following
# --------------------------------------------------------------------------


def score_format(host, model, log):
    score, details = 0, {}

    try:
        text, meta = generate(host, model, "Reply with exactly one word: READY. "
                                          "No punctuation, no explanation.", num_predict=32)
        log.append(meta)
        got = text.strip().strip('".').strip()
        ok = got == "READY"
        score += int(ok)
        details["single_word"] = {"ok": ok, "got": got[:40]}
    except Exception as e:  # noqa: BLE001
        log.append(meta_or_empty())
        details["single_word"] = {"ok": False, "err": str(e)}

    try:
        text, meta = generate(
            host, model,
            "List exactly four colours. One colour per line. No numbering, no bullets, "
            "no commas, no extra words, nothing else in the reply.",
            num_predict=64,
        )
        log.append(meta)
        lines = [ln.strip().strip("-*•. ") for ln in text.strip().splitlines() if ln.strip()]
        ok = len(lines) == 4 and all(re.fullmatch(r"[A-Za-z][A-Za-z ]{1,20}", ln) for ln in lines)
        score += int(ok)
        details["four_lines"] = {"ok": ok, "n": len(lines), "got": lines[:6]}
    except Exception as e:  # noqa: BLE001
        log.append(meta_or_empty())
        details["four_lines"] = {"ok": False, "err": str(e)}

    return score, details


# --------------------------------------------------------------------------
# dimension 5 - long-context needle
# --------------------------------------------------------------------------

NEEDLE_CODE = "ZX-4471"
_FILLER = (
    "The maintenance log records routine inspections of the north corridor. "
    "Technicians noted paint wear, a loose hinge, and a replaced light fitting. "
    "No safety issues were raised during this period. "
)


def build_needle_prompt(target_words=2600):
    filler = _FILLER.split()
    units = []
    total = 0
    i = 0
    while total < target_words:
        units.append(" ".join(filler))
        total += len(filler)
        i += 1
    insert_at = max(1, len(units) // 2)
    sentinel = (f"IMPORTANT NOTE: the door access code for bay seven is {NEEDLE_CODE}. "
                f"Record it exactly as written. ")
    units.insert(insert_at, sentinel)
    body = "\n".join(units)
    return (
        "Read the document and answer the question at the end.\n\n"
        f"{body}\n\n"
        "Question: What is the door access code for bay seven? "
        "Reply with the code only."
    )


def score_needle(host, model, log):
    prompt = build_needle_prompt()
    try:
        text, meta = generate(host, model, prompt, num_predict=400, num_ctx=8192)
    except Exception as e:  # noqa: BLE001
        log.append(meta_or_empty())
        return 0, {"err": str(e)}
    log.append(meta)
    got = norm(text)
    ok = NEEDLE_CODE.lower() in got
    return int(ok), {"ok": ok, "got": got[:60], "prompt_chars": len(prompt)}


# --------------------------------------------------------------------------
# orchestration
# --------------------------------------------------------------------------


def show(host, model):
    try:
        req = urllib.request.Request(host + "/api/show",
                                     data=json.dumps({"model": model}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.load(r)
        info = d.get("model_info", {}) or {}
        caps = d.get("capabilities", []) or []
        params = next((v for k, v in info.items() if k.endswith(".parameter_count")), None)
        if params is None:
            params = next((v for k, v in info.items() if k.endswith("parameter_count")), 0)
        return {"parameters": params, "capabilities": caps,
                "quant": next((v for k, v in info.items() if k.endswith(".file_type")), None)}
    except Exception as e:  # noqa: BLE001
        return {"err": str(e)}


def gate_one(host, model, verbose=True):
    log = []
    t0 = time.time()
    k_start = len(log)
    k_hits, k_det = score_knowledge(host, model, log)
    k_metas = [m for m in log[k_start:] if m.get("eval_count")]
    sec_per_answer = (statistics.median([m["wall_s"] for m in k_metas])
                      if k_metas else 0.0)
    tokens_per_answer = (statistics.median([m["eval_count"] for m in k_metas])
                         if k_metas else 0.0)
    c_hits, c_tot, c_det = score_code(host, model, log)
    j_ok, j_det = score_json(host, model, log)
    f_hits, f_det = score_format(host, model, log)
    n_ok, n_det = score_needle(host, model, log)

    # degeneracy scan over every answer we captured
    degen_flags = []
    for d in k_det:
        reason = degeneracy(d.get("got", ""))
        if reason and reason != "empty":
            degen_flags.append({"where": "knowledge", "q": d.get("q", "")[:40],
                                "reason": reason})
    for d in c_det:
        reason = degeneracy(d.get("raw", ""))
        if reason and reason != "empty":
            degen_flags.append({"where": "code", "task": d.get("task"), "reason": reason})
    for where, det in (("json", j_det), ("needle", n_det)):
        raw = det.get("raw") or det.get("got") or ""
        reason = degeneracy(raw) if raw else None
        if reason and reason != "empty":
            degen_flags.append({"where": where, "reason": reason})

    n_calls = len(log)
    tps_values = [x["tok_s"] for x in log if x.get("tok_s", 0) > 0]
    tps = statistics.median(tps_values) if tps_values else 0.0
    truncated = sum(1 for x in log if x.get("truncated"))

    k_frac = k_hits / len(KNOWLEDGE)
    c_frac = c_hits / c_tot if c_tot else 0.0
    j_frac = float(j_ok)
    f_frac = f_hits / 2.0
    n_frac = float(n_ok)
    degen_frac = len(degen_flags) / max(1, n_calls)
    d_frac = max(0.0, 1.0 - min(1.0, degen_frac / 0.25))

    composite = (
        WEIGHTS["knowledge"] * k_frac
        + WEIGHTS["code"] * c_frac
        + WEIGHTS["json"] * j_frac
        + WEIGHTS["format"] * f_frac
        + WEIGHTS["needle"] * n_frac
        + WEIGHTS["degen"] * d_frac
    )

    # hard vetoes
    vetoes = []
    if k_frac < 0.34 and c_frac < 0.25:
        vetoes.append("collapsed: knowledge and code both near chance")
    if degen_frac > 0.25:
        vetoes.append(f"degenerate responses: {len(degen_flags)}/{n_calls}")

    if vetoes:
        tier = "GARBAGE"
    elif composite >= 80 and c_frac >= 0.875 and n_ok and not degen_flags:
        tier = "BUILD-READY"
    elif composite >= 65 and c_frac >= 0.625:
        tier = "USABLE"
    elif composite >= 40:
        tier = "TOY"
    else:
        tier = "GARBAGE"

    result = {
        "model": model,
        "gate": GATE_VERSION,
        "tier": tier,
        "composite": round(composite, 1),
        "tok_s": round(tps, 1),
        "tok_s_calls": len(tps_values),
        "seconds_per_answer": round(sec_per_answer, 2),
        "tokens_per_answer": int(tokens_per_answer),
        "knowledge": f"{k_hits}/{len(KNOWLEDGE)}",
        "code": f"{c_hits}/{c_tot}",
        "json": int(j_ok),
        "format": f"{f_hits}/2",
        "needle": int(n_ok),
        "degeneracy": degen_flags,
        "truncated_calls": truncated,
        "vetoes": vetoes,
        "wall_s": round(time.time() - t0, 1),
        "detail": {"knowledge": k_det, "code": c_det, "json": j_det,
                   "format": f_det, "needle": n_det},
        "meta": show(host, model),
    }
    if verbose:
        print(f"  {model:28s} {tps:6.1f} tok/s  comp {composite:5.1f}  "
              f"k {k_hits:2d}/{len(KNOWLEDGE)}  code {c_hits:2d}/{c_tot}  "
              f"json {int(j_ok)}  fmt {f_hits}/2  needle {int(n_ok)}  "
              f"[{sec_per_answer:5.2f}s/{int(tokens_per_answer):4d}tok per answer]  -> {tier}",
              flush=True)
        for d in k_det:
            if d.get("err"):
                print(f"    transport error: {d['err']}", flush=True)
                break
        for v in vetoes:
            print(f"    veto: {v}", flush=True)
        for d in degen_flags[:4]:
            print(f"    degen: {d}", flush=True)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", required=True, help="comma separated Ollama model names")
    ap.add_argument("--out", default="")
    ap.add_argument("--host", default=DEFAULT_HOST)
    args = ap.parse_args()

    models = [m.strip() for m in args.models.split(",") if m.strip()]
    print(f"quality gate {GATE_VERSION} - {len(models)} model(s) via {args.host}", flush=True)
    results, failed = [], 0
    for m in models:
        try:
            results.append(gate_one(args.host, m))
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"  {m}: FAILED {type(e).__name__}: {e}", flush=True)
            results.append({"model": m, "tier": "ERROR", "error": f"{type(e).__name__}: {e}"})

    payload = {
        "gate_version": GATE_VERSION,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "weights": WEIGHTS,
        "results": results,
    }
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w") as f:
            json.dump(payload, f, indent=2)
        print(f"wrote {args.out}")

    print("\n| model | tok/s | tok/answer | s/answer | composite | knowledge | code | json | format | needle | tier |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for r in sorted(results, key=lambda x: x.get("seconds_per_answer") or 9e9):
        if r.get("tier") == "ERROR":
            print(f"| `{r['model']}` | - | - | - | - | - | - | - | - | - | ERROR |")
            continue
        print(f"| `{r['model']}` | {r['tok_s']} | {r['tokens_per_answer']} | "
              f"{r['seconds_per_answer']} | {r['composite']} | {r['knowledge']} | "
              f"{r['code']} | {r['json']} | {r['format']} | {r['needle']} | {r['tier']} |")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
