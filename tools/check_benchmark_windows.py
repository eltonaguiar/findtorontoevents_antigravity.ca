#!/usr/bin/env python3
"""Fail a publish when an annualised benchmark figure is printed without its window.

Each row's ``benchmark`` block carries its OWN window and its own annualised
benchmark return, so the same series yields a different value on every row: on
2026-12-08 the page carried 33 distinct SPY values (6.7 .. 20.9) and 8 distinct IWC
values (5.0, 7.4, 7.5, 9.7, 10.7, 11.9, 12.3, 14.3). Every one of them was correct
over its own span and every one of them read as "the" class benchmark, because the
page said "Annualised over its own window" and never printed the window. Two IWC
figures that looked like a contradiction (10.7 vs 11.9) were simply two rows over
two windows.

This gate reads ONLY the published artifacts (the hub JSON and the rendered page),
so it runs where ``data/cache/`` does not exist - CI and the Pages mirror:

  python3 tools/check_benchmark_windows.py                    # hub + page
  python3 tools/check_benchmark_windows.py --hub other.json --html other.html
  python3 tools/check_benchmark_windows.py --json             # machine-readable

Exit 0 = every published benchmark figure names the series, the span and the
compounding method it is a claim about, and every rendered per-row figure carries
its window in the same cell/sentence.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_HUB = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
DEFAULT_HTML = os.path.join(ROOT, "docs", "strategy_hub", "strategies.html")

DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
# A verdict span in the status cell: the window chip must be in the same cell.
VERDICT_SPAN_RE = re.compile(
    r"<span class='(?:beat|lag|ext)'>"
    r"(?:beats|LAGS|LOSES|IS the benchmark)[^<]*</span>")
HEADLINE_RE = re.compile(r"Annualised over its own")
WINDOW_CELL_RE = re.compile(r"<td class='bwin'[^>]*>([^<]*)</td>")


def check_hub(payload):
    """(errors, warnings, summary) for the published JSON payload."""
    errors, warnings = [], []
    rows = payload.get("strategies")
    if not isinstance(rows, list) or not rows:
        return ["artifact has no 'strategies' array - wrong file?"], warnings, {}
    judged = 0
    per_series = {}
    for r in rows:
        b = r.get("benchmark")
        if not isinstance(b, dict) or not b:
            continue
        judged += 1
        rid = r.get("id")
        window = str(b.get("window") or "").strip()
        method = str(b.get("ann_method") or "").strip()
        if not window:
            errors.append("%s: benchmark block carries no window - the annualised "
                          "figure cannot be attributed to a span, so two rows quoting "
                          "different values for one series look like a contradiction"
                          % rid)
        elif not DATE_RE.search(window):
            errors.append("%s: benchmark window %r contains no ISO date - it cannot be "
                          "compared with another row's window" % (rid, window))
        if not method:
            errors.append("%s: benchmark block carries no ann_method - 'compounded over "
                          "entry-date vintages' is not the same claim as buy-and-hold"
                          % rid)
        series = b.get("bench_series")
        if series and isinstance(b.get("bench_ann_pct"), (int, float)):
            per_series.setdefault(str(series), set()).add(b["bench_ann_pct"])
        if b.get("verdict") is not None and b.get("bench_ann_pct") is None:
            errors.append("%s: publishes verdict %r with no bench_ann_pct - a verdict "
                          "without the number it was computed from" % (rid, b.get("verdict")))
    block = payload.get("class_benchmarks")
    if isinstance(block, dict):
        for cls, rec in block.items():
            if not isinstance(rec, dict):
                continue
            if isinstance(rec.get("ann_pct"), (int, float)) and not rec.get("ann_window"):
                errors.append("class_benchmarks[%s] publishes ann_pct %r with no "
                              "ann_window - a class figure with no span" % (cls, rec["ann_pct"]))
    summary = {"rows": len(rows), "benchmarked_rows": judged,
               "distinct_values_per_series": {k: len(v) for k, v in sorted(per_series.items())}}
    return errors, warnings, summary


def check_html(html):
    """(errors, warnings, summary) for the rendered page."""
    errors, warnings = [], []
    if "id=\"hub\"" not in html and "id='hub'" not in html:
        return ["page has no strategy table (#hub) - wrong file?"], warnings, {}
    thead_m = re.search(r"<table id=\"hub\">.*?</thead>", html, re.S)
    if not thead_m:
        return ["could not find the #hub table header"], warnings, {}
    thead = thead_m.group(0)
    # <thead> is not a column header: count real <th> elements only.
    n_th = len(re.findall(r"<th\b", thead))
    for key, label in (("bser", "bench (series)"), ("bann", "bench %/yr"),
                       ("bwin", "bench window")):
        if ('data-k="%s"' % key) not in thead:
            errors.append("strategy table has no %s column - a benchmark figure "
                          "without a window column can only live in prose" % label)
    # Every row: one cell per header, and the verdict text (if any) carries its window.
    rows = re.split(r"<tr class='row'", html)[1:]
    short_rows = []
    naked_verdicts = []
    window_cells = 0
    for chunk in rows:
        body = chunk.split("</tr>", 1)[0]
        n_td = body.count("<td")
        if n_td != n_th:
            short_rows.append(n_td)
        for _wc in WINDOW_CELL_RE.findall(body):
            if _wc.strip() not in ("", "-"):
                window_cells += 1
                break
        for m in VERDICT_SPAN_RE.finditer(body):
            tail = body[m.end():m.end() + 400]
            if "<span class='bwin'" not in tail:
                naked_verdicts.append(body[:120])
    if short_rows:
        errors.append("%d row(s) have a different cell count from the %d header columns "
                      "(first offenders: %s) - the table would render misaligned"
                      % (len(short_rows), n_th, short_rows[:5]))
    if naked_verdicts:
        errors.append("%d row(s) render a benchmark verdict with no row-window beside "
                      "it (first: %s...)" % (len(naked_verdicts), naked_verdicts[0]))
    # The headline sentence: "Annualised over its own row window (...)" must print it.
    headlines = 0
    for m in HEADLINE_RE.finditer(html):
        headlines += 1
        tail = html[m.end():m.end() + 300]
        if not DATE_RE.search(tail):
            errors.append("headline says 'Annualised over its own...' with no window "
                          "date after it: %r" % html[m.start():m.start() + 120])
    summary = {"rows": len(rows), "header_columns": n_th,
               "rows_with_bench_window": window_cells, "headline_sentences": headlines}
    return errors, warnings, summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hub", default=DEFAULT_HUB)
    ap.add_argument("--html", default=DEFAULT_HTML)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--skip-html", action="store_true")
    args = ap.parse_args()

    errors, warnings, summary = [], [], {}
    if not os.path.exists(args.hub):
        errors.append("hub artifact %s does not exist" % args.hub)
    else:
        with open(args.hub, encoding="utf-8") as fh:
            e, w, s = check_hub(json.load(fh))
        errors += e
        warnings += w
        summary["hub"] = s
    if not args.skip_html:
        if not os.path.exists(args.html):
            errors.append("page artifact %s does not exist" % args.html)
        else:
            with open(args.html, encoding="utf-8", errors="ignore") as fh:
                e, w, s = check_html(fh.read())
            errors += e
            warnings += w
            summary["html"] = s

    if args.json:
        print(json.dumps({"ok": not errors, "errors": errors, "warnings": warnings,
                          "summary": summary}, indent=2))
    else:
        for w in warnings:
            print("WARN  " + w)
        for e in errors:
            print("ERROR " + e)
        sh = summary.get("hub") or {}
        sd = summary.get("html") or {}
        if sh:
            print("hub: %d row(s), %d with a benchmark block; distinct values per series: %s"
                  % (sh.get("rows", 0), sh.get("benchmarked_rows", 0),
                     ", ".join("%s=%d" % (k, v) for k, v
                               in (sh.get("distinct_values_per_series") or {}).items())))
        if sd:
            print("page: %d row(s), %d header column(s), %d row-window cell(s), "
                  "%d annualised headline sentence(s)"
                  % (sd.get("rows", 0), sd.get("header_columns", 0),
                     sd.get("rows_with_bench_window", 0), sd.get("headline_sentences", 0)))
        print("PASS  every published benchmark figure names its window and method"
              if not errors else
              "FAIL  %d benchmark-window defect(s)" % len(errors))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
