# /audit4: 390px card overflow and light-theme contrast

Date: 2026-12-15. Author: buffy. Paper/research only.

## What was broken

A measurement pass on the current build (68,930 B, sha256 `b1d36fba...`) found two defects that an earlier review had only measured on the old build:

1. **390px width:** 10 of 12 cards ran 46-56 px past the right edge. The page did not scroll sideways, but only because `html, body { overflow-x: hidden }` clipped the excess. 56 px of layout was unreachable.
2. **Light theme:** 403 of 1,267 normal-text nodes were below the 4.5:1 contrast floor. All 403 were the same colour, `--faint` `#8b8f98`, at ratios 2.68 to 3.21.

## Root cause

The overflow was not the media query. Three separate things stacked:

- **Inline style on the card grid.** The per-class grid carried `style="grid-template-columns:repeat(auto-fit,minmax(430px,1fr))"`. An inline style beats every stylesheet rule, so the `max-width:640px` override never applied and the track stayed 430 px inside a 358 px container.
- **`1fr` is `minmax(auto,1fr)`.** The `auto` minimum is the item's min-content width, so even without the inline style the track would have kept the card's 430 px min-content.
- **A later style block re-declared `.grid2`.** The second `<style>` block sits after the `max-width:640px` media query and set `.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr))}`. That silently overrode the media query's `.grid2{display:block}`, so the two SCREENER cards stayed 420 px wide.

The contrast defect was one token: `--faint: #8b8f98` in the light `:root`.

## What changed

All in `audit_dashboard/audit4.html`:

| Change | Before | After |
|---|---|---|
| card grid inline style | `minmax(430px,1fr)` | `minmax(min(430px,100%),1fr)` |
| `.grid2` track | `minmax(420px,1fr)` | `minmax(min(420px,100%),1fr)` |
| mobile `.grid` track | `1fr` | `minmax(0,1fr)` |
| grid items | none | `.grid > *{min-width:0;overflow-x:auto}`, `.duo > *{min-width:0}` |
| card header | no wrap | `flex-wrap:wrap` |
| light `--faint` | `#8b8f98` | `#63676f` |

`min(430px,100%)` keeps the desktop 430 px card and caps the track at the container width on a narrow screen, so the same rule works at every width. `#63676f` gives 4.69:1 on `--wash`, 5.17:1 on `--paper`, and 5.63:1 on `--card` - all above 4.5.

## How it was verified

Measured with Playwright 1.58.2 (bundled Chromium, headless) against `python tools/serve_local.py` on port 5173, at viewport 390x844 and 1280x900.

| Metric | Before | After |
|---|---|---|
| cards past the 390px viewport | 10 of 11 | **0 of 11** |
| `body.scrollWidth` at 390px | 446 | **390** |
| normal text below 4.5:1 (light) | 403 of 1267 | **0 of 1267** |
| large text below 3:1 (light) | 0 of 43 | 0 of 43 |
| tables | 19 | 19 |
| desktop card widths (1280px) | - | 505 / 1028, no horizontal scroll |

The desktop check is there because the fix changes a track definition: the page still renders 19 tables and two card widths at 1280 px, with `documentElement.scrollWidth == 1280`.

## What this does not fix

- The dark theme was not measured. `--faint` in dark is `#7d838f` and was left alone.
- The two SCREENER tables are still the only tables without a `.scrollx` wrapper. They now fit because the track is capped, but a longer cell would overflow again.
- No visual review by a human. The numbers above are computed styles and geometry, not a judgement of how the page looks.

## Files changed

- `audit_dashboard/audit4.html`
- `updates/2026-12-15-audit4-mobile-overflow-and-contrast.md` - this doc

Measurement scripts are in `diag/` and are not committed as tooling.
