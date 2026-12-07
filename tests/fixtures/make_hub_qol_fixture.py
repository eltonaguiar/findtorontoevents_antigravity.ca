#!/usr/bin/env python3
"""Regenerate tests/fixtures/hub_qol_fixture.html (+ tests/fixtures/ledgers/*).

WHY A GENERATOR FOR A "STATIC" FIXTURE
  tests/hub-qol-navigator.spec.ts must not depend on the live 28 MB hub page:
  docs/strategy_hub/strategies.html is regenerated every few minutes by other
  agents and its Next.js chunks only exist on the production FTP server, which is
  why several existing specs fail locally. So the spec drives a hand-written
  fixture that reproduces the markup CONTRACT the sidecar reads (nav#tabs with
  data-t buttons, div.tp panels, table#hub tr.row[data-detail], .tldr boxes) and
  has the sidecar inlined exactly the way tools/strategy_hub.py:4444 inlines it.

  The fixture IS the committed static artifact; this script exists so the inlined
  copy can be refreshed in one command instead of by hand. test_hub_qol_navigator
  _sidecar.py asserts the committed fixture still equals this output, so a stale
  fixture fails loudly instead of testing yesterday's JS.

USAGE
  python3 tests/fixtures/make_hub_qol_fixture.py
"""
from __future__ import annotations

import json
from html import escape as _html_escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SIDECAR = REPO / "tools" / "strategy_hub_qol_navigator.js"

FIXTURE = HERE / "hub_qol_fixture.html"
LEDGERS = HERE / "ledgers"

CSV_HEADER = ("trade_id,agent,row_id,row,symbol,side,entry_utc,entry_et,exit_utc,exit_et,"
              "hold_days,gross_pct,net_pct,cost_bps_rt,exit_reason,tier,tp,sl,tie_break,"
              "stamp_kind,entry_px,exit_px,bracket_ok")

# Two dated trades, one unparsed trade, one with no dates at all.
LEDGERS_ROWS = {
    "FX-TEST-NORMAL": [
        ["t:FX-TEST-NORMAL:2", "zoo", "FX-TEST-NORMAL", "fx_mom", "EURUSD", "LONG",
         "2026-01-05", "2026-01-05 (date only)", "2026-02-02", "2026-02-02 (date only)",
         "28.0", "1.2000", "1.1400", "6", "TIME_EXIT", "BACKTEST", "", "", "",
         "date_only", "1.1000", "1.1132", ""],
        ["t:FX-TEST-NORMAL:1", "zoo", "FX-TEST-NORMAL", "fx_mom", "EURUSD", "SHORT",
         "2026-02-03 14:30:00", "2026-02-03 09:30:00", "2026-02-10 13:00:00",
         "2026-02-10 08:00:00", "7.0", "-0.4000", "-0.4600", "6", "SL", "BACKTEST",
         "", "", "", "intraday", "1.1100", "1.1056", "1"],
        ["t:FX-TEST-NORMAL:0", "zoo", "FX-TEST-NORMAL", "fx_mom", 'GBP"USD', "LONG",
         "2026-03-01", "2026-03-01 (date only)", "2026-04-01", "2026-04-01 (date only)",
         "31.0", "0.0500", "-0.0100", "6", "FLIP_EXIT", "BACKTEST", "", "", "",
         "date_only", "1.2700", "1.2706", "0"],
    ],
    # every trade lost its dates: the row the stamp warning exists for
    "STAMP-UNKNOWN-ROW": [
        ["t:STAMP-UNKNOWN-ROW:1", "zoo", "STAMP-UNKNOWN-ROW", "gap_rev", "ES", "LONG",
         "", "", "", "", "", "0.9000", "0.8400", "6", "", "BACKTEST", "", "", "",
         "unknown", "", "", ""],
        ["t:STAMP-UNKNOWN-ROW:0", "zoo", "STAMP-UNKNOWN-ROW", "gap_rev", "NQ", "SHORT",
         "", "", "", "", "", "-0.2000", "-0.2600", "6", "", "BACKTEST", "", "", "",
         "unknown", "", "", ""],
    ],
    # safe_name('a/b.c d') -> 'a_b_c_d': proves the JS port matches
    # hub_ledger_export.safe_name() end to end.
    "a/b.c d": [
        ["t:ab:1", "zoo", "a/b.c d", "odd id", "CAD", "LONG", "2026-05-01",
         "2026-05-01 (date only)", "2026-05-09", "2026-05-09 (date only)", "8.0",
         "0.3000", "0.2400", "6", "TP", "PAPER_FORWARD", "", "", "", "date_only",
         "1.3600", "1.3641", "1"],
    ],
}


def detail_for(row_id: str, n: int, sample: int = 0) -> dict:
    """A miniature data-detail: nested objects and arrays, like the real blob."""
    d = {
        "id": row_id,
        "name": "Fixture rule " + row_id,
        "class": "FX" if "FX" in row_id else "EQUITY",
        "agent": "zoo",
        "status": "ACCUMULATING",
        "side": "LONG",
        "rule": "buy when the fixture says so",
        "falsifier": "net <= 0 at n >= 30",
        "falsifier_state": "not tested",
        "tier": "BACKTEST",
        "n": n,
        "net_mean_pct": 0.2267,
        "gross_mean_pct": 0.2833,
        "cost_drag_bps": 6,
        "cost_bps_rt": 6,
        "t": 1.4,
        "t_iid": 1.1,
        "ladder": "ACCUMULATING",
        "window": "2026-01-05 to 2026-04-01",
        "universe": ["EURUSD", "GBPUSD"],
        "symbols": ["EURUSD"],
        "hold": "median 28d",
        "required_n": 30,
        "data_source": "fixture",
        "data_snapshot_sha256": "0123456789abcdef0123456789abcdef",
        "code_path": "baby_strategies/fixture.py",
        "code_ok": True,
        "source_file": "docs/submissions/fixture.md",
        "source_doc": "docs/submissions/fixture.md",
        "horizon": {"label": "daily", "median_hold_days": 28, "source": "trades"},
        "span": {"n": n, "days": 120, "first": "2026-01-05", "last": "2026-04-01",
                 "trades_per_year": 30, "median_hold_days": 28},
        "by_symbol": [{"symbol": "EURUSD", "n": n, "mean_pct": 0.2, "t": 1.0,
                       "win_pct": 66.7, "med_hold_d": 28, "long": n, "short": 0,
                       "first": "2026-01-05", "last": "2026-04-01"}],
        "open_pick": None,
        "staleness_days": 12,
        "last_trade": "2026-04-01",
        "stamp_mix": {"intraday": 1, "date_only": 2, "unknown": 0},
        "notes": None,
        "post_hoc": False,
    }
    if row_id == "STAMP-UNKNOWN-ROW":      # an extra key only some rows carry
        d["intrabar_check"] = "no entry date, cannot check"
        d["bar_resolution"] = "unknown"
    if row_id == "MISSING-LEDGER-ROW":     # the inline sample the fallback shows
        d["last_trades"] = [
            {"symbol": "CHFUSD", "side": "LONG", "entry_utc": f"2026-0{i}-01",
             "entry_et": f"2026-0{i}-01 (date only)", "exit_utc": f"2026-0{i}-08",
             "exit_et": f"2026-0{i}-08 (date only)", "hold_days": 7.0,
             "net_pct": 0.1 * i, "stamp_kind": "date_only", "exit_reason": "TP"}
            for i in range(1, sample + 1)
        ]
    return d


def row_html(row_id: str, n: int, sample: int = 0) -> str:
    d = detail_for(row_id, n, sample)
    # Quoted exactly the way the hub quotes it (strategy_hub.py:3292 emits
    # data-detail='{detail}' where detail is html.escape(json, quote=True)).
    # Raw JSON inside a double-quoted attribute would be parsed by the browser
    # as data-detail="{" plus junk, so dataset.detail - and with it the whole
    # drilldown - would silently degrade to "{".
    detail = _html_escape(json.dumps(d), quote=True)
    return (
        "<tr class='row' data-cls='FX' data-agent='zoo' data-status='ACCUMULATING' "
        "data-stamp='date_only' data-n='{n}' data-mean='0.2267' data-t='1.4' "
        "data-pf='1.1' data-rank='3' data-name='{name}' "
        "data-q='{q}' data-detail='{detail}'>"
        "<td>FX</td><td>zoo</td><td><b>{name}</b></td><td>LONG</td><td>daily</td>"
        "<td>ACCUMULATING</td><td>LEDGER</td><td>{n}</td><td>0.283 -> 0.227</td>"
        "<td>0.227</td><td>1.4</td><td>1.1</td><td>fixture</td><td>baby</td>"
        "<td>net<=0</td><td>-</td><td>drilldown</td></tr>"
    ).format(n=n, name=d["name"], q=row_id.lower(), detail=detail)


TAB_BUTTONS = [
    ("overview", "Overview"), ("library", "Strategy Library"),
    ("forward", "Forward Lab"), ("livesig", "Live Signals"),
    ("gates", "Gate-Panels"), ("audit", "Audit & Data"), ("method", "Methodology"),
]

TLDR_DUP = ("<b>Headline pick</b> &mdash; FIXTURE-HEADLINE &middot; mean net 0.227 "
            "&middot; t 1.4 &middot; PF 1.1 &middot; nothing here is a result.")

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Strategy Hub fixture - QoL navigator contract test</title>
<style>
body{background:#0d1117;color:#c9d1d9;font:14px/1.5 system-ui,sans-serif;margin:16px}
table{border-collapse:collapse;width:100%%}
th,td{border:1px solid #30363d;padding:3px 6px;text-align:left}
.tldr{background:#0f1a26;border-left:3px solid #3fb950;padding:10px 14px;margin:12px 0}
.fresh{background:#161b22;border:1px solid #30363d;padding:8px 12px;margin:8px 0}
.meta{color:#8b949e;font-size:.8rem}
.drow td{background:#0b1016}
.dl{padding:8px}
h2,h3{scroll-margin-top:64px}
#tabs button.on{background:#1f6feb;color:#fff}
.spacer{height:900px}
</style></head><body>
<h1>Strategy Hub <small>(fixture)</small></h1>
<div class="meta">protocol strategy-record/v1 &middot; 5 strategies from 2 agent(s) &middot; generated 2026-12-05T00:00:00+00:00</div>
<div class="warn"><b>PAPER ONLY.</b> Fixture content: no orders, no capital, not investment advice.</div>
<nav id="tabs">
%(tabs)s
</nav>
<div class="tp" id="tp-overview">
<h2 id="overview">Overview &mdash; the result before the detail</h2>
<div class="tldr">%(tldr)s</div>
<h3>Per-class closed-trade evidence</h3><div class="fresh">one</div>
<h3>The ladder to real money</h3><div class="fresh">two</div>
<div class="spacer"></div>
</div>
<div class="tp" id="tp-audit" hidden>
<h2 id="audit">Audit & Data &mdash; where every number comes from</h2>
<h3>Data provenance & integrity</h3><div class="fresh">audit body</div>
</div>
<div class="tp" id="tp-forward" hidden>
<h2 id="forward">Forward Lab &mdash; picks made before the result</h2>
<h3>The forward clock</h3><div class="fresh">forward body</div>
</div>
<div class="tp" id="tp-livesig" hidden>
<h2 id="livesig">Live Signals &mdash; confirmed forward paper fills, marked daily</h2>
<div class="fresh">open position EURUSD LONG last 1.1141 unrealized +0.36%%</div>
</div>
<div class="tp" id="tp-gates" hidden>
<h2 id="gates">Gate-Panels &mdash; audits of the gates themselves</h2>
<h3>Panel A</h3><div class="fresh">gate A</div>
</div>
<div class="tp" id="tp-method" hidden>
<h2 id="method">Methodology &mdash; how to read this page</h2>
<h3>ELI5</h3><div class="fresh">method body</div>
</div>
<div class="tp" id="tp-forward2" hidden>
<div class="fresh">open forward pick book (no heading of its own, exactly like the real page)</div>
</div>
<div class="tp" id="tp-library" hidden>
<h2 id="library">Strategy Library &mdash; click any row for its ledger</h2>
<div class="tldr">%(tldr)s</div>
<div class="fresh"><b>How to read a row:</b> fixture text.</div>
<div id="hubtoolbar"><input id="hubsearch" type="text"><button id="csvexp" type="button">sibling CSV export</button> <span id="hubcount"></span></div>
<table id="hub"><thead><tr>
<th class="sort" data-k="cls" data-t="s">Class</th><th class="sort" data-k="agent" data-t="s">Agent</th>
<th class="sort" data-k="name" data-t="s">Strategy</th><th>Side</th>
<th class="sort" data-k="hz" data-t="s">Horizon</th><th class="sort" data-k="rank" data-t="n">Status</th>
<th>evidence</th><th class="sort" data-k="n" data-t="n">n</th><th>gross &rarr; net</th>
<th class="sort" data-k="mean" data-t="n">mean net %%</th><th class="sort" data-k="t" data-t="n">t</th>
<th class="sort" data-k="pf" data-t="n">PF</th><th>data</th><th>code</th><th>falsifier</th>
<th>blocked / why</th><th>Drilldown v4</th></tr></thead>
<tbody>
%(rows)s
</tbody></table>
<h3>What the columns mean</h3><div class="fresh">column notes</div>
</div>
<script>
/* The hub's own library closure, reproduced faithfully: the sidecar is injected
   at __NAV_JS__, i.e. after rows()/show()/updCount() exist and before sorting. */
(function () {
  var tb = document.querySelector('#hub tbody');
  var rows = function () { return Array.prototype.slice.call(tb.querySelectorAll('tr.row')); };
  var classFilter = 'all', hzFilter = 'all', stampFilter = 'all', q = '';
  function show(r) {
    var ok = (classFilter === 'all' || r.dataset.cls === classFilter)
          && (hzFilter === 'all' || r.dataset.hz === hzFilter)
          && (stampFilter === 'all' || r.dataset.stamp === stampFilter)
          && (q === '' || (r.dataset.q || '').indexOf(q) !== -1);
    r.style.display = ok ? '' : 'none';
    var d = r.nextElementSibling;
    if (d && d.classList.contains('drow') && !ok) { d.remove(); }
    return ok;
  }
  function updCount() {
    var el = document.getElementById('hubcount'); if (!el) return;
    var n = 0; rows().forEach(function (r) { if (r.style.display !== 'none') n++; });
    el.textContent = n + ' / ' + rows().length + ' rows shown';
  }
  function showClosed() { }
  document.querySelectorAll('.h').forEach(function (b) { b.onclick = function () { hzFilter = b.dataset.h; rows().forEach(show); }; });
  document.querySelectorAll('.f').forEach(function (b) { b.onclick = function () { classFilter = b.dataset.c; rows().forEach(show); }; });
  document.querySelectorAll('.s').forEach(function (b) { b.onclick = function () { stampFilter = b.dataset.s; rows().forEach(show); showClosed(); }; });

/* __SEARCHCSV_JS__ */
  var qEl = document.getElementById('hubsearch');
  if (qEl) { qEl.addEventListener('input', function () { q = qEl.value.trim().toLowerCase(); rows().forEach(show); updCount(); }); }
  updCount();

/* __NAV_JS__ */
%(sidecar)s

  rows().forEach(function (r) {
    r.addEventListener('click', function (ev) {
      if (ev.target.tagName === 'A') return;
      var next = r.nextElementSibling;
      if (next && next.classList.contains('drow')) { next.remove(); return; }
      var d = {}; try { d = JSON.parse(r.dataset.detail || '{}'); } catch (e) { d = { name: r.dataset.name }; }
      var tr = document.createElement('tr'); tr.className = 'drow';
      var td = document.createElement('td'); td.colSpan = 17;
      td.innerHTML = '<div class="dl"><span class="dclose">[close]</span><b>' + (d.name || '') + '</b> (' + (d.id || '') + ')</div>';
      tr.appendChild(td); r.after(tr);
      var c = tr.querySelector('.dclose'); if (c) c.onclick = function () { tr.remove(); };
    });
  });
})();
</script>
<script>
/* The hub's tab handler (a SEPARATE closure in the real page): panel visibility
   is driven by hidden, and the forward tab key shows two panels. */
(function () {
  var nav = document.getElementById('tabs'); if (!nav) return;
  var map = { overview: ['tp-overview'], library: ['tp-library'], forward: ['tp-forward', 'tp-forward2'],
              livesig: ['tp-livesig'], gates: ['tp-gates'], audit: ['tp-audit'], method: ['tp-method'] };
  function show(id, push, scroll) {
    Object.keys(map).forEach(function (t) {
      var on = (t === id);
      map[t].forEach(function (pid) { var el = document.getElementById(pid); if (el) el.hidden = !on; });
    });
    Array.prototype.forEach.call(nav.querySelectorAll('button'), function (b) { b.classList.toggle('on', b.getAttribute('data-t') === id); });
    try { localStorage.setItem('hubtab', id); } catch (e) { }
    if (push) { try { history.replaceState(null, '', '#' + id); } catch (e) { } }
    if (scroll) { var h = document.getElementById(id); if (h) { try { h.scrollIntoView({ block: 'start', behavior: 'smooth' }); } catch (e) { h.scrollIntoView(); } } }
  }
  Array.prototype.forEach.call(nav.querySelectorAll('button'), function (b) { b.onclick = function () { show(b.getAttribute('data-t'), true, true); }; });
  window.addEventListener('hashchange', function () { var hid = (location.hash || '').replace('#', ''); if (map[hid]) show(hid, false, true); });
  var _hashTab = (location.hash || '').replace('#', '');
  var id = _hashTab;
  if (!map[id]) { try { id = localStorage.getItem('hubtab') || 'overview'; } catch (e) { id = 'overview'; } }
  if (!map[id]) id = 'overview';
  show(id, false, !!map[_hashTab]);
})();
</script>
</body></html>
"""


def build_page() -> str:
    import html as _h
    sidecar = SIDECAR.read_text(encoding="utf-8")
    tabs = "\n".join(
        '<button data-t="%s"%s>%s <small>fixture</small></button>'
        % (_h.escape(k), ' class="on"' if k == "overview" else "", _h.escape(lbl))
        for k, lbl in TAB_BUTTONS
    )
    rows = "\n".join([
        row_html("FX-TEST-NORMAL", 3),
        row_html("STAMP-UNKNOWN-ROW", 2),
        row_html("a/b.c d", 1),
        row_html("MISSING-LEDGER-ROW", 5, sample=5),
        row_html("FX-TEST-NORMAL-DUP", 3),
    ])
    return PAGE % {"tabs": tabs, "rows": rows, "sidecar": sidecar, "tldr": TLDR_DUP}


def main() -> None:
    FIXTURE.write_text(build_page(), encoding="utf-8")
    LEDGERS.mkdir(parents=True, exist_ok=True)
    import hashlib

    manifest = {"generated_at": "2026-12-05T00:00:00+00:00", "row_id": {},
                "snapshot": {"hub_json_sha256_16": "0123456789abcdef",
                             "trade_log_sha256_16": "fedcba9876543210"},
                "verdict_by_row_id": {}}
    for row_id, rows in LEDGERS_ROWS.items():
        # Import the real mapping instead of restating it, so the fixture can
        # never invent a file name the producer would not have written.
        import sys
        if str(REPO) not in sys.path:
            sys.path.insert(0, str(REPO))
        from tools.hub_ledger_export import safe_name, sha256_16

        out = LEDGERS / (safe_name(row_id) + ".csv")
        body = CSV_HEADER + "\n" + "".join(
            ",".join("" if c is None else str(c) for c in r) + "\n" for r in rows)
        out.write_text(body, encoding="utf-8")
        manifest["row_id"][row_id] = {"file": out.name, "n": len(rows),
                                      "sha256_16": sha256_16(out)}
        manifest["verdict_by_row_id"][row_id] = "MATCH"
    (LEDGERS / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("wrote %s (%d bytes) and %d ledger CSVs under %s"
          % (FIXTURE.relative_to(REPO), FIXTURE.stat().st_size,
             len(LEDGERS_ROWS), LEDGERS.relative_to(REPO)))


if __name__ == "__main__":
    main()
