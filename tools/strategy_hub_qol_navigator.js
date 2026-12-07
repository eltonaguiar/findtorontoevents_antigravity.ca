// tools/strategy_hub_qol_navigator.js — QoL "navigator" sidecar for the Strategy Hub.
//
// Injected verbatim at the NAV JS token inside the page template's existing
// inline <script> (tools/strategy_hub.py:4314, expanded at :4444 by
// _load_qol_navigator_js() at :2794). Never write that token literally here:
// render() expands tokens through chained sequential .replace() calls, so a
// token appearing in this body would be live input to the next substitution
// (guard: tests/test_hub_qol_navigator_sidecar.py). Because it lands INSIDE the hub's own
// IIFE, `rows()` / `show()` / `classFilter` / `updCount()` are already in scope;
// they are reused when present and re-queried only as a fallback, so a missing
// helper can never throw. Sibling precedent: strategy_hub_qol_searchcsv.js.
//
// What this adds, and what it deliberately does NOT:
//   1. a sticky two-level contents widget (panels -> their h2/h3 sections),
//   2. the FULL per-row trade ledger (docs/strategy_hub/ledgers/<id>.csv) inside
//      the existing drilldown row, progressive-enhancement only,
//   3. CSV export covering every key in data-detail (the sibling export covers a
//      15-column subset of the visible cells), plus "copy ledger as CSV",
//   4. a "same text also appears on" marker over the repeated TL;DR boxes,
//   5. explicit REALIZED / UNREALIZED labelling on everything this file renders.
//
// It never edits another agent's content, never re-ranks anything, and never
// claims a result. Paper/backtest only, exactly like the page it decorates.
(function () {
  'use strict';

  var NAV_KEY = 'hubqol.nav.v1';   // open/closed state of the widget
  var TOC_KEY = 'hubqol.toc.v1';   // which panels are expanded into sections

  // ---------------------------------------------------------------- helpers
  function q(sel, root) { try { return (root || document).querySelector(sel); } catch (e) { return null; } }
  function qa(sel, root) { try { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); } catch (e) { return []; } }
  function esc(s) {
    // Numeric character references instead of named entities: identical output,
    // and nothing in this file can be mangled by an HTML-decoding step.
    return String(s === null || s === undefined ? '' : s)
      .replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; });
  }
  // RFC 4180 quoting: always quote, double every inner double-quote.
  function csvCell(v) {
    var s = (v === null || v === undefined) ? '' : (typeof v === 'object' ? JSON.stringify(v) : String(v));
    return '"' + s.replace(/"/g, '""') + '"';
  }
  function lsGet(k) { try { var v = localStorage.getItem(k); return v ? JSON.parse(v) : null; } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { } }

  // The hub's own row accessor, when we are inside its closure (see :4267).
  var _rowsFn = null;
  try { _rowsFn = (typeof rows === 'function') ? rows : null; } catch (e) { _rowsFn = null; }
  function hubRows() {
    var r = null;
    if (_rowsFn) { try { r = _rowsFn(); } catch (e) { r = null; } }
    if (!r || !r.length) r = qa('#hub tbody tr.row');
    return r || [];
  }
  // The page filters by setting inline style.display, same test the sibling
  // searchcsv export uses (:14 of that file).
  function visibleRows() {
    return hubRows().filter(function (r) { return r && r.style && r.style.display !== 'none'; });
  }
  function parseDetail(r) {
    if (!r) return null;
    var raw = null;
    try { raw = r.getAttribute('data-detail'); } catch (e) { return null; }
    if (!raw) return null;
    try { var d = JSON.parse(raw); return (d && typeof d === 'object') ? d : null; } catch (e) { return null; }
  }

  // ---> safe_name:start
  // Verbatim port of safe_name() at tools/hub_ledger_export.py:124. Keep the two
  // in lockstep: the CSV file names under docs/strategy_hub/ledgers/ are produced
  // there, and every fetch below is built here. A drift means a 404 that looks
  // like a missing ledger. Code-point iteration (not UTF-16 units) is deliberate:
  // Python's re.sub / slicing count code points, so non-BMP row_ids map the same.
  function safeName(rowId) {
    var s = Array.from(String(rowId || '')).map(function (ch) {
      return /^[A-Za-z0-9._-]$/.test(ch) ? ch : '_';
    }).join('');
    s = s.replace(/\.+/g, '_');
    s = s.replace(/^[._-]+/, '').replace(/[._-]+$/, '');
    s = Array.from(s).slice(0, 120).join('');
    return s || '_';
  }
  // <--- safe_name:end

  // RFC 4180 reader: the ledgers carry empty cells and quoted commas, so
  // split(',') is not enough.
  function parseCsv(text) {
    var out = [], row = [], field = '', inQ = false, i = 0, c;
    text = String(text || '').replace(/^\uFEFF/, '');
    while (i < text.length) {
      c = text.charAt(i);
      if (inQ) {
        if (c === '"') {
          if (text.charAt(i + 1) === '"') { field += '"'; i += 2; continue; }
          inQ = false; i += 1; continue;
        }
        field += c; i += 1; continue;
      }
      if (c === '"') { inQ = true; i += 1; continue; }
      if (c === ',') { row.push(field); field = ''; i += 1; continue; }
      if (c === '\r') { i += 1; continue; }
      if (c === '\n') { row.push(field); field = ''; out.push(row); row = []; i += 1; continue; }
      field += c; i += 1;
    }
    row.push(field); out.push(row);
    if (out.length && out[out.length - 1].length === 1 && out[out.length - 1][0] === '') out.pop();
    return out;
  }
  function csvToObjects(text) {
    var grid = parseCsv(text);
    if (!grid.length) return [];
    var head = grid[0], rows = [];
    for (var i = 1; i < grid.length; i++) {
      var o = {};
      for (var j = 0; j < head.length; j++) o[head[j]] = grid[i][j] === undefined ? '' : grid[i][j];
      rows.push(o);
    }
    return rows;
  }

  // One line each, taken from the page's own tab labels; used by the contents
  // widget and by the "same text also appears on" marker.
  var PANEL_WHY = {
    'tp-overview': 'the result first: counts, the ladder, per-class performance',
    'tp-library': 'every registered rule with its closed-trade record (realized)',
    'tp-forward': 'rules frozen before the result and how far their clock has run',
    'tp-forward2': 'the open forward pick book (continues the Forward Lab tab)',
    'tp-forward3': 'third forward panel, if the template ever adds one',
    'tp-gates': 'audits of the gates themselves, not of the strategies',
    'tp-audit': 'where every number comes from, and what it cannot say',
    'tp-method': 'ELI5, the status ladder, a glossary of every technical word',
    'tp-livesig': 'confirmed paper fills marked daily — unrealized, mark-to-market'
  };
  function panelLabel(pid) {
    var el = q('#' + pid);
    var h = el ? q('h2', el) : null;
    var t = h ? (h.textContent || '').trim() : '';
    return t ? t.split(/[—&-]/)[0].trim().slice(0, 40) : pid.replace(/^tp-/, '');
  }
  function tabKeyFor(pid) { return pid.replace(/^tp-/, '').replace(/\d+$/, ''); }
  function panels() {
    return qa('div.tp[id]').map(function (el) { return el.id; });
  }
  function slugify(t) {
    return String(t || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40) || 'section';
  }
  // Deterministic ids: the template puts an id on each panel h2 (the tab scroller
  // depends on it) but nowhere else, so section ids are minted here from
  // panel + heading slug + occurrence index. Identical heading order across two
  // regenerations yields identical ids, which is what makes a shared link survive.
  function stampSectionIds() {
    var out = [];
    panels().forEach(function (pid) {
      var panel = q('#' + pid); if (!panel) return;
      var seen = {};
      qa('h2,h3', panel).forEach(function (h) {
        var slug = slugify(h.textContent);
        var idx = seen[slug] = (seen[slug] || 0) + 1;
        if (!h.id) { h.id = 'sec-' + pid + '-' + slug + '-' + idx; h.setAttribute('data-qol-gen', '1'); }
        h.setAttribute('data-qol-anchor', '1');
        h.setAttribute('data-qol-panel', pid);
        out.push(h.id);
      });
    });
    return out;
  }
  function currentPanel() {
    var list = panels();
    for (var i = 0; i < list.length; i++) {
      var el = q('#' + list[i]);
      if (el && !el.hidden && el.style.display !== 'none') return list[i];
    }
    return list[0] || '';
  }
  function activatePanel(pid) {
    // Prefer the page's own tab handler: it owns the panel<->tab map (forward ->
    // ['tp-forward','tp-forward2']), the .on class, localStorage('hubtab') and the
    // hash. Only fall back to toggling `hidden` if that button is absent.
    var key = tabKeyFor(pid);
    var btns = qa('#tabs button[data-t]');
    for (var i = 0; i < btns.length; i++) {
      if (btns[i].getAttribute('data-t') === key) {
        try { btns[i].click(); return true; } catch (e) { break; }
      }
    }
    panels().forEach(function (x) {
      var el = q('#' + x);
      if (el) el.hidden = (tabKeyFor(x) !== key);
    });
    return false;
  }
  function gotoSection(id) {
    var el = null;
    try { el = document.getElementById(id); } catch (e) { el = null; }
    if (!el) return;
    var pid = el.getAttribute('data-qol-panel') || '';
    if (pid) { var p = q('#' + pid); if (p && p.hidden) activatePanel(pid); }
    var go = function () { try { el.scrollIntoView({ block: 'start', behavior: 'smooth' }); } catch (e) { try { el.scrollIntoView(); } catch (e2) { } } };
    if (typeof requestAnimationFrame === 'function') requestAnimationFrame(go); else go();
  }

  // ----------------------------------------------------------------- styles
  function css() {
    if (q('#hubqol-style')) return;
    var s = document.createElement('style');
    s.id = 'hubqol-style';
    s.textContent = [
      '.qol-nav{position:fixed;right:12px;bottom:12px;z-index:9999;width:330px;max-width:calc(100vw - 24px);',
      'background:#0d1117;border:1px solid #30363d;border-radius:8px;box-shadow:0 6px 20px rgba(0,0,0,.5);',
      'font-size:.78rem;color:#c9d1d9;line-height:1.45}',
      '.qol-nav summary,.qol-navhead{display:flex;justify-content:space-between;align-items:center;',
      'padding:7px 10px;background:#161b22;border-radius:8px 8px 0 0;cursor:pointer;font-weight:700;color:#e6edf3}',
      '.qol-nav body,.qol-navbody{padding:6px 8px 8px;max-height:58vh;overflow:auto}',
      '.qol-nav.qol-closed .qol-navbody{display:none}',
      '.qol-nav.qol-closed summary,.qol-nav.qol-closed .qol-navhead{border-radius:8px}',
      '.qol-toc{list-style:none;margin:0;padding:0}',
      '.qol-toc>li{margin:3px 0;border-left:2px solid #21262d;padding-left:6px}',
      '.qol-toc>li.qol-cur{border-left-color:#58a6ff}',
      '.qol-nav button{background:none;border:0;color:#e6edf3;font:inherit;cursor:pointer;text-align:left;padding:1px 2px;border-radius:3px}',
      '.qol-nav button:hover{text-decoration:underline}',
      '.qol-nav button:focus-visible{outline:2px solid #58a6ff;outline-offset:1px}',
      '.qol-why{display:block;color:#8b949e;font-size:.72rem;margin-left:2px}',
      '.qol-sub{list-style:none;margin:2px 0 4px;padding:0 0 0 10px;border-left:1px dashed #30363d}',
      '.qol-sub li{margin:1px 0}',
      '.qol-sub button{color:#58a6ff;font-size:.74rem}',
      '.qol-badge{display:inline-block;border-radius:3px;padding:1px 6px;font-size:.7rem;font-weight:700;',
      'letter-spacing:.04em;margin-right:6px;vertical-align:middle}',
      '.qol-realized{background:#1a2f23;border:1px solid #2ea04366;color:#7ee787}',
      '.qol-unreal{background:#2b2110;border:1px solid #d2992266;color:#e3b341}',
      '.qol-warn{background:#2d1b1a;border:1px solid #f8514966;border-left:3px solid #f85149;border-radius:5px;',
      'padding:6px 9px;margin:7px 0;font-size:.76rem;color:#f0c8c6;line-height:1.5}',
      '.qol-note{color:#8b949e;font-size:.73rem;margin-top:5px;line-height:1.5}',
      '.qol-ledger{margin-top:9px;border-top:1px dashed #30363d;padding-top:8px}',
      '.qol-ledger table.qol-ltab{width:100%;border-collapse:collapse;margin-top:6px;font-size:.72rem}',
      '.qol-ledger table.qol-ltab th,.qol-ledger table.qol-ltab td{border:1px solid #30363d;padding:2px 5px;text-align:left;white-space:nowrap}',
      '.qol-ledger table.qol-ltab th{background:#161b22;cursor:pointer;position:sticky;top:0}',
      '.qol-ledger table.qol-ltab th.qol-sa:after{content:" \\25B2";color:#58a6ff}',
      '.qol-ledger table.qol-ltab th.qol-sd:after{content:" \\25BC";color:#58a6ff}',
      '.qol-lscroll{max-height:340px;overflow:auto;border:1px solid #21262d;border-radius:5px}',
      '.qol-samemark{display:block;color:#d29922;font-size:.72rem;margin-top:4px}',
      '.qol-btn{background:#21262d;border:1px solid #30363d;border-radius:5px;color:#c9d1d9;padding:3px 8px;',
      'font:inherit;cursor:pointer;margin:4px 4px 0 0}',
      '.qol-btn:hover{border-color:#58a6ff;color:#e6edf3}',
      '@media (max-width:820px){.qol-nav{width:240px;font-size:.72rem}}'
    ].join('\n');
    (document.head || document.documentElement).appendChild(s);
  }

  // ------------------------------------------------------- 1. contents widget
  function buildNav() {
    if (q('#hubqol-nav')) return null;
    var ids = panels();
    if (!ids.length) return null;
    var state = lsGet(NAV_KEY);
    var open = state ? !!state.open : true;
    var box = document.createElement('div');
    box.id = 'hubqol-nav';
    box.className = 'qol-nav' + (open ? '' : ' qol-closed');
    box.setAttribute('role', 'navigation');
    box.setAttribute('aria-label', 'Strategy Hub contents');
    var head = document.createElement('button');
    head.type = 'button';
    head.className = 'qol-navhead';
    head.setAttribute('data-qol', 'nav-toggle');
    head.setAttribute('aria-expanded', open ? 'true' : 'false');
    head.setAttribute('aria-controls', 'hubqol-nav-body');
    head.textContent = 'Contents — jump to a panel ' + (open ? '▾' : '▸');
    box.appendChild(head);
    var body = document.createElement('div');
    body.className = 'qol-navbody';
    body.id = 'hubqol-nav-body';
    box.appendChild(body);
    var list = document.createElement('ul');
    list.className = 'qol-toc';
    list.setAttribute('data-qol', 'toc');
    body.appendChild(list);

    var tocState = lsGet(TOC_KEY) || {};
    ids.forEach(function (pid) {
      var li = document.createElement('li');
      li.setAttribute('data-qol-panel', pid);
      var b = document.createElement('button');
      b.type = 'button';
      b.setAttribute('data-qol', 'panel');
      b.setAttribute('data-panel', pid);
      b.textContent = panelLabel(pid);
      li.appendChild(b);
      var why = document.createElement('span');
      why.className = 'qol-why';
      why.setAttribute('data-qol', 'why');
      why.textContent = PANEL_WHY[pid] || (PANEL_WHY[tabKeyFor(pid)] || '');
      li.appendChild(why);
      var sub = document.createElement('ul');
      sub.className = 'qol-sub';
      sub.setAttribute('data-qol', 'sections');
      sub.setAttribute('data-panel', pid);
      li.appendChild(sub);
      list.appendChild(li);
    });

    function paint() {
      var cur = currentPanel();
      qa('.qol-toc>li', box).forEach(function (li) {
        var pid = li.getAttribute('data-qol-panel');
        li.classList.toggle('qol-cur', pid === cur);
        var openPanel = tocState[pid];
        // default: only the visible panel is expanded into its sections
        var expanded = (openPanel === undefined) ? (pid === cur) : !!openPanel;
        var sub = li.querySelector('[data-qol="sections"]');
        if (sub) sub.style.display = expanded ? '' : 'none';
      });
    }

    list.addEventListener('click', function (ev) {
      var t = ev.target;
      if (!t || t.tagName !== 'BUTTON') return;
      var kind = t.getAttribute('data-qol');
      if (kind === 'panel') {
        var pid = t.getAttribute('data-panel');
        // Was this panel already expanded into its sections? Unset means
        // "expanded only while it is the visible panel".
        var wasOpen = (tocState[pid] === undefined) ? (pid === currentPanel()) : !!tocState[pid];
        tocState[pid] = !wasOpen;
        lsSet(TOC_KEY, tocState);
        activatePanel(pid);
        paint();
      } else if (kind === 'sec') {
        gotoSection(t.getAttribute('data-sec'));
      }
    });
    head.addEventListener('click', function () {
      var nowOpen = box.classList.toggle('qol-closed') === false;
      head.setAttribute('aria-expanded', nowOpen ? 'true' : 'false');
      head.textContent = 'Contents — jump to a panel ' + (nowOpen ? '▾' : '▸');
      lsSet(NAV_KEY, { open: nowOpen });
    });

    // Section lists are filled after the heading ids are minted.
    box.__qolPaintSections = function () {
      ids.forEach(function (pid) {
        var panel = q('#' + pid); if (!panel) return;
        var sub = box.querySelector('[data-qol="sections"][data-panel="' + pid + '"]');
        if (!sub) return;
        sub.innerHTML = '';
        qa('h2,h3', panel).forEach(function (h) {
          var li2 = document.createElement('li');
          var b2 = document.createElement('button');
          b2.type = 'button';
          b2.setAttribute('data-qol', 'sec');
          b2.setAttribute('data-sec', h.id);
          b2.textContent = (h.tagName === 'H2' ? '' : '· ') + (h.textContent || '').trim().slice(0, 78);
          li2.appendChild(b2);
          sub.appendChild(li2);
        });
      });
    };
    (document.body || document.documentElement).appendChild(box);
    paint();
    // The tab handler lives in another closure, so watch the panels themselves
    // instead of trying to hook it.
    if (typeof MutationObserver === 'function') {
      var mo = new MutationObserver(paint);
      ids.forEach(function (pid) {
        var el = q('#' + pid);
        if (el) { try { mo.observe(el, { attributes: true, attributeFilter: ['hidden', 'style', 'class'] }); } catch (e) { } }
      });
    }
    window.addEventListener('hashchange', paint);
    return box;
  }

  // ------------------------------------------ 5. realized vs unrealized text
  var REALIZED_BADGE = '<span class="qol-badge qol-realized" data-qol="realized">REALIZED — closed trades</span>';
  var UNREAL_BADGE = '<span class="qol-badge qol-unreal" data-qol="unrealized">UNREALIZED — mark-to-market</span>';
  var REALIZED_FOOT = 'Realized vs unrealized (the hub\'s own convention): every trade-level P/L in a ledger is '
    + 'REALIZED, i.e. a closed position only. net_pct = (exit_px − entry_px) / entry_px × side − cost_bps_rt/10000; '
    + 'gross_pct is the same return BEFORE round-trip cost. Unrealized (open) positions never appear in a ledger — '
    + 'they exist only in Live Signals, marked daily. Timezone convention: daily bars are modelled at 16:00 ET, '
    + 'crypto at UTC, intraday trades keep their exchange-native stamp. Paper/backtest numbers: no orders, no capital.';

  function labelLiveSig() {
    var live = q('#tp-livesig');
    if (!live || q('[data-qol="livesig-note"]', live)) return;
    var d = document.createElement('div');
    d.className = 'qol-warn';
    d.setAttribute('data-qol', 'livesig-note');
    d.innerHTML = UNREAL_BADGE + 'Everything in this panel is an <b>open</b> paper position: the P/L shown is '
      + 'unrealized / mark-to-market against the latest close, not cash. Closed-trade P/L is realized and lives in the '
      + 'library ledgers (click a row in Strategy Library). ' + esc(REALIZED_FOOT);
    live.insertBefore(d, live.firstChild || null);
  }

  // ------------------------------------------------------- 2. full ledgers
  var manifest = null, manifestErr = null, manifestPromise = null;

  function fetchSameOrigin(rel) {
    if (typeof fetch !== 'function') return Promise.reject(new Error('this browser has no fetch()'));
    if (/^file:/i.test(location.protocol)) {
      return Promise.reject(new Error('page opened from file:// — browsers refuse to fetch sidecar files'));
    }
    return fetch(rel, { credentials: 'same-origin', cache: 'no-store' }).then(function (res) {
      if (!res.ok) throw new Error('HTTP ' + res.status + ' for ' + rel);
      return res.text();
    });
  }
  function loadManifest() {
    if (manifestPromise) return manifestPromise;
    manifestPromise = fetchSameOrigin('ledgers/manifest.json').then(function (txt) {
      var m = JSON.parse(txt);
      manifest = m;
      return m;
    }).catch(function (e) {
      manifestErr = String((e && e.message) || e);
      return null;
    });
    return manifestPromise;
  }
  function manifestEntry(rowId) {
    if (!manifest) return null;
    var map = manifest.row_id || manifest.rows || null;
    if (!map) return null;
    var e = map[rowId] || map[safeName(rowId)] || null;
    return (e && typeof e === 'object') ? e : null;
  }
  function snapshotLine() {
    // The page's pinned snapshot, read from the DOM it already prints
    // ("protocol strategy-record/v1 · N strategies · generated <iso>"), plus the
    // ledger manifest's own content pins when they were fetched.
    var metas = qa('.meta').map(function (m) { return (m.textContent || '').trim(); })
      .filter(function (t) { return /generated\s+2\d{3}-/.test(t); });
    var bits = [];
    if (metas.length) bits.push('page snapshot: ' + metas[0].replace(/\s+/g, ' ').slice(0, 160));
    if (manifest && manifest.snapshot) {
      var s = manifest.snapshot;
      if (s.hub_json_sha256_16) bits.push('strategies_hub.json sha256_16 ' + s.hub_json_sha256_16);
      if (s.trade_log_sha256_16) bits.push('trade_log.csv sha256_16 ' + s.trade_log_sha256_16);
    }
    return bits.join(' · ');
  }

  // The 12 columns the reader asked for, plus the two that make an honest table:
  // stamp_kind (how precisely the entry bar is reproducible) and trade_id (which
  // line of the CSV this row is).
  var LCOLS = ['entry_utc', 'entry_et', 'exit_utc', 'exit_et', 'hold_days', 'side', 'symbol',
    'gross_pct', 'net_pct', 'cost_bps_rt', 'exit_reason', 'bracket_ok', 'stamp_kind', 'trade_id'];

  function stampWarnings(rows) {
    var noDates = 0, kinds = {}, unknown = 0;
    rows.forEach(function (r) {
      var eu = String(r.entry_utc || '').trim(), xu = String(r.exit_utc || '').trim();
      if (!eu && !xu) noDates++;
      var k = String(r.stamp_kind || '').trim() || 'blank';
      kinds[k] = (kinds[k] || 0) + 1;
      if (k === 'unknown' || k === 'none') unknown++;
    });
    return { noDates: noDates, kinds: kinds, unknown: unknown };
  }

  function ledgerTable(rows) {
    var html = '<div class="qol-lscroll"><table class="qol-ltab" data-qol="ledger-table"><thead><tr>';
    LCOLS.forEach(function (c) {
      html += '<th data-qol="th" data-col="' + esc(c) + '" title="click to sort">' + esc(c) + '</th>';
    });
    html += '</tr></thead><tbody>';
    rows.forEach(function (r) {
      html += '<tr>';
      LCOLS.forEach(function (c) {
        var v = String(r[c] === undefined ? '' : r[c]);
        var missing = (c === 'entry_utc' || c === 'exit_utc') && !v.trim();
        html += '<td' + (missing ? ' class="qol-miss"' : '') + '>' + esc(v) + '</td>';
      });
      html += '</tr>';
    });
    return html + '</tbody></table></div>';
  }
  function wireSort(box, state) {
    qa('th[data-qol="th"]', box).forEach(function (th) {
      th.addEventListener('click', function () {
        var col = th.getAttribute('data-col');
        state.dir = (state.key === col) ? -state.dir : 1;
        state.key = col;
        qa('th[data-qol="th"]', box).forEach(function (x) { x.classList.remove('qol-sa'); x.classList.remove('qol-sd'); });
        th.classList.add(state.dir > 0 ? 'qol-sa' : 'qol-sd');
        state.rows.sort(function (a, b) {
          var x = a[col], y = b[col];
          var nx = parseFloat(x), ny = parseFloat(y);
          var numOk = String(x || '').trim() !== '' && String(y || '').trim() !== '' && isFinite(nx) && isFinite(ny);
          if (numOk) return (nx - ny) * state.dir;
          x = String(x || '').toLowerCase(); y = String(y || '').toLowerCase();
          return (x < y ? -1 : x > y ? 1 : 0) * state.dir;
        });
        var host = box.querySelector('[data-qol="tablehost"]');
        if (host) host.innerHTML = ledgerTable(state.rows);
        wireSort(box, state);
      });
    });
  }

  function renderLedger(box, rowEl, detail) {
    var rowId = (detail && detail.id) || (rowEl && rowEl.getAttribute && rowEl.getAttribute('data-id')) || '';
    var entry = manifestEntry(rowId);
    var hdr = box.querySelector('[data-qol="ledger-hdr"]');
    var body = box.querySelector('[data-qol="ledger-body"]');
    if (!hdr || !body) return;
    var bits = [];
    var snap = snapshotLine();
    if (snap) bits.push('<div class="qol-note" data-qol="snapshot">' + esc(snap) + '</div>');
    if (rowId) {
      bits.push('<div class="qol-note">row_id <b>' + esc(rowId) + '</b> → ledgers/' + esc(safeName(rowId))
        + '.csv' + (entry ? ' · manifest n=' + esc(entry.n) + ' · sha256_16 <code data-qol="manifest-sha">' + esc(entry.sha256_16) + '</code>' : ' · not listed in manifest.json')
        + ((detail && detail.data_snapshot_sha256) ? ' · row data pin ' + esc(String(detail.data_snapshot_sha256).slice(0, 16)) : '') + '</div>');
    }
    hdr.innerHTML = bits.join('');

    body.innerHTML = '<button type="button" class="qol-btn" data-qol="ledger-load">'
      + 'Load full ledger' + (entry ? ' — all ' + esc(entry.n) + ' closed trades' : '') + '</button>'
      + '<span class="qol-note"> ' + (manifestErr ? 'manifest.json not served (' + esc(manifestErr) + '); the file name is still derived from safe_name().' : '') + '</span>';

    var loadBtn = body.querySelector('[data-qol="ledger-load"]');
    if (loadBtn) loadBtn.addEventListener('click', function () {
      loadBtn.disabled = true;
      loadBtn.textContent = 'loading…';
      var rel = 'ledgers/' + safeName(rowId) + '.csv';
      fetchSameOrigin(rel).then(function (txt) {
        var rows = csvToObjects(txt);
        if (!rows.length) { fallback(box, rowEl, detail, rel, 'the ledger file was served but contained no trade rows'); return; }
        var w = stampWarnings(rows);
        var mismatch = entry && Number(entry.n) !== rows.length;
        var h = '<div>' + REALIZED_BADGE + '<b>' + esc(rowId) + '</b> — every closed trade this row published ('
          + rows.length + ' rows' + (entry ? ', manifest says n=' + esc(entry.n) + ' · sha256_16 <code data-qol="manifest-sha">' + esc(entry.sha256_16) + '</code>' : '')
          + ') · <span class="qol-note">inline drilldown above shows at most 5; this table is the whole ledger, verbatim from the CSV.</span></div>';
        if (mismatch) {
          h += '<div class="qol-warn" data-qol="count-mismatch"><b>n disagrees with the manifest:</b> manifest.json says n='
            + esc(entry.n) + ' but the served CSV has ' + rows.length + ' trade rows. One of the two is stale — do not quote either number until they agree.</div>';
        }
        if (w.unknown || w.noDates) {
          var kinds = Object.keys(w.kinds).map(function (k) { return k + ' ×' + w.kinds[k]; }).join(', ');
          h += '<div class="qol-warn" data-qol="stamp-warn"><b>Stamps are not reproducible for this ledger:</b> '
            + esc(w.unknown) + ' of ' + rows.length + ' trades carry stamp_kind unknown/none, and ' + w.noDates
            + ' carry no entry_utc or exit_utc at all (observed kinds: ' + esc(kinds) + '). With no entry date the entry bar cannot be reproduced, so the clustered t / n_clusters behind this row cannot be re-derived from the ledger. The P/L per trade is still what the submitter recorded — it just cannot be checked against a bar.'
            + '</div>';
        }
        h += '<div data-qol="tablehost">' + ledgerTable(rows) + '</div>';
        h += '<button type="button" class="qol-btn" data-qol="copy-ledger">Copy ledger as CSV (verbatim, ' + rows.length + ' rows)</button>'
          + '<button type="button" class="qol-btn" data-qol="dl-ledger">Download ledger CSV</button>';
        h += '<div class="qol-note" data-qol="foot">' + esc(REALIZED_FOOT) + '</div>';
        body.innerHTML = h;
        var state = { rows: rows, key: '', dir: 1 };
        wireSort(body, state);
        api.lastLedgerCsv = txt;
        api.ledgerRows = rows.length;
        var cp = body.querySelector('[data-qol="copy-ledger"]');
        if (cp) cp.addEventListener('click', function () { copyText(txt, cp); });
        var dl = body.querySelector('[data-qol="dl-ledger"]');
        if (dl) dl.addEventListener('click', function () { downloadText(txt, safeName(rowId) + '_full_ledger.csv'); });
      }).catch(function (e) {
        fallback(box, rowEl, detail, rel, String((e && e.message) || e));
      });
    });
  }

  function fallback(box, rowEl, detail, rel, why) {
    var body = box.querySelector('[data-qol="ledger-body"]');
    if (!body) return;
    var tr = (detail && Array.isArray(detail.last_trades)) ? detail.last_trades : [];
    var h = '<div class="qol-warn" data-qol="ledger-missing"><b>Full ledger not served at this origin.</b> '
      + esc(rel) + ' → ' + esc(why) + '. Nothing is wrong with the row: the complete trade log is committed in git at '
      + 'docs/strategy_hub/ledgers/' + esc(rel.replace(/^ledgers\//, '')) + ' — this page just has no route for that directory yet '
      + '(tools/serve_local.py serves /strategies.html only; tools/deploy_audit_files.py has no ledgers entry). '
      + 'Below is the inline sample the page already carried, which is at most 5 trades — NOT the whole ledger.</div>';
    h += '<div>' + REALIZED_BADGE + '<span class="qol-note">sample only — realized (closed) trades, truncated by the page</span></div>';
    if (tr.length) {
      var rows = tr.map(function (t) {
        var o = {};
        LCOLS.forEach(function (c) { o[c] = (t[c] === undefined || t[c] === null) ? '' : t[c]; });
        return o;
      });
      h += '<div data-qol="tablehost">' + ledgerTable(rows) + '</div>';
      h += '<div class="qol-note" data-qol="foot">' + esc(REALIZED_FOOT) + '</div>';
    } else {
      h += '<div class="qol-note">This row also carries no inline sample trades (data-detail.last_trades is empty), so there is nothing to show here.</div>';
    }
    body.innerHTML = h;
  }

  function decorateDrow(tr) {
    if (!tr || tr.getAttribute('data-qol-ledger')) return;
    tr.setAttribute('data-qol-ledger', '1');
    var rowEl = tr.previousElementSibling;
    var detail = parseDetail(rowEl);
    var host = tr.querySelector('td') || tr;
    var box = document.createElement('div');
    box.className = 'qol-ledger';
    box.setAttribute('data-qol', 'ledger');
    box.innerHTML = '<div data-qol="ledger-hdr"></div><div data-qol="ledger-body"></div>';
    host.appendChild(box);
    loadManifest().then(function () { renderLedger(box, rowEl, detail); });
  }
  function watchDrilldowns() {
    var tb = q('#hub tbody');
    if (!tb) return;
    if (typeof MutationObserver === 'function') {
      new MutationObserver(function (muts) {
        muts.forEach(function (m) {
          Array.prototype.forEach.call(m.addedNodes || [], function (n) {
            if (n && n.nodeType === 1 && n.classList && n.classList.contains('drow')) decorateDrow(n);
          });
        });
      }).observe(tb, { childList: true });
    }
    qa('#hub tbody tr.drow').forEach(decorateDrow);
  }

  // ----------------------------------------------------------- 3. exporting
  function detailCsv() {
    var rows = visibleRows();
    var objs = rows.map(parseDetail);
    var keys = {};
    objs.forEach(function (d) { if (d) Object.keys(d).forEach(function (k) { keys[k] = 1; }); });
    // The attributes the page puts on the <tr> itself are not inside data-detail;
    // include them so an exported row can be traced back to the page.
    ['cls', 'agent', 'status', 'stamp', 'n', 'mean', 't', 'pf', 'rank', 'name'].forEach(function (k) { keys['@' + k] = 1; });
    var cols = Object.keys(keys).sort();
    var lines = [cols.map(csvCell).join(',')];
    rows.forEach(function (r, i) {
      var d = objs[i] || {};
      var attrs = {};
      try { attrs = r.dataset || {}; } catch (e) { attrs = {}; }
      lines.push(cols.map(function (c) {
        if (c.charAt(0) === '@') return csvCell(attrs[c.slice(1)]);
        return csvCell(d[c]);
      }).join(','));
    });
    return lines.join('\n');
  }
  function copyText(txt, btn) {
    var done = function (ok) {
      if (!btn) return;
      btn.textContent = ok ? 'copied ' + txt.length + ' chars' : 'copy blocked — use Download instead';
    };
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(txt).then(function () { done(true); }, function () { done(legacyCopy(txt)); });
        return;
      }
    } catch (e) { }
    done(legacyCopy(txt));
  }
  function legacyCopy(txt) {
    try {
      var ta = document.createElement('textarea');
      ta.value = txt;
      ta.setAttribute('readonly', 'readonly');
      ta.style.position = 'fixed';
      ta.style.left = '-9999px';
      (document.body || document.documentElement).appendChild(ta);
      ta.select();
      var ok = document.execCommand ? document.execCommand('select') && document.execCommand('copy') : false;
      ta.remove();
      return !!ok;
    } catch (e) { return false; }
  }
  function downloadText(txt, name) {
    try {
      var blob = new Blob([txt], { type: 'text/csv;charset=utf-8;' });
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = name;
      document.body.appendChild(a);
      a.click();
      a.remove();
    } catch (e) { }
  }
  function stamp() {
    var d = new Date(), p = function (n) { return String(n).padStart(2, '0'); };
    return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + '_' + p(d.getHours()) + p(d.getMinutes());
  }
  function addExportButtons() {
    var bar = q('#hubtoolbar') || (function () {
      var t = q('#hub');
      if (!t || !t.parentNode) return null;
      var d = document.createElement('div');
      d.id = 'hubqol-toolbar';
      t.parentNode.insertBefore(d, t);
      return d;
    })();
    if (!bar || q('[data-qol="export-all"]')) return;
    var mk = function (label, key) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'qol-btn';
      b.setAttribute('data-qol', key);
      b.textContent = label;
      bar.appendChild(b);
      return b;
    };
    var all = mk('CSV — every data-detail key (filtered rows)', 'export-all');
    all.title = 'One column per key in data-detail (all of them), plus the row attributes, RFC 4180 quoted, for the rows currently visible after filters.';
    all.addEventListener('click', function () {
      var csv = detailCsv();
      api.lastDetailCsv = csv;
      api.lastDetailCols = csv.split('\n')[0].split(',').length;
      downloadText(csv, 'strategies_hub_detail_all_' + stamp() + '.csv');
    });
    var cpy = mk('Copy that CSV', 'export-copy');
    cpy.addEventListener('click', function () {
      var csv = detailCsv();
      api.lastDetailCsv = csv;
      copyText(csv, cpy);
    });
  }

  // ------------------------------------------------------------ 4. TL;DR dupes
  function markDuplicateTldrs() {
    var boxes = qa('.tldr');
    var groups = {};
    boxes.forEach(function (el) {
      var txt = (el.textContent || '').replace(/\s+/g, ' ').trim();
      if (txt.length < 40) return;
      (groups[txt] = groups[txt] || []).push(el);
    });
    Object.keys(groups).forEach(function (txt) {
      var list = groups[txt];
      if (list.length < 2) return;
      var where = function (el) {
        var p = null;
        try { p = el.closest ? el.closest('div.tp[id]') : null; } catch (e) { p = null; }
        return p ? panelLabel(p.id) : 'shared header';
      };
      list.forEach(function (el) {
        if (el.querySelector('[data-qol="dupe"]')) return;
        var others = [];
        list.forEach(function (o) {
          if (o === el) return;
          var w = where(o);
          if (others.indexOf(w) === -1) others.push(w);
        });
        var s = document.createElement('span');
        s.className = 'qol-samemark';
        s.setAttribute('data-qol', 'dupe');
        s.textContent = '⚠ same text also appears on: ' + others.join(', ')
          + ' — ' + list.length + ' copies of this claim across the page; it is one claim, not '
          + list.length + '. Nothing has been removed or reworded.';
        el.appendChild(s);
      });
    });
  }

  // -------------------------------------------------------------- bootstrap
  var api = (window.hubQol = window.hubQol || {});
  api.nav = {
    version: '2026-12-05.1',
    safeName: safeName,
    panels: panels,
    sectionIds: function () { return qa('h2[data-qol-anchor],h3[data-qol-anchor]').map(function (h) { return h.id; }); },
    detailCsv: detailCsv,
    lastDetailCsv: '',
    lastLedgerCsv: '',
    ledgerRows: 0
  };

  function boot() {
    css();
    var box = buildNav();
    if (box && box.__qolPaintSections) box.__qolPaintSections();
    stampSectionIds();
    addExportButtons();
    watchDrilldowns();
    markDuplicateTldrs();
    labelLiveSig();
    if (typeof MutationObserver === 'function') {
      // Panels/TL;DR boxes are regenerated by other agents; re-mark on change,
      // cheaply, and only what is missing.
      var pending = 0;
      var mo = new MutationObserver(function () {
        if (pending) return;
        pending = 1;
        setTimeout(function () {
          pending = 0;
          stampSectionIds();
          if (box && box.__qolPaintSections) box.__qolPaintSections();
          markDuplicateTldrs();
          labelLiveSig();
          if (box) { /* keep the section lists in sync with the new headings */ }
        }, 400);
      });
      try { mo.observe(document.body, { childList: true, subtree: true }); } catch (e) { }
    }
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
