#!/usr/bin/env python3
"""Publish the settled 1M-needle verdict to the four bench pages.

Reads /tmp/inkling_1m_settle.json, so it can only run after the needle finished.
Idempotent: guarded by a marker string. Rewrites the two stale "did not answer"
sentences on each fleet page and prepends a changelog entry.
"""
import json
import pathlib
import re
import sys

PAGES = [
    "/tmp/BROKENMERMAIDTEST/fleet-bench-results.html",
    "/tmp/AIModelBenchmarks/bench_results.html",
]
MARK = "1M needle settled"          # idempotency marker
RUN = json.load(open("/tmp/inkling_1m_settle.json"))
needle = [r for r in RUN["runs"] if r.get("step") == "needle_1048576"][-1]
PASSED = bool(needle.get("found"))
TOK = needle.get("prompt_tokens") or 0
SECS = int(needle.get("wall_s") or 0)
RATE = needle.get("prefill_tok_s") or 0
CONTENT = (needle.get("content") or "").replace("&", "&amp;").replace("<", "&lt;")

if PASSED:
    new_para = (f"The same needle was then re-run with a 160-minute client timeout and "
                f"<b>answered correctly</b>: <code>ZEPHYR-9142</code> returned from a "
                f"<b>{TOK:,}-token prompt</b> after {SECS} s of prefill "
                f"(~{RATE:.0f} tok/s), so <b>1M-depth retrieval is verified</b> — the "
                f"full declared context is usable, not just allocatable.")
    short = (f"<b>The 1M-depth needle was settled</b> — <code>ZEPHYR-9142</code> was retrieved "
             f"from a <b>{TOK:,}-token prompt</b> in {SECS} s of prefill (~{RATE:.0f} tok/s).")
    changelog = (f"<li><b>2026-12-06 {SECS}s prefill — 1M needle settled: PASS at full depth.</b> "
                 f"After the 06:33 UTC attempt died at 830k/1,048,576 tokens on a 90-minute client "
                 f"timeout, the needle was re-run on an idle GPU with a 160-minute timeout: "
                 f"<b>{TOK:,} prompt tokens</b> prefilled in {SECS} s (~{RATE:.0f} tok/s) and the "
                 f"planted passphrase <code>ZEPHYR-9142</code> returned. <b>1,048,576-token retrieval "
                 f"is verified</b>, so the 1M context is usable rather than only allocatable. "
                 f"Separately, a 12-run probe shows the five zero-token tasks on the 21-task battery "
                 f"are an <i>intermittent</i> empty-generation loop (the normally-passing "
                 f"<code>py_flatten</code> returns 0 chars at a 12288 cap), not a budget artefact; "
                 f"16/21 stays the single-attempt score and needs a retry rule to be comparable. "
                 f"See <code>updates/2026-12-06-inkling-2-mini-and-ollama-upgrade.md</code>.</li>")
else:
    err = needle.get("error") or "no answer"
    new_para = (f"The same needle was then re-run with a 160-minute client timeout; it again did not "
                f"answer ({err}; prefill reached {TOK:,} tokens, {SECS} s). "
                f"<b>518k remains the deepest verified depth</b>; 1M-depth retrieval is not claimed.")
    short = f"<b>The 1M-depth needle was re-run and still did not answer</b> ({SECS} s, {TOK:,} tokens)."
    changelog = (f"<li><b>2026-12-06 — 1M needle settled: still no answer.</b> Re-run with a "
                 f"160-minute timeout: {err} after {SECS} s / {TOK:,} prompt tokens. 518k remains "
                 f"the deepest verified retrieval depth. A 12-run probe also shows the zero-token "
                 f"tasks are an intermittent empty-generation loop, not a budget cap.</li>")

OLD_LONG = re.compile(
    r"The full 1M-token needle was then attempted and <b>did not answer</b>.*?claimed\.",
    re.S)
OLD_SHORT = re.compile(
    r"<b>The 1M-depth needle did not answer</b>[^<]*?— prompt eval reached.*?retrieval depth</b>\.",
    re.S)

for page in PAGES:
    p = pathlib.Path(page)
    h = p.read_text()
    if MARK in h:
        print(f"skip (already patched): {page}")
        continue
    n1 = len(OLD_LONG.findall(h))
    n2 = len(OLD_SHORT.findall(h))
    h2 = OLD_LONG.sub(new_para, h)
    h2 = OLD_SHORT.sub(short, h2)
    # prepend the changelog entry right after the changelog <ul> opener
    anchor = re.search(r'(<ul style="margin:\.2rem 0;padding-left:1\.2rem">)', h2)
    if not anchor:
        sys.exit(f"changelog anchor missing in {page}")
    h2 = h2[:anchor.end()] + changelog + h2[anchor.end():]
    if MARK not in h2:
        h2 = h2.replace("</body>", f"<!-- {MARK} -->\n</body>", 1)
    p.write_text(h2)
    print(f"patched {page}: long={n1} short={n2} passed={PASSED} tokens={TOK} secs={SECS} rate={RATE:.0f}")
