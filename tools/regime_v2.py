#!/usr/bin/env python3
"""
Fix 6 v2 (Cycle 6 v2): replace the self-referential bull/bear split (top/bottom
half by each row's own net_pct, which by construction always shows the 'bull'
half doing better) with a genuine MARKET-regime classification:

  trend regime  : proxy close > 200-day SMA -> bull, else bear
  vol regime    : 20-day rolling annualised vol vs its trailing 252d average
                  (min 60 obs) -> high / low

giving four cells: bull_low, bull_high, bear_low, bear_high.

Proxy per asset class (same convention as the hub's buy-and-hold baselines):
  CRYPTO/MEMECOIN -> BTC_USD, COMMODITY -> GLD, everything else -> SPY
  (data/cache/buyhold/*_1d.csv; labels only exist where the proxy history +
   full 200-day SMA + vol window exist — earlier trades are reported as
   unlabeled, never guessed.)

Patch contents in docs/strategy_hub/strategies.html:
  1. Library tab: old median-split Fix 6 block replaced with a market-regime
     subsection (per-row trend/vol splits, spreads, 4-cell mix, best cell).
  2. Header: duplicate Fix 6 block that a previous buggy injection left next
     to the <h1> is removed.
  3. The empty broken <div class="fresh"...><b></div> leftover is removed.
  4. Top-10 rows' data-detail JSON gains a regime_v2 object and the drilldown
     panel JS renders it (replacing the hardcoded 'regime bull mean: —' lines).

Run: python tools/regime_v2.py   (from the repo root)
"""

import bisect
import csv
import html as html_mod
import json
import math
import re
import sys
from datetime import datetime, timezone

HUB = 'docs/strategy_hub/strategies.html'
TRADELOG = 'docs/strategy_hub/trade_log.csv'
CACHE = {
    'SPY': 'data/cache/buyhold/SPY_1d.csv',
    'BTC': 'data/cache/buyhold/BTC_USD_1d.csv',
    'GLD': 'data/cache/buyhold/GLD_1d.csv',
}
CLS_PROXY = {
    'CRYPTO': 'BTC', 'MEMECOIN': 'BTC', 'MEME': 'BTC',
    'COMMODITY': 'GLD',
}
SMA_N = 200
VOL_N = 20
VOL_REF = 252
VOL_REF_MIN = 60


def load_proxy(path):
    dates, closes = [], []
    with open(path, newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            d = (row.get('Date') or '').strip()[:10]
            c = row.get('close')
            if d and c:
                try:
                    dates.append(d)
                    closes.append(float(c))
                except ValueError:
                    continue
    return dates, closes


def sma_at(closes, i, n=SMA_N):
    if i + 1 < n:
        return None
    s = 0.0
    for j in range(i - n + 1, i + 1):
        s += closes[j]
    return s / n


def rolling_vol(closes, i, n=VOL_N):
    """Sample std of the last n daily returns, annualised, in percent."""
    if i < n:
        return None
    rets = []
    for j in range(i - n + 1, i + 1):
        rets.append(closes[j] / closes[j - 1] - 1.0)
    m = sum(rets) / len(rets)
    var = sum((r - m) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var) * math.sqrt(252) * 100.0


def proxy_regime(path):
    """Return (dates, labels) where labels[i] = (trend, volreg) or None."""
    dates, closes = load_proxy(path)
    n = len(closes)
    vol20: list = [None] * n
    for i in range(n):
        vol20[i] = rolling_vol(closes, i)
    labels = []
    first_labeled = None
    for i in range(n):
        trend = None
        s = sma_at(closes, i)
        if s is not None:
            trend = 'bull' if closes[i] > s else 'bear'
        v = vol20[i]
        volreg = None
        if v is not None:
            ref = [vol20[j] for j in range(max(0, i - VOL_REF + 1), i + 1)
                   if vol20[j] is not None]
            if len(ref) >= VOL_REF_MIN:
                ratio = v / (sum(ref) / len(ref))
                volreg = 'high' if ratio > 1.0 else 'low'
        lab = (trend, volreg) if (trend and volreg) else None
        if lab and first_labeled is None:
            first_labeled = dates[i]
        labels.append(lab)
    return dates, labels, first_labeled


def classify(dates, labels, trade_date):
    """Last proxy bar on/before trade_date; returns (trend, volreg) or None."""
    i = bisect.bisect_right(dates, trade_date) - 1
    if i < 0:
        return None
    return labels[i]


def tstat(vals):
    if len(vals) < 3:
        return None
    m = sum(vals) / len(vals)
    var = sum((x - m) ** 2 for x in vals) / (len(vals) - 1)
    if var <= 0:
        return None
    return m / (math.sqrt(var / len(vals)))


def mean(vals):
    return sum(vals) / len(vals) if vals else None


def pick_proxy(cls):
    return CLS_PROXY.get((cls or '').upper(), 'SPY')


def main():
    with open(HUB, encoding='utf-8') as f:
        content = f.read()

    # ---- top 10 CANDIDATE rows by data-t -----------------------------------
    rows = []
    for m in re.finditer(r"<tr class='row'([^>]*)>", content):
        attrs = m.group(1)
        if "data-status='CANDIDATE'" not in attrs:
            continue
        nm = re.search(r"data-name='([^']*)'", attrs)
        tv = re.search(r"data-t='([^']*)'", attrs)
        cl = re.search(r"data-cls='([^']*)'", attrs)
        if not (nm and tv):
            continue
        try:
            tval = float(tv.group(1))
        except ValueError:
            continue
        rows.append({'name': nm.group(1), 't': tval,
                     'cls': cl.group(1) if cl else '', 'start': m.start()})
    rows.sort(key=lambda r: r['t'], reverse=True)
    top10 = rows[:10]
    top10_names = [r['name'] for r in top10]
    print('Top 10 CANDIDATE rows by t:')
    for r in top10:
        print(f"  t={r['t']:.2f} {r['cls']:10s} {r['name']}")

    # ---- proxy regimes ------------------------------------------------------
    print('\nLoading proxy bars...')
    regimes = {}
    for name, path in CACHE.items():
        dates, labels, first = proxy_regime(path)
        regimes[name] = (dates, labels)
        print(f"  {name}: {dates[0]}..{dates[-1]} ({len(dates)} bars), "
              f"first labeled {first}")

    # ---- dated trades from trade_log.csv ------------------------------------
    trades = {nm: [] for nm in top10_names}
    with open(TRADELOG, newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            nm = row['row']
            if nm not in trades:
                continue
            d = (row.get('entry_utc') or '').strip()[:10]
            if not d or not d[0].isdigit():
                continue
            try:
                net = float(row['net_pct'])
            except (ValueError, KeyError):
                continue
            trades[nm].append((d, net))

    # ---- per-row regime stats ----------------------------------------------
    stats = {}
    for r in top10:
        nm = r['name']
        proxy = pick_proxy(r['cls'])
        dates, labels = regimes[proxy]
        dated = trades[nm]
        cells = {'bull_low': [], 'bull_high': [], 'bear_low': [], 'bear_high': []}
        bull, bear, lo, hi = [], [], [], []
        unlabeled = 0
        for d, net in dated:
            lab = classify(dates, labels, d)
            if not lab:
                unlabeled += 1
                continue
            tr, vr = lab
            cells[f'{tr}_{vr}'].append(net)
            (bull if tr == 'bull' else bear).append(net)
            (hi if vr == 'high' else lo).append(net)

        def blk(vals):
            if not vals:
                return {'n': 0, 'mean_pct': None, 't': None}
            m = mean(vals)
            t = tstat(vals)
            if t is not None and len(vals) < 10:
                t = None  # t on <10 trades is not meaningful
            return {'n': len(vals),
                    'mean_pct': round(m, 3) if m is not None else None,
                    't': round(t, 2) if t is not None else None}

        s = {
            'proxy': proxy,
            'n_dated': len(dated),
            'n_labeled': len(dated) - unlabeled,
            'n_unlabeled': unlabeled,
            'bull': blk(bull), 'bear': blk(bear),
            'low': blk(lo), 'hi': blk(hi),
            'cells': {k: blk(v) for k, v in cells.items()},
        }
        valid = {k: v for k, v in s['cells'].items() if v['n'] >= 5}
        if valid:
            s['best_cell'] = max(valid, key=lambda k: valid[k]['mean_pct'])
            s['worst_cell'] = min(valid, key=lambda k: valid[k]['mean_pct'])
        else:
            s['best_cell'] = s['worst_cell'] = None
        stats[nm] = s

    # ---- HTML: build new library subsection ---------------------------------
    gen = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    f3 = lambda v: '—' if v is None else f'{v:.3f}'
    f2 = lambda v: '—' if v is None else f'{v:+.2f}'
    trs = []
    for r in top10:
        s = stats[r['name']]
        if s['n_dated'] == 0:
            trs.append(
                f"<tr><td>{html_mod.escape(r['name'])}</td>"
                f"<td>{s['proxy']}</td>"
                f"<td class='num'>0</td>"
                f"<td colspan='13' class='meta'>no per-trade ledger in "
                f"trade_log.csv — cannot be regime-scored (evidence: NOT "
                f"TRACKABLE)</td></tr>")
            continue
        b, e = s['bull'], s['bear']
        lo, hi = s['low'], s['hi']
        spread_tb = (b['mean_pct'] - e['mean_pct']) if (b['mean_pct'] is not None and e['mean_pct'] is not None) else None
        spread_v = (hi['mean_pct'] - lo['mean_pct']) if (hi['mean_pct'] is not None and lo['mean_pct'] is not None) else None
        c = s['cells']
        mix = ' · '.join(f'{k} {v["n"]}' for k, v in c.items())
        bc = s['best_cell']
        bcell = (f"{bc} <span class='meta'>({f3(c[bc]['mean_pct'])}%, n={c[bc]['n']})</span>"
                 if bc else '—')
        unl = (f" <span class='meta'>({s['n_unlabeled']} unlabeled)</span>"
               if s['n_unlabeled'] else '')
        trs.append(
            f"<tr><td>{html_mod.escape(r['name'])}</td>"
            f"<td title='regime proxy for class {html_mod.escape(r['cls'])}'>{s['proxy']}</td>"
            f"<td class='num' title='dated trades in trade_log.csv'>{s['n_dated']}{unl}</td>"
            f"<td class='num'>{b['n']}</td><td class='num'>{f3(b['mean_pct'])}</td><td class='num'>{f2(b['t'])}</td>"
            f"<td class='num'>{e['n']}</td><td class='num'>{f3(e['mean_pct'])}</td><td class='num'>{f2(e['t'])}</td>"
            f"<td class='num' title='bull mean - bear mean'>{f2(spread_tb)}</td>"
            f"<td class='num'>{lo['n']}</td><td class='num'>{f3(lo['mean_pct'])}</td>"
            f"<td class='num'>{hi['n']}</td><td class='num'>{f3(hi['mean_pct'])}</td>"
            f"<td class='num' title='high-vol mean - low-vol mean'>{f2(spread_v)}</td>"
            f"<td class='meta' style='white-space:nowrap'>{mix}</td>"
            f"<td title='4-cell with the best mean (n&ge;5)'>{bcell}</td></tr>")

    firsts = {k: None for k in ('SPY', 'BTC', 'GLD')}
    for k in firsts:
        dates, labels = regimes[k]
        firsts[k] = next(d for d, l in zip(dates, labels) if l)
    sub = f"""<div class="fresh" style="margin-top:14px"><b>Regime-filtered metrics (Fix 6 v2)</b> — top 10 CANDIDATE rows by t, scored by <i>market regime at entry</i>: trend = proxy close vs its 200-day SMA (bull/bear); vol = 20-day rolling annualised vol vs its trailing 252-day average (low/high).<table class="lbtab">
<tr><th>strategy</th><th>proxy</th><th>n dated</th><th>bull n</th><th>bull mean %</th><th>bull t</th><th>bear n</th><th>bear mean %</th><th>bear t</th><th>bull−bear</th><th>lo-vol n</th><th>lo-vol mean %</th><th>hi-vol n</th><th>hi-vol mean %</th><th>hi−lo</th><th>4-cell mix (n)</th><th>best 4-cell</th></tr>
{chr(10).join(trs)}
</table>
<div class="meta" style="margin-top:6px">4-cell mix: bull_low / bull_high / bear_low / bear_high = (trend, vol) cell the entry date fell in; 'best 4-cell' needs n&ge;5. 'n dated' is the per-trade ledger in trade_log.csv; unlabeled trades pre-date the proxy's first labelable bar (SPY {firsts['SPY']}, BTC {firsts['BTC']}, GLD {firsts['GLD']}) and are excluded from regime columns, never from n. Proxy per class (same convention as the class baselines): CRYPTO/MEMECOIN&rarr;BTC, COMMODITY&rarr;GLD, everything else&rarr;SPY — for non-US classes SPY/BTC is a broad-market proxy, not the row's own asset. This replaces the Fix 6 v1 table, which split each row by its <i>own</i> net_pct median (self-referential: the 'bull' half is better by construction). Click a row in the library for its per-row regime drilldown. Generated {gen} by tools/regime_v2.py.</div></div>"""

    # ---- locate & replace/remove old blocks ---------------------------------
    marker = ('<div class="fresh" style="margin-top:14px">'
              '<b>Regime-filtered metrics (Fix 6)</b>')

    def balanced_end(text, start):
        """Index just past the </div> matching the <div at `start`."""
        depth = 0
        i = start
        for m in re.finditer(r'<div\b|</div>', text[i:]):
            if m.group(0).startswith('<div'):
                depth += 1
            else:
                depth -= 1
                if depth == 0:
                    return i + m.end()
        raise ValueError('unbalanced divs from ' + str(start))

    blocks = [(m.start(), balanced_end(content, m.start()))
              for m in re.finditer(re.escape(marker), content)]
    print(f'\nOld Fix 6 blocks found: {len(blocks)}')
    assert len(blocks) == 2, 'expected exactly 2 old Fix 6 blocks'

    # the one inside tp-library gets replaced; the header one is removed
    lib_start = content.find('id="tp-library"')
    to_replace, to_remove = [], []
    for (s, e) in blocks:
        (to_replace if s > lib_start else to_remove).append((s, e))
    assert to_replace and to_remove, 'expected one block per location'

    # apply edits back-to-front so offsets stay valid
    edits = []
    rs, re_ = to_replace[0]
    edits.append((rs, re_, sub))
    for s, e in sorted(to_remove, reverse=True):
        edits.append((s, e, ''))

    # broken empty leftover div (line between status pills and old block)
    broken = '<div class="fresh" style="margin-top:14px"><b></div>'
    bi = content.find(broken)
    if bi >= 0:
        edits.append((bi, bi + len(broken), ''))

    edits.sort(key=lambda x: x[0], reverse=True)
    for s, e, repl in edits:
        content = content[:s] + repl + content[e:]

    # ---- inject regime_v2 into data-detail JSON of the 10 rows --------------
    attr_re = re.compile(r"data-detail='((?:[^']|&#x27;)*)'")
    injected = 0
    for r in top10:
        s = stats[r['name']]
        if s['n_dated'] == 0:
            continue
        tag_m = re.search(
            r"<tr class='row'[^>]*data-name='" + re.escape(r['name']) + r"'[^>]*>",
            content)
        if not tag_m:
            print(f'  WARN: row tag not found for {r["name"]}', file=sys.stderr)
            continue
        tag = tag_m.group(0)
        am = attr_re.search(tag)
        if not am:
            continue
        detail = json.loads(html_mod.unescape(am.group(1)))
        detail['regime_v2'] = s
        new_attr = "data-detail='" + html_mod.escape(
            json.dumps(detail, ensure_ascii=False), quote=True) + "'"
        new_tag = tag[:am.start()] + new_attr + tag[am.end():]
        content = content[:tag_m.start()] + new_tag + content[tag_m.end():]
        injected += 1
    print(f'regime_v2 injected into {injected} data-detail attributes')

    # ---- patch drilldown panel JS --------------------------------------------
    old_js = """      h+='<div>regime bull mean: —</div>';
      h+='<div>regime bear mean: —</div>';
"""
    assert old_js in content, 'hardcoded regime JS lines not found'
    content = content.replace(old_js, '', 1)

    fn_js = """
  // --- Fix 6 v2: market-regime drilldown (trend x rolling vol at entry) ---
  function regimeBlock(d){
    const rv=d.regime_v2;
    if(!rv||!rv.n_labeled) return '';
    const f3=v=>v==null?'—':v.toFixed(3);
    const f2=v=>v==null?'—':(v>0?'+':'')+v.toFixed(2);
    const cell=(lab,b)=>'<tr><td>'+lab+'</td><td>'+b.n+'</td><td>'+f3(b.mean_pct)+'</td><td>'+f2(b.t)+'</td></tr>';
    let h='<div style="margin-top:10px"><b>Regime-filtered metrics (Fix 6 v2)</b> — market regime at entry, proxy '+esc(rv.proxy)+' (trend: close vs 200d SMA; vol: 20d rolling ann. vol vs 252d avg)';
    h+='<div>n: '+rv.n_labeled+' labeled / '+rv.n_dated+' dated'+(rv.n_unlabeled?' — '+rv.n_unlabeled+' unlabeled (before proxy history)':'')+'</div>';
    h+='<table class="dtab"><tr><th>regime</th><th>n</th><th>mean %</th><th>t</th></tr>';
    h+=cell('bull (close &gt; 200d SMA)',rv.bull);
    h+=cell('bear (close &lt; 200d SMA)',rv.bear);
    h+=cell('low-vol (20d vol &le; 252d avg)',rv.low);
    h+=cell('high-vol (20d vol &gt; 252d avg)',rv.hi);
    h+='</table><div class="meta">4-cell: ';
    for(const k of ['bull_low','bull_high','bear_low','bear_high']){
      const c=rv.cells[k];
      h+=k+' n='+c.n+(c.mean_pct!=null?' '+f3(c.mean_pct)+'%':'')+' · ';
    }
    if(rv.best_cell) h+='best: '+rv.best_cell+' · worst: '+rv.worst_cell;
    h+='</div></div>';
    return h;
  }
"""
    panel_m = re.search(r'  function panel\(d\)\{', content)
    assert panel_m, 'panel() function not found'
    content = content[:panel_m.start()] + fn_js.lstrip('\n') + '\n' + content[panel_m.start():]

    anchor = "    if(d.falsifier_state){h+=k('falsifier',d.falsifier_state);}"
    assert anchor in content, 'falsifier_state anchor not found'
    content = content.replace(anchor, "    h+=regimeBlock(d);\n" + anchor, 1)

    # ---- incidental repair: stray '</argument>' token that broke the whole
    # drilldown script block in a previous cycle (pre-existing breakage) ----
    if '</argument>' in content:
        n = content.count('</argument>')
        content = content.replace('</argument>', '', n)
        print(f'repaired {n} stray </argument> token(s) in inline JS')

    # ---- write & verify -------------------------------------------------------
    with open(HUB, 'w', encoding='utf-8') as f:
        f.write(content)

    v = open(HUB, encoding='utf-8').read()
    assert marker not in v, 'old Fix 6 block still present'
    assert 'Regime-filtered metrics (Fix 6 v2)' in v
    assert 'regimeBlock(d)' in v and 'regime bull mean' not in v
    assert '<b></div>' not in v
    ok = 0
    for am in attr_re.finditer(v):
        unesc = html_mod.unescape(am.group(1))
        if '"regime_v2"' in unesc:
            json.loads(unesc)  # must parse
            ok += 1
    assert ok == injected, f'parsed regime_v2 attrs {ok} != injected {injected}'
    assert v.count('<div') == v.count('</div>'), 'div balance broken'
    assert '</argument>' not in v, 'stray </argument> token still present'
    assert v.rstrip().endswith('</html>')
    print(f'\nVerified: v2 subsection present, {injected} drilldown attrs '
          f'parse, divs balanced ({v.count("<div")}), old blocks gone.')


if __name__ == '__main__':
    main()
