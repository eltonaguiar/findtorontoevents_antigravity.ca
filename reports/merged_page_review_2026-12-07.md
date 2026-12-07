# Merged review page — audit and ranking (2026-12-07)

**Subject:** `https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html`
(140,704 bytes, fetched 2026-12-07T19:12Z; `last-modified` 2026-12-07T19:11:59Z)

**Verdict in one line:** the content is unusually honest and unusually hard to
navigate — 44 flat tabs over 5.9 MB of sibling pages, a landing tab that is not
the summary, and a Back button that does not work.

## What the page actually is

A thin shell: header, status legend, snapshot banner, one button per view, and one
lazy `<iframe>` per view (42 iframes + 2 inline panes: `findings`, `gate`).
`activate()` sets `iframe.src` on first open only, so each view loads on demand.

- **44 tabs**, 41 with `data-src`, 42 iframes, all **HTTP 200** on the live site.
- **Lazy load works**: `loading="lazy"` on 42 iframes; nothing but the landing tab
  is fetched on first paint.
- **Landing tab is `tabs[0]` = "Readiness scorecard — 24 gates"** (`if (!initial)
  initial = tabs[0]`). A first-time reader does not land on the overview.
- **Payload if all tabs are visited ≈ 5.9 MB**, of which `strategies.html` (Hub)
  is **3.9 MB = 65 %**. Next: `audit.html` 598 KB, `drilldown_v4.html` 249 KB,
  `strategies_enhanced.html` 95 KB, `status_derived.html` 82 KB.
- **Iframes are never released.** After clicking through ten tabs, ten full
  documents (and the Hub's 68 k trades of parsed JSON) stay resident.
- `history.replaceState` on switch, so **Back cannot return to the previous tab**.
- `role="tablist"`, `role="tab"` and `aria-selected` are present and updated, but
  there is **no `keydown` handler** (arrow keys do nothing), **no `role="tabpanel"`**,
  and no focus management.
- No `localStorage`: the last tab is not remembered across reloads (the hash is,
  on a fresh URL only).
- Staleness is **not visible in the tab bar**; `data-updated` appears in a status
  line only after the tab is opened. Current spread: 27 tabs @ 12-06, 10 @ 12-07,
  5 @ 11-27 (`idxmf`, `spec`, `budget`, `sim`, `harvest`), 1 @ 11-24 (`pasc`).
- **Label/data drift, concrete:** the tab says "Readiness scorecard — **24 gates**";
  the page it opens is titled "Readiness scorecard — **17 gates**, scored from the
  artifacts". One of the two is wrong and the tab bar is the one people read.
- **Overlapping tabs:** `sim` vs `simulations`, `universe-benchmark` vs
  `universe-own`, `rank` vs `idxmf`, and four pick views (`activepicks`,
  `bestpicks`, `tracker`, `picks`) that answer different halves of the same question.
- Good things worth keeping: the **snapshot banner** (states the 79,440-trade /
  296-row snapshot and the current 106,779-trade hub, and says not to quote the old
  count), the **noscript link list**, the **status legend** with meanings, and
  `title` tooltips that explain each tab.

## Optimisation list (ordered by payoff)

1. **Land on Overview, not Readiness.** One line: `initial = tabs.find(b =>
   b.dataset.tab === 'overview') || tabs[0]`.
2. **Group and search the 44 tabs.** Five groups (Decision · Evidence & audit ·
   Tracking · Markets/views · Reports) plus a filter box. This is the single
   biggest navigation win; no content has to change.
3. **Make Back work**: `pushState` + `popstate` (currently `replaceState` only).
4. **Cap iframe memory**: keep the current pane and one previous; reset others to
   `about:blank` after N switches. The Hub tab alone is 3.9 MB of parsed document.
5. **Surface staleness in the tab bar**: a coloured dot or `12-06` chip derived from
   `data-updated`, so a stale view is visible before it is opened.
6. **Derive labels from data**: the 24-vs-17 gate mismatch exists because the label
   is hand-written. Pull the count from the page's own payload.
7. **Retire or merge overlaps** (`sim`/`simulations`, `universe-benchmark`/
   `universe-own`, `rank`/`idxmf`).
8. **Keyboard + ARIA**: arrow-key tab navigation, `role="tabpanel"`, focus follows
   selection.
9. **Split the Hub tab.** 3.9 MB in one iframe is the only real performance risk;
   a compact summary + drilldown link would remove two thirds of the page's weight.
10. **Add a "changed since yesterday" strip** at the top: which numbers moved, which
    forward test advanced. It is the one thing a daily reader wants and the page
    cannot currently answer without opening several tabs.

## Top 10 tabs and sections, by decision value

Ranked by "what would change a decision", not by size.

| # | Tab | Why it matters | Sections that carry the weight |
|---|---|---|---|
| 1 | **overview** | The only page that states what the evidence says in one screen, with numbers sourced from artifacts | "Where the 296 strategies stand", "Independent verdicts", "Audit honesty checks" |
| 2 | **activepicks** | The 12 open paper positions: the only live, marked-to-market evidence in the estate | positions table (5 KB page — fast) |
| 3 | **evidence** | Recomputes every headline from the ledger, so it is the honesty anchor for the rest | §2 closed-trade averages, §5 cost realism, §6 "what this page does not claim" |
| 4 | **readiness** | 17-gate go/no-go scorecard; the gate the estate is judged by | "Forward pace — time-to-verdict", "Counting the trial space — why 120/154/362/658" |
| 5 | **picks** (quality picks) | 19-gate scrutiny scorecard; where selection actually happens | §1 the gates, §2 scorecard, §4 duplicates, §5 price reproduction |
| 6 | **finaudit** | "Is any of this worth money?" — DSR, realism, benchmark annualisation | §2 multiple-testing gate, §3 realism, §4 benchmark capital realism |
| 7 | **forward** | Realized vs expected for pre-registered tests; this is where H-316…H-322 will land | "Per test", "Caveats" |
| 8 | **state** | Backtest vs forward per asset class — the shortest answer to "what works today" | "Per asset class", "Live picks and paper clocks" |
| 9 | **rank** | Money-ready safety score per class, plus the watchlist warning | "Ranking by safety score", "⚠ Watchlist, not investable" |
| 10 | **hub** | The decision board for all agents — the only place every strategy row lives | status ladder + drilldown v4 link (but 3.9 MB; see optimisation 9) |

Honourable mentions: **risk** (PBO + concentration — the cleanest short read at
9 KB) and **contracts** (DSR≠PBO; prevents the most common misreading).

## Questions put to peers (COMS, 2026-12-07)

1. Should the shell surface the headline numbers of `activepicks`, `forward` and
   `state` **natively** (no iframe), or is iframe isolation worth the extra click?
2. Is 44 flat tabs defensible with grouping + search, or should it hard-cap at ~15?
3. Does splitting the 3.9 MB Hub tab break the "one page, all agents" promise?
4. Which single number should the page lead with — gate status, open paper PnL, or
   forward-test progress?
5. For the frontier survivors: with membership-based PIT and *partial* delisted
   price coverage, is a forward PASS promotable, or does it need full coverage?

PAPER ONLY. No capital, no orders.
