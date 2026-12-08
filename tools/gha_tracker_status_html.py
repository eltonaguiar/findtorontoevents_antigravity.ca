#!/usr/bin/env python3
"""Render the GHA tracker SQLite DB as one self-contained HTML status page.

Read-only: opens the DB with `mode=ro`, so it is safe to run while the
collector holds the write lock. No network calls, no dependencies.

    python3 tools/gha_tracker_status_html.py
    python3 tools/gha_tracker_status_html.py --db path/to.sqlite3 --out path/to.html
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sqlite3
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = REPO_ROOT / "reports" / "gha_tracker" / "gha_job_tracker.sqlite3"
DEFAULT_OUT = REPO_ROOT / "reports" / "gha_tracker" / "status.html"

CATEGORY_ORDER = [
    "module_not_found", "http_404", "missing_file", "http_401_403",
    "rate_limited", "asset_class_mismatch", "symbol_lookup_failed",
    "timeout", "flaky_retry_pass", "empty_result",
]

# Categories that are an upstream/peer condition rather than a repo defect.
NOT_OUR_BUG = {"rate_limited", "http_401_403", "flaky_retry_pass"}


def esc(value) -> str:
    return html.escape("" if value is None else str(value))


def rows(cx: sqlite3.Connection, sql: str, args: tuple = ()) -> list[tuple]:
    return cx.execute(sql, args).fetchall()


def parse_missing_path(sample: str) -> str | None:
    """Pull the absent path out of a `Could not load /path: ...` style line.

    Two shapes show up in real logs: our own loader's
    `[WARN] Could not load <path>: [Errno 2] ...` and Python's raw
    `FileNotFoundError: [Errno 2] ...: '<path>'`. Anything else is skipped
    rather than guessed at.
    """
    m = re.search(r"Could not load ([^:\s]+)", sample)
    if m:
        return m.group(1)
    m = re.search(r"FileNotFoundError:.*?: '([^']+)'", sample)
    return m.group(1) if m else None


def render(db: Path) -> str:
    cx = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        totals = {
            "workflows": rows(cx, "SELECT COUNT(*) FROM workflows")[0][0],
            "runs": rows(cx, "SELECT COUNT(*) FROM runs")[0][0],
            "jobs": rows(cx, "SELECT COUNT(*) FROM run_jobs")[0][0],
            "jobs_with_logs": rows(
                cx, "SELECT COUNT(*) FROM run_jobs WHERE log_path IS NOT NULL")[0][0],
            "findings": rows(cx, "SELECT COUNT(*) FROM findings")[0][0],
        }
        categories = rows(cx, """
            SELECT category, COUNT(*) FROM findings GROUP BY category
            ORDER BY 2 DESC""")
        findings_by_wf = dict(rows(cx, """
            SELECT workflow, COUNT(*) FROM findings GROUP BY workflow"""))
        latest = rows(cx, """
            SELECT r.path, r.conclusion, r.created_at, w.name
            FROM runs r
            LEFT JOIN workflows w ON w.path = r.path
            WHERE r.created_at = (
                SELECT MAX(created_at) FROM runs r2 WHERE r2.path = r.path)
            ORDER BY r.path""")
        missing = rows(cx, """
            SELECT workflow, sample FROM findings WHERE category='missing_file'""")
        meta = {}
        try:
            meta = dict(rows(cx, "SELECT key, value FROM meta"))
        except sqlite3.Error:
            pass
    finally:
        cx.close()

    # Absent inputs, keyed by the path, not by the log line around it.
    absent: dict[str, dict] = {}
    for workflow, sample in missing:
        path = parse_missing_path(sample or "")
        if not path:
            continue
        entry = absent.setdefault(path, {"workflows": set(), "count": 0})
        entry["workflows"].add(workflow)
        entry["count"] += 1

    present = sum(1 for _, c, _, _ in latest if (c or "").lower() == "success")
    generated = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    cat_rows = "\n".join(
        f"<tr><td>{esc(cat)}</td><td class='n'>{n}</td>"
        f"<td>{'<span class=upstream>upstream / not a repo defect</span>' if cat in NOT_OUR_BUG else ''}</td></tr>"
        for cat, n in categories)

    wf_rows = "\n".join(
        f"<tr><td class='wf'>{esc(path)}</td>"
        f"<td class='{esc((conclusion or 'unknown').lower())}'>{esc(conclusion or 'unknown')}</td>"
        f"<td>{esc(created_at)}</td>"
        f"<td class='n'>{findings_by_wf.get(path, 0)}</td>"
        f"<td>{esc((name or '')[:48])}</td></tr>"
        for path, conclusion, created_at, name in latest)

    absent_rows = "\n".join(
        f"<tr><td class='wf'>{esc(path)}</td><td class='n'>{v['count']}</td>"
        f"<td>{esc(', '.join(sorted(v['workflows'])))}</td></tr>"
        for path, v in sorted(absent.items(), key=lambda kv: -kv[1]["count"])) or (
        "<tr><td colspan=3>no missing_file findings with a parseable path</td></tr>")

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>GitHub Actions tracker status</title>
<style>
:root{{color-scheme:light dark}}
body{{font:14px/1.5 ui-sans-serif,system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
margin:0;padding:24px;max-width:1200px}}
h1{{font-size:22px;margin:0 0 4px}} h2{{font-size:16px;margin:28px 0 8px}}
.sub{{opacity:.65;margin:0 0 20px}}
.cards{{display:flex;flex-wrap:wrap;gap:12px;margin:16px 0}}
.card{{border:1px solid #8884;border-radius:8px;padding:10px 14px;min-width:120px}}
.card .k{{font-size:26px;font-weight:600;display:block}}
.card .l{{font-size:12px;opacity:.65;text-transform:uppercase;letter-spacing:.04em}}
table{{border-collapse:collapse;width:100%;font-size:13px}}
th,td{{text-align:left;padding:5px 8px;border-bottom:1px solid #8883;vertical-align:top}}
th{{font-size:12px;text-transform:uppercase;letter-spacing:.03em;opacity:.7}}
td.n{{text-align:right;font-variant-numeric:tabular-nums}}
td.wf{{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px}}
.success{{color:#17803d}} .failure{{color:#b42318}}
.cancelled,.timed_out,.skipped{{color:#8a6d00}}
.upstream{{font-size:11px;opacity:.6}}
.note{{border-left:3px solid #8886;padding:2px 0 2px 12px;margin:10px 0;font-size:13px;opacity:.85}}
</style></head><body>
<h1>GitHub Actions tracker — status</h1>
<p class="sub">Generated {generated} from <code>{esc(db.name)}</code>. Read-only view of the
tracker DB; conclusions come from the run metadata, findings from the mined job log text.
A green run with findings is a run that passed while doing less than it claimed.</p>

<div class="cards">
  <div class="card"><span class="k">{totals['workflows']}</span><span class="l">workflows</span></div>
  <div class="card"><span class="k">{totals['runs']}</span><span class="l">runs</span></div>
  <div class="card"><span class="k">{totals['jobs']}</span><span class="l">jobs</span></div>
  <div class="card"><span class="k">{totals['jobs_with_logs']}</span><span class="l">jobs with log text</span></div>
  <div class="card"><span class="k">{totals['findings']}</span><span class="l">findings</span></div>
  <div class="card"><span class="k">{present}/{len(latest)}</span><span class="l">latest runs green</span></div>
</div>

<div class="note">Latest-N window, not an archive: each workflow keeps its last
2 runs, so a workflow absent from the tables below was not scanned in this pass.
{totals['jobs'] - totals['jobs_with_logs']} jobs have no retained log (GitHub expires them,
API returns 410) and are <b>unverified</b>, not passing.</div>

<h2>Findings by category</h2>
<table><thead><tr><th>Category</th><th class="n">Count</th><th>Reading</th></tr></thead>
<tbody>{cat_rows}</tbody></table>

<h2>Inputs absent at scan time</h2>
<div class="note">Every path below was reported by a loader as missing during the run.
These are regenerated live-state files (<code>**/data/active_picks.json</code> is gitignored),
so a fresh Actions checkout has none of them; the loader catches
<code>FileNotFoundError</code>, warns, and returns an empty list — which is why the run
can still conclude <code>success</code>.</div>
<table><thead><tr><th>Absent input</th><th class="n">Log hits</th><th>Workflow(s)</th></tr></thead>
<tbody>{absent_rows}</tbody></table>

<h2>Per-workflow latest run</h2>
<table><thead><tr><th>Workflow path</th><th>Conclusion</th><th>Latest run</th>
<th class="n">Findings</th><th>Name</th></tr></thead>
<tbody>{wf_rows}</tbody></table>

<p class="sub">Source data: <code>reports/gha_tracker/gha_job_tracker.sqlite3</code>
(owner: buffy). Regenerate with <code>python3 tools/gha_tracker_status_html.py</code>.
Tracker data only — no trading decision depends on this page.</p>
</body></html>
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()
    if not args.db.exists():
        ap.error(f"no tracker DB at {args.db}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(args.db), encoding="utf-8")
    print(f"wrote {args.out} ({args.out.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
