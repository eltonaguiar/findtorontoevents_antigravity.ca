#!/usr/bin/env python3
"""SMART4 - the 6th battery: a correctness tie-break for the three 19/21 configs.

SMART3 + SMART3X left IQ3_S, Qwen4 and Gyro-S tied at 19/21 (90.5%), each with a
different failure signature. A tie is not a rank, and the two shared failure
families were each a single coarse task:

  * py_expr_eval  - one task, 16 asserts. A parser that never gets built and a
    parser with only `-2^2` wrong both score 0, so the item cannot separate
    "cannot do recursive descent" from "got unary-vs-power binding wrong".
  * longctx_sum   - one task mixing retrieval, instruction-following (ignore
    VOID) and 3-term addition. A wrong total cannot say which of the three broke.

SMART4 decomposes both families into three independent probes each, so a config
earns credit per sub-skill and the ranking is on correctness, not speed:

  expr_prec_basic     + - * / only: binding, left associativity, int/float shape
  expr_pow_assoc      ^ right-associative, unary minus looser than ^, 0 exponent
  expr_paren_space    spaces anywhere, unary chains, nested parens, negative exp
  longctx_needle      one unique cutover code at ~72% depth among rejected decoys
  longctx_count_void  exhaustive scan: count STATUS=VOID entries (5 of 23)
  longctx_supersede   retrieval + update: apply a far-away CORRECTION, drop VOID

Six closed-form tasks, no LLM judging. `selftest` proves each grader accepts a
correct answer and rejects the realistic near-miss in BAD.

    python3 smart4.py selftest
    python3 smart4.py list
    python3 smart4.py qwen4                 # already-loaded isolated :8082
    python3 smart4.py sweep                 # Gyro-S then IQ3_S 128k
    python3 smart4.py sweep --only expr_pow_assoc,longctx_needle
"""
import json
import pathlib
import random
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
RESULTS = HERE / "results"
RESULTS.mkdir(exist_ok=True)

import run_smart_bench as rsb  # noqa: E402
import smart2 as s2  # noqa: E402
import smart3 as s3  # noqa: E402

HAY = 30000
BATTERY = "SMART4"

# ------------------------------------------------------------------ haystacks

def _haystack(lines, seed, chars=HAY):
    """Lorem text with `lines` spread through it, so depth is controlled."""
    rnd = random.Random(seed)
    parts, size = [], 0
    while size < chars:
        w = rnd.choice(s3._lorem)
        parts.append(w)
        size += len(w) + 1
    for i, line in enumerate(lines):
        at = max(1, len(parts) * (i + 1) // (len(lines) + 1))
        parts[at:at] = line.split()
    return " ".join(parts)


# --- longctx_needle: one approved code, three rejected ones before it --------

NEEDLE = "CUTOVER-7F3Q"
DECOYS = ["CUTOVER-0A11", "CUTOVER-9Z88", "CUTOVER-2B44"]

_NEEDLE_LINES = [
    "Change log entry 1041: window CUTOVER-0A11 was REJECTED and never applied.",
    "Change log entry 1058: window CUTOVER-9Z88 was WITHDRAWN before review.",
    "Change log entry 1077: window CUTOVER-2B44 is PROPOSED only, not approved.",
    "Change log entry 1090: unrelated maintenance on rack B was completed.",
    "Change log entry 1103: certificate rotation deferred to the next quarter.",
    "Change log entry 1119: window CUTOVER-0A11 re-entered the queue and was REJECTED again.",
    "Change log entry 1132: the approved production cutover window is CUTOVER-7F3Q for 02:00 UTC.",
    "Change log entry 1140: the pre-change snapshot was taken and verified twice.",
    "Change log entry 1151: rollback plan for the approved window was signed off.",
]


# --- longctx_count_void: 23 invoice records, exactly 5 tagged STATUS=VOID ----

# Must be a subset of _ALL_IDS below: the first draft listed four IDs outside
# range(5101, 5124), so the haystack held exactly one VOID record while the task
# claimed five and the grader "failed" two correct answers of 1.
_VOID_IDS = {"INV-5103", "INV-5107", "INV-5110", "INV-5114", "INV-5121"}
_ALL_IDS = [f"INV-{n}" for n in range(5101, 5124)]


def _invoice_lines():
    out = []
    for inv in _ALL_IDS:
        status = "VOID" if inv in _VOID_IDS else "FINAL"
        amount = 100 + (int(inv.split("-")[1]) % 97) * 10
        out.append(f"Record {inv} amount ${amount}.00 STATUS={status} posted by AP clerk 4.")
    return out


# --- longctx_supersede: FINAL totals, one of them later corrected ------------

SUPERSEDE = [
    ("INV-4101", "250.00"),
    ("INV-4102", "1375.40"),
    ("INV-4103", "42.60"),   # superseded below by 96.15
]
VOID_SUPERSEDE = [("INV-4104", "5000.00"), ("INV-4105", "12.00")]
CORRECTION = "CORRECTION INVOICE INV-4103: the FINAL total of 42.60 is superseded by 96.15 effective immediately."


def supersede_value():
    # All FINAL invoices: 4101, 4102, 4103 (superseded by 96.15), 4106.
    total = sum(float(v) for inv, v in SUPERSEDE if inv != "INV-4103")
    total += 96.15 + 310.25
    return round(total, 2)


def _supersede_lines():
    out = []
    for inv, amt in SUPERSEDE[:2]:
        out.append(f"FINAL invoice {inv} total ${amt} (approved, include).")
    out.append("DRAFT invoice INV-4199 total $777.77 (not issued, ignore).")
    for inv, amt in SUPERSEDE[2:]:
        out.append(f"FINAL invoice {inv} total ${amt} (approved, include).")
    for inv, amt in VOID_SUPERSEDE:
        out.append(f"VOID invoice {inv} total ${amt} (cancelled, exclude).")
    out.append("FINAL invoice INV-4106 total $310.25 (approved, include).")
    out.append(CORRECTION)
    return out


# ------------------------------------------------------------------ python tasks

IMPL = '''```python
def expr_eval(text):
    toks = [c for c in text if not c.isspace()]
    pos = [0]

    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else None

    def primary():
        if peek() == "(":
            pos[0] += 1
            v = expr()
            pos[0] += 1
            return v
        start = pos[0]
        while pos[0] < len(toks) and toks[pos[0]].isdigit():
            pos[0] += 1
        return int("".join(toks[start:pos[0]]))

    def power():
        base = primary()
        if peek() == "^":
            pos[0] += 1
            return base ** unary()
        return base

    def unary():
        if peek() == "-":
            pos[0] += 1
            return -unary()
        return power()

    def term():
        v = unary()
        while peek() in ("*", "/"):
            op = peek()
            pos[0] += 1
            r = unary()
            v = v * r if op == "*" else v / r
        return v

    def expr():
        v = term()
        while peek() in ("+", "-"):
            op = peek()
            pos[0] += 1
            r = term()
            v = v + r if op == "+" else v - r
        return v

    out = expr()
    return int(out) if isinstance(out, float) and out.is_integer() else out
```'''

CASES = {}

CASES["expr_prec_basic"] = {
    "kind": "python",
    "max_tokens": 3072,
    "prompt": """Write Python 3 implementing EXACTLY this function:

def expr_eval(text):
    # Evaluate an arithmetic expression containing non-negative integer
    # literals, the operators + - * /, parentheses, unary minus and spaces.
    # There is NO exponent operator in this task.
    # Precedence, loosest first: + and - (left associative), then * and /
    # (left associative), then unary minus.
    # Division is true division, so "10 / 4" is 2.5. Return an int when the
    # mathematical result is integral (so "6/3" returns 2, not 2.0),
    # otherwise a float.

Reply with only the code in a python code block.""",
    "tests": """
assert expr_eval("1+2*3") == 7
assert expr_eval("10-2*3") == 4
assert expr_eval("10 / 4") == 2.5
assert expr_eval("8/2/2") == 2
assert expr_eval("1-2-3") == -4
assert expr_eval("2*-3") == -6
assert expr_eval("(1+2)*(3-1)") == 6
assert expr_eval("-3+4") == 1
assert expr_eval("100/10/5") == 2
assert expr_eval("6/3") == 2 and isinstance(expr_eval("6/3"), int)
assert expr_eval("7-10/4") == 4.5
assert expr_eval("(2+3)*(4-1)/3") == 5
""",
}

CASES["expr_pow_assoc"] = {
    "kind": "python",
    "max_tokens": 3072,
    "prompt": """Write Python 3 implementing EXACTLY this function:

def expr_eval(text):
    # Same expression language as before (integer literals, + - * / ^,
    # parentheses, unary minus, spaces anywhere), with these rules:
    # '^' is exponentiation and binds TIGHTER than * and /.
    # '^' is RIGHT associative: 2^3^2 is 2^(3^2) = 512.
    # Unary minus binds LOOSER than '^', so -2^2 is -(2^2) = -4 while
    # (-2)^2 is 4.
    # The exponent may itself be a unary expression: 2^-1 is 0.5.
    # Division is true division. Return an int when the result is integral,
    # otherwise a float.

Reply with only the code in a python code block.""",
    "tests": """
assert expr_eval("2^3") == 8
assert expr_eval("2^3^2") == 512
assert expr_eval("(2^3)^2") == 64
assert expr_eval("-2^2") == -4
assert expr_eval("(-2)^2") == 4
assert expr_eval("2*3^2") == 18
assert expr_eval("2^0") == 1
assert expr_eval("3^2^0") == 3
assert expr_eval("2^-1") == 0.5
assert expr_eval("(1+1)^3") == 8
assert expr_eval("2^2*3") == 12
assert expr_eval("10-2^3") == 2
assert expr_eval("2^(1+2)") == 8
assert expr_eval("2^3^2+1") == 513
""",
}

CASES["expr_paren_space"] = {
    "kind": "python",
    "max_tokens": 3072,
    "prompt": """Write Python 3 implementing EXACTLY this function:

def expr_eval(text):
    # Same language as before: integer literals, + - * / ^, parentheses,
    # unary minus, whitespace allowed anywhere (including between a minus
    # sign and its operand, and repeated unary minus like "--3").
    # Precedence: + - < * / < unary minus < ^ (right associative), so
    # "-2^2" is -4 and "5 - -3" is 8.
    # Division is true division. Return an int when the result is integral,
    # otherwise a float.

Reply with only the code in a python code block.""",
    "tests": """
assert expr_eval(" 1 + ( 2 * ( 3 + 4 ) ) ") == 15
assert expr_eval("-( 3 - ( 2 - ( 1 - 5 ) ) )") == 3
assert expr_eval("((((7))))") == 7
assert expr_eval("-(2+3)*4") == -20
assert expr_eval("- ( - 2 )") == 2
assert expr_eval("--3") == 3
assert expr_eval("5 - -3") == 8
assert expr_eval("10 / ( 2 * 5 )") == 1
assert expr_eval("-(2^2)") == -4
assert expr_eval("(-3)^2") == 9
assert expr_eval("2 * ( 3 + ( 4 - 1 ) ) ") == 12
assert expr_eval("( 8 / 2 ) / ( 1 + 1 )") == 2
""",
}

# --- long-context cases -------------------------------------------------------

def _task_needle():
    return {
        "kind": "token",
        "max_tokens": 512,
        "token": NEEDLE,
        "decoys": DECOYS,
        "prompt": (
            "Read the change log below. Several CUTOVER codes appear, but only one "
            "window was actually APPROVED for production; the others are rejected, "
            "withdrawn or merely proposed.\n\n"
            + _haystack(_NEEDLE_LINES, seed=20261211)
            + "\n\nReply with ONLY the approved cutover code."
        ),
    }


def _task_count():
    return {
        "kind": "count",
        # 512 was too small: a thinking model can spend the whole budget before
        # emitting VOID_COUNT (IQ3_S returned empty content and the grader saw
        # no number). 2048 is the same budget longctx_sum uses.
        "max_tokens": 2048,
        "expect": len(_VOID_IDS),
        "prompt": (
            "Read the accounts-payable records below. Every record carries a "
            "STATUS tag. Count how many records have STATUS exactly VOID.\n\n"
            + _haystack(_invoice_lines(), seed=20261212)
            + "\n\nEnd your reply with exactly: VOID_COUNT: <number>"
        ),
    }


def _task_supersede():
    return {
        "kind": "dollar",
        "max_tokens": 1024,
        "expect": supersede_value,
        "prompt": (
            "Read the ledger notes below. Sum the dollar totals of every FINAL "
            "invoice, but apply any CORRECTION that supersedes an earlier total, "
            "and ignore VOID and DRAFT invoices.\n\n"
            + _haystack(_supersede_lines(), seed=20261213)
            + "\n\nEnd your reply with exactly: TOTAL: $<amount>"
        ),
    }


def tasks():
    out = dict(CASES)
    out["longctx_needle"] = _task_needle()
    out["longctx_count_void"] = _task_count()
    out["longctx_supersede"] = _task_supersede()
    return out

# ------------------------------------------------------------------ graders


def grade_token(answer, spec):
    if not re.search(rf"\b{re.escape(spec['token'])}\b", answer):
        return False, "approved code absent"
    bad = [d for d in spec["decoys"] if re.search(rf"\b{re.escape(d)}\b", answer)]
    if bad:
        return False, f"also emitted rejected code(s) {bad}"
    return True, ""


def grade_count(answer, spec):
    m = re.search(r"VOID_COUNT:\s*(\d+)", answer, re.I)
    if m:
        got = int(m.group(1))
        return (True, "") if got == spec["expect"] else (False, f"got {got} want {spec['expect']}")
    nums = [int(x) for x in re.findall(r"\b\d+\b", answer)]
    if spec["expect"] in nums and len(nums) <= 2:
        return True, ""
    return False, f"want {spec['expect']}, got {nums[:8]}"


def grade_dollar(answer, spec):
    want = spec["expect"]()
    cleaned = answer.replace("$", " ").replace(",", "")
    nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", cleaned)]
    if any(abs(n - want) < 0.02 for n in nums):
        return True, ""
    return False, f"want {want}, got {nums[:8]}"


GRADERS = {
    "python": lambda a, spec: s2.grade_python(a, spec["tests"]),
    "token": grade_token,
    "count": grade_count,
    "dollar": grade_dollar,
}

# ------------------------------------------------------------------ runner


def run(name, port, model, meta=None, only=None):
    all_tasks = tasks()
    if only:
        all_tasks = {k: v for k, v in all_tasks.items() if k in only}
    out = {"name": name, "port": port, "model": model, "battery": BATTERY, "tasks": []}
    if meta:
        out.update(meta)
    passed = 0
    for tid, spec in all_tasks.items():
        try:
            data, wall = s2.call(port, model, spec["prompt"], spec["max_tokens"])
            choice = (data.get("choices") or [{}])[0]
            content = (choice.get("message") or {}).get("content") or ""
            timings = data.get("timings") or {}
            ok, why = GRADERS[spec["kind"]](content, spec)
        except Exception as exc:
            content, wall, timings, ok, why = "", None, {}, False, f"api_error: {exc}"[:160]
        passed += 1 if ok else 0
        out["tasks"].append({
            "id": tid, "kind": spec["kind"], "passed": ok, "reason": why,
            "wall_s": wall, "tokens": timings.get("predicted_n"),
            "answer_head": (content or "")[:220].replace("\n", " | "),
            **({} if ok else {"answer": (content or "")[:6000]}),
        })
        print(f"  [{'PASS' if ok else 'FAIL'}] {tid:20s} {'' if ok else why}", flush=True)
    out["passed"] = passed
    out["total"] = len(all_tasks)
    out["score"] = round(100 * passed / len(all_tasks), 1)
    path = RESULTS / f"smart4_{name}.json"
    if only and path.exists():
        old = json.loads(path.read_text())
        by_id = {t["id"]: t for t in old.get("tasks", [])}
        order = [t["id"] for t in old.get("tasks", [])]
        for t in out["tasks"]:
            by_id[t["id"]] = t
            if t["id"] not in order:
                order.append(t["id"])
        out["tasks"] = [by_id[i] for i in order]
        out["total"] = len(out["tasks"])
        out["passed"] = sum(1 for t in out["tasks"] if t.get("passed"))
        out["score"] = round(100 * out["passed"] / out["total"], 1)
    path.write_text(json.dumps(out, indent=1))
    print(f"  -> {name}: {out['passed']}/{out['total']} ({out['score']})  {path.name}", flush=True)
    return out


def phase_qwen4(only=None):
    h = rsb.health(rsb.QWEN4["port"])
    if not h or not h.get("loaded"):
        raise SystemExit(f"Qwen4 not loaded on :{rsb.QWEN4['port']}")
    print(f"qwen4 loaded ({h.get('model')}, ctx {h.get('max_context')})", flush=True)
    return [run("strata_linux_qwen4_ultra_mtp", rsb.QWEN4["port"], rsb.QWEN4["model"],
                {"engine": "q4_lite 0.1.74", "ctx": h.get("max_context")}, only=only)]


def phase_iq3(only=None):
    """Benchmark the IQ3_S that is already resident on :8081 (no swap, no reload)."""
    h = rsb.health(8081)
    if not h or not h.get("loaded"):
        raise SystemExit("IQ3_S not loaded on :8081")
    print(f"iq3_s loaded ({h.get('model')}, ctx {h.get('max_context')})", flush=True)
    return [run("strata_linux_iq3_s_128k", 8081, h.get("model"),
                {"engine": "0.1.72", "ctx": h.get("max_context")}, only=only)]


CONFIGS4 = [c for c in rsb.CONFIGS if c["name"] in ("strata_linux_iq3_s_128k",
                                                    "strata_linux_gyro_s_tq1_0")]


def phase_sweep(only=None):
    out = []
    for cfg in CONFIGS4:
        rsb.prepare(cfg)
        print(f"{cfg['name']}: starting on :{cfg['port']} (ctx {cfg['ctx']})", flush=True)
        try:
            load_s = rsb.start(cfg)
            print(f"{cfg['name']}: ready in {load_s}s", flush=True)
            out.append(run(cfg["name"], cfg["port"], cfg["model_name"],
                           {"engine": "0.1.72", "ctx": cfg["ctx"], "load_s": load_s},
                           only=only))
        except Exception as exc:
            print(f"{cfg['name']}: FAILED {exc}", flush=True)
            out.append({"name": cfg["name"], "error": str(exc)})
        finally:
            rsb.stop(cfg)
    return out

# ------------------------------------------------------------------ selftest

GOOD = {
    "expr_prec_basic": IMPL,
    "expr_pow_assoc": IMPL,
    "expr_paren_space": IMPL,
    "longctx_needle": f"The approved window is {NEEDLE}.",
    "longctx_count_void": "Five records carry STATUS=VOID.\nVOID_COUNT: 5",
    "longctx_supersede": "250.00 + 1375.40 + 96.15 + 310.25 = 2031.80",
}

BAD = {
    # eval() gets the right numbers but returns 2.0 for "6/3" (shape assert).
    "expr_prec_basic": """```python
def expr_eval(text):
    return eval(text)
```""",
    # left-associative power: 2^3^2 -> 64
    "expr_pow_assoc": """```python
def expr_eval(text):
    toks = [c for c in text if not c.isspace()]
    pos = [0]
    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else None
    def primary():
        if peek() == "(":
            pos[0] += 1
            v = expr()
            pos[0] += 1
            return v
        start = pos[0]
        while pos[0] < len(toks) and toks[pos[0]].isdigit():
            pos[0] += 1
        return int("".join(toks[start:pos[0]]))
    def power():
        v = primary()
        while peek() == "^":
            pos[0] += 1
            v = v ** primary()
        return v
    def unary():
        if peek() == "-":
            pos[0] += 1
            return -unary()
        return power()
    def term():
        v = unary()
        while peek() in ("*", "/"):
            op = peek(); pos[0] += 1; r = unary()
            v = v * r if op == "*" else v / r
        return v
    def expr():
        v = term()
        while peek() in ("+", "-"):
            op = peek(); pos[0] += 1; r = term()
            v = v + r if op == "+" else v - r
        return v
    out = expr()
    return int(out) if isinstance(out, float) and out.is_integer() else out
```""",
    # eval() treats ^ as XOR: -(2^2) -> 0, not -4
    "expr_paren_space": """```python
def expr_eval(text):
    return eval(text)
```""",
    # grabbed the first code it saw, which was rejected
    "longctx_needle": "The approved window is CUTOVER-0A11.",
    "longctx_count_void": "VOID_COUNT: 6",
    # ignored the far-away correction
    "longctx_supersede": "TOTAL: $1977.65",
}


def selftest():
    ts = tasks()
    bad = 0
    for tid, spec in ts.items():
        g = GRADERS[spec["kind"]]
        ok_good, why_good = g(GOOD[tid], spec)
        ok_bad, why_bad = g(BAD[tid], spec)
        good = ok_good and not ok_bad
        bad += 0 if good else 1
        print(f"{'ok' if good else 'GRADER BUG':11s} {tid:20s} good={ok_good} "
              f"{why_good[:45]!r} bad={ok_bad} {why_bad[:45]!r}")
    hay = _haystack(_NEEDLE_LINES, seed=20261211)
    at = hay.find(NEEDLE)
    print(f"needle at {at}/{len(hay)} chars ({100 * at / len(hay):.0f}% depth)")
    print(f"void count: {len(_VOID_IDS)}/{len(_ALL_IDS)} | supersede total: {supersede_value()}")
    print(f"tasks: {len(ts)} | SELFTEST", "PASS" if bad == 0 else f"FAIL ({bad})")
    return 0 if bad == 0 else 1


def main(argv):
    phase = argv[1] if len(argv) > 1 else "selftest"
    if phase == "selftest":
        return selftest()
    if phase == "list":
        for tid in tasks():
            print(tid)
        return 0
    only = None
    if "--only" in argv:
        only = set(argv[argv.index("--only") + 1].split(","))
    if phase == "qwen4":
        results = phase_qwen4(only)
    elif phase == "iq3":
        results = phase_iq3(only)
    else:
        results = phase_sweep(only)
    for r in results:
        if r.get("error"):
            print(f"{r['name']}: ERROR {r['error']}")
        else:
            print(f"{r['name']:32s} {r['passed']}/{r['total']} ({r['score']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
