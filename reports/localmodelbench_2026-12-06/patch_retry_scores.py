#!/usr/bin/env python3
"""Publish the retry-normalised scores (gpt-oss:20b 14->16, qwen3:4b 5->5) on the tracker pages."""
import pathlib
import sys

REPO = pathlib.Path("/tmp/bm")
CHANGE = (
    "<li><b>2026-12-06 18:17 UTC — retry-normalised rescore: gpt-oss:20b <b>14&rarr;16/21</b>, qwen3:4b holds 5/21.</b> "
    "The zero-token loop was re-tested per model: <code>gpt-oss:20b</code> recovered <code>py_regex_match</code> "
    "(attempt 2, 796 chars) and <code>mm_state_note</code> (attempt 2, 173 chars) out of 6 empty failures &mdash; "
    "11 of 13 retry attempts were still empty &mdash; so its fair score is <b>16/21</b>, level with inkling-2-mini's "
    "single attempt. <code>qwen3:4b</code> recovered <b>0 of 8</b>: its retried tasks now return 6,000&ndash;14,800 characters "
    "of prose but still fail the structural graders, and <code>bigint_digits</code> stayed empty 3/3, so <b>5/21 stands</b>. "
    "Rule confirmed: an empty reply is an infrastructure artefact worth one retry, a wrong answer is a real fail.</li>"
)

FL = [
    (
        'title="SMART3 16 + SMART3X 5 = 14/21 (66.7%) at num_ctx=32768, measured 2026-12-06T06:04:32Z; mermaid 6/6">14/21</td>',
        'title="SMART3 16 + SMART3X 5 = 16/21 (76.2%) retry-normalised 2026-12-06T18:17Z: py_regex_match and mm_state_note both passed on attempt 2 (11/13 retry attempts still empty). Single-attempt score was 14/21 at 06:04Z; mermaid 6/6">16/21</td>',
    ),
]
TIER = [
    (
        'title="SMART3 16 + SMART3X 5 = 14/21 (66.7%), measured 2026-12-06T06:04:32Z">14/21</td>',
        'title="SMART3 16 + SMART3X 5 = 14/21 single attempt (06:04Z), 16/21 retry-normalised (18:17Z)">16/21</td>',
    ),
    (
        "the best Ollama model is <b>inkling-2-mini at 16/21</b>, ahead of the <b>14/21</b> tie between gpt-oss:20b, qwen3-coder:30b and qwen3.5:35b-a3b.",
        "the best Ollama single-attempt score is <b>inkling-2-mini at 16/21</b>, and <b>gpt-oss:20b reaches 16/21 retry-normalised</b>; qwen3-coder:30b and qwen3.5:35b-a3b sit at 14/21.",
    ),
    (
        "qwen3:4b</td><td class='num'>4.0B</td><td class='num'>2.5</td><td class='num'>52.4</td><td class='num'>0/3</td><td class='num s21 s21-low' title=\"SMART3 16 + SMART3X 5 = 5/21 (23.8%), measured 2026-12-06T05:29:59Z\">5/21</td>",
        "qwen3:4b</td><td class='num'>4.0B</td><td class='num'>2.5</td><td class='num'>52.4</td><td class='num'>0/3</td><td class='num s21 s21-low' title=\"SMART3 16 + SMART3X 5 = 5/21 (23.8%), measured 2026-12-06T05:29:59Z; retry-normalised 18:17Z recovered 0/8, so 5/21 stands\">5/21</td>",
    ),
]


def apply(path, pairs, label):
    text = path.read_text()
    if "retry-normalised rescore" in text:
        print(f"{label}: already patched")
        return text
    for old, new in pairs:
        if old not in text:
            print(f"{label}: ERROR anchor missing -> {old[:70]}")
            sys.exit(1)
        text = text.replace(old, new, 1)
    path.write_text(text)
    print(f"{label}: patched {len(pairs)} blocks")
    return text


fleet = apply(REPO / "fleet-bench-results.html", FL, "fleet")
tier = apply(REPO / "local-models-by-tier.html", TIER, "tier")

anchor = '<ul style="margin:.2rem 0;padding-left:1.2rem">'
if "retry-normalised rescore" not in fleet.split(anchor, 1)[-1][:200]:
    fleet = fleet.replace(anchor, anchor + CHANGE, 1)
    (REPO / "fleet-bench-results.html").write_text(fleet)
    print("changelog entry added")
else:
    print("changelog entry already present")
