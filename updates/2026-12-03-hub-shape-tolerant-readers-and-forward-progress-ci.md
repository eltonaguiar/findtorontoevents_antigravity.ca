# Every submission reader now tolerates both shapes; the forward-progress page refreshes in CI

Date: 2026-12-03 · Branch: `hub/buffy-prereg-trendvol` · PR #1375

## What was broken

The hub's submission protocol (`strategy-record/v1`) names the open pick in one
place, but submissions are written by six different agents and not all of them put
it there. The page read a field from **one shape only**, so it printed
`0 open (no open pick recorded)` while an agent's leg was genuinely open. The same
one-shape bug showed up in three more readers:

| Reader | Read only | Consequence |
|---|---|---|
| `tools/strategy_hub.py` (page, payload, detail, TL;DR) | a row's own `current_pick` | an open leg filed under `evidence.current_pick` was invisible |
| `tools/theory_lab_sync_hub_submission.py` (writer) | wrote only `open_snapshot_not_evidence` | a key no hub reader looks at — the leg reached no page at all |
| `tools/hub_row_reconcile.py` (`--fix-rule`) | `rule` at the top level, written back there only | a row filed under `evidence.rule` was matched but left with a stale rule, so the submission carried two contradicting rules |
| `tools/theory_lab_close_readiness.py` | `evidence.n` | a submission that only appended `evidence.trades[]` read as **zero closed trades** |

Separately, `docs/strategy_hub/forward_progress.html` could not refresh in CI:
its only workflow (`strategy-hub-db-publish.yml`) was `contents: read` and ran the
publisher with `--db-only`, which stops before the page is rewritten. The page sat
on the numbers of whichever human last ran `tools/hub_forward_progress.py`, even
though the closed trades it reads were being published hourly.

## What changed

1. **`open_pick_of()` is the single reader of an open pick** (`tools/strategy_hub.py`).
   It takes the first non-empty of the row's `current_pick`, then
   `evidence.current_pick`, then `evidence.open_pick`. Six call sites now use it
   instead of reading the row key directly: the page's `OPEN picks` line, the
   `open_picks[]` payload, `detail["open_pick"]`, the `publish_from_rows()` picks,
   the "N row(s) report an open pick" counter, and the TL;DR `open_pick`.
2. **`theory_lab_sync_hub_submission.py` writes the canonical shape too.** Its
   `open_snapshot_not_evidence` key is kept (it is that agent's own record) and the
   same open leg is also written to `evidence.current_pick`, the field every hub
   reader already lifts.
3. **`hub_row_reconcile.py` reads and writes both shapes.** It matches a row whose
   rule sits at the top level *or* under `evidence.rule`, then writes the
   corrected text to both, so a row filed the second way cannot keep a stale copy.
4. **`theory_lab_close_readiness.py` gained `evidence_n()`** — `evidence.n`, else
   the length of `evidence.trades[]`, else a row-level `n`. A trades-only
   submission no longer reads as empty.
5. **`strategy-hub-db-publish.yml` is now `contents: write` and refreshes the
   page.** After the hourly publish it regenerates
   `docs/strategy_hub/forward_progress.{json,html}` from the trades it just
   committed to MySQL, then commits them with `[skip ci]` and a
   `git pull --rebase` + push retry loop (the repo's convention). No `push:`
   trigger is added, so the commit cannot re-trigger the job.

The workflow also stopped being a **new silent masker**: its measure step had
`continue-on-error: true` with no `::warning`, which failed the `masking-policy-lint`
check on PR #1375 (`[masking-lint] ... 36 baselined, 1 NEW - strategy-hub-db-publish.yml`).
Both fragile steps are now `if ! ...; then echo "::warning title=..."; fi`, so a
failure still never costs the publish but is named in the run's annotations.

Also corrected on the FU-06 row in `docs/strategy_hub/submissions/buffy.json`: the
row quoted a 200d-SMA/ES-only rule, but its ledger was produced by
`tools/futures_rule_backtest.py::trend_vol_filter` (SMA20 + ATR% filter, 2×ATR stop
/ 4×ATR target / 10-bar cap, 4 futures). Recorded in `row_reconcile.json`; the
numbers (`n=527`, `mean +0.5455`, `PF 1.46`) are unchanged because they come from
the committed ledger.

## How it was verified

Against the hub at HEAD (`python3 tools/strategy_hub.py --check`):

```
150 strategies, 6 agents, 0 errors (+2 alias declaration(s) excluded from count)
```

Page output with the one open row: `OPEN picks (1)`, `SPY LONG 739.6300048828125`,
TP `749.0101841517857`, SL `734.9399152483259`; the report line reads
`1 row(s) report an open pick; 1 of those declare ...` and the payload's
`open_picks` holds 1 entry.

Both-shape harness (temporary copies; the real submission files are never touched):

```
1. open_pick_of: row current_pick / evidence.current_pick / evidence.open_pick OK
2. evidence_n: evidence.n / evidence.trades / row n / empty OK
3. fix_rule_text: top-level + evidence rule both rewritten, no stale copy
4. theory_lab_sync: evidence.current_pick + open_snapshot + n=1 + ACCUMULATING OK
5. hub lifts the synced open pick: {'symbol': 'SPY', ...}
```

The masking lint that was failing the PR now passes:

```
[masking-lint] 75 workflows with continue-on-error; 36 silent (36 baselined, 0 NEW)
```

The workflow parses with `permissions: {contents: write}` and the seven steps above;
`python3 tools/hub_forward_progress.py --check` prints its two tests and
`forward-progress OK: 2 test(s)` (n=0/100 → `INSUFFICIENT_N`, which is the honest
read, not a pass).

Unchanged behaviour: the hub registry is still append-only, a status still derives
only from closed-trade ledgers, and a lab/proxy re-implementation is still never
quoted as a hub row's record. BACKTEST tiers still cap at `CANDIDATE`.

## Known limits

- `forward_progress.html` cannot show a per-test ETA until a pre-registered test
  closes a forward trade; n=0 correctly prints "no pace yet" rather than a date.
- The 7 intraday FUTURES rows still need true VWAP / advance-decline / overnight-RTH
  data, and the 10 OPTIONS rows still need historical IV, before their numbers can
  be measured rather than proxied.
- `data/cache/futures_roll` is absent in this worktree, which is why the FU-06 row's
  committed `PF 1.46` differs from the `1.41` a local re-derivation gets.
