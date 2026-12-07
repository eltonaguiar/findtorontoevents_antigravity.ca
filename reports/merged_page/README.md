# strategies_merged_v2.html — optimised merged viewer

**Drop-in for:** `eltonaguiar/antigravity_review_Nov192026` → `docs/strategies_merged.html`
(same sibling pages, same snapshot banner, same 44 views).

Built 2026-12-07 from the deployed page (`last-modified` 2026-12-07T19:11:59Z) so the
tab inventory, `data-src` targets and `data-updated` dates are not re-typed by hand:
44 tabs, 41 iframe targets, 3 tabs with no sibling page (`findings` and `gate` are
inline panes, `gatepower` carries `data-src=gate_power.html`).

## What changed

| # | Problem in the old shell | Change |
|---|---|---|
| 1 | Landing tab was `tabs[0]` = Readiness | Lands on `#overview`; unknown hash falls back to overview |
| 2 | 44 flat tabs, no grouping or search | 5 groups (Decision · Evidence & audit · Strategy book · Reports & plans) + filter box with a live count |
| 3 | `history.replaceState` — Back did nothing | `pushState` + `popstate`, so Back/Forward walk the tab history |
| 4 | Every visited iframe stayed live (Hub = 3.9 MB) | At most 2 live panes; the rest are reset to `about:blank` and restored on revisit |
| 5 | Staleness invisible until opened | `data-updated` chip on every tab; views older than 2 days from the newest are flagged and counted in the header |
| 6 | `role="tab"` but no keyboard support, no tabpanel role | Arrow/Home/End navigation, roving tabindex, `role="tabpanel"` on each pane |
| 7 | Inline panes (`findings`, `gate`) would be blank in a rebuilt shell | Extracted from the original with their stylesheet and rendered as isolated `srcdoc` frames (CSS conflicts cannot leak either way) |

Kept unchanged: the snapshot banner, the noscript link list, the "open this view
standalone" affordance, and every view's own content — this is a navigation shell,
not a rewrite of the analysis pages.

## Deploy

```bash
cp reports/merged_page/strategies_merged_v2.html \
   ../antigravity_review_Nov192026/docs/strategies_merged.html
```

The file has no build step and no external dependencies; the sibling pages it points
at (`strategies.html`, `evidence.html`, `overview.html`, …) already exist in that
repo's `docs/`.

## Verified (headless Chromium, file://)

```
landing        : hash #overview, selected overview, 44 tabs, 7 stale
forward/hub/evidence : hash updates, live panes 2 (capped), active tab follows
history.back() : returns to the previous tab (popstate fires, hash restores)
ArrowRight     : focus and selection move to the next tab
inline gate    : renders 9,087 chars of text (was a blank pane before the CSS fix)
filter "audit" : 5 of 44 shown (finaudit, audit, r9, audit-hardening, enhanced)
console errors : none
```

Not verified: real deployment (this repo cannot push to the review repo), and
visual review of the shell — it was driven headlessly, not looked at.

## Known limits

- The Hub tab is still 3.9 MB when opened; the memory cap limits the damage but does
  not make that page smaller. Splitting it is the remaining structural fix.
- The snapshot banner is static text copied from the original; it will go stale the
  moment the page is republished without editing it.
- `sim`/`simulations`, `universe-benchmark`/`universe-own` and `rank`/`idxmf` are
  still separate tabs. Grouping makes the overlap visible; merging them is a content
  decision, not a shell one.
