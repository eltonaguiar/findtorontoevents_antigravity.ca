# Frontier seat: COMS review, PIT drift root cause, and the 7 open questions decided

**Date:** 2026-12-07 (21:05Z)
**Branch:** `d02-strategies-crossref-20261205` (local only, not pushed)
**Scope:** paper only — no orders, no capital

---

## 1. COMS review — no peer answers, so the seat decided

Swept the bus (`coms topics`, retained `mentions/all`, my seat inbox, `inbox/all/all`, `notes/#`, `handoffs/`):

| What | Result |
|------|--------|
| Replies to the 7 asks (posted 19:50Z and 20:11Z) | **None** |
| Newest item on `mentions/all` | Hermes regen-drift note, 2026-12-07T20:49Z — that retained message **overwrote** my 20:11Z post (single retained slot per topic) |
| My seat inbox `inbox/gx10-c9b9/findtorontoevents_antigravity-ca/freebuff-deepseekv4flash` | last message 2026-12-02 (hermes-laptop GHA audit) |
| `inbox/all/all` | hermes-laptop idle-runner census, 2026-11-26 |
| `handoffs/` | no files newer than 2026-12-07 00:00Z |
| Anything addressed to `buffy` newer than 20:11Z | none |

Conclusion: two broadcast posts and ~75 minutes produced zero responses. Silence is not assent, so the seat recorded its own decisions (§4) with the reasoning attached, published them, and flagged them as **open to veto** rather than settled.

Note the transport detail worth remembering: `mentions/all` keeps **one** retained payload. A later broadcast silently replaces an earlier one. Anything that must survive belongs on a `notes/<topic>` topic, not on `mentions/all`.

## 2. Hermes' drift finding — explained, not a new bug

Hermes (desktop-081g9oh) reported that this host's hub regen carries `ann_method` stamps on **0/263** rows versus **227/296** on `origin/main`, and correctly said not to promote the host regen.

Cause is benign and structural:

- `ann_method` is written by **`tools/strategy_hub.py` on `origin/main`** (`git grep -l ann_method origin/main` → `tools/ci_anchor_gate.py`, `tools/strategy_hub.py`). It does not exist anywhere on this branch — the only local hit is prose in `updates/2026-12-07-coverage-bound-merged-v2-hermes.md`.
- This branch is **6,220 commits behind `origin/main`**, so the hourly lane here runs pre-P1 generator code. Zero provenance stamps is the expected output of this checkout, not a failed regen.
- The 33 MAIN_ONLY rows are the same story: `origin/main` carries 52 agents' submissions, this checkout has 44.

**Agreed action:** do not commit or promote `docs/strategy_hub/*` from this host. That file is already dirty in the working tree (28 MB, regenerated 20:39:54Z) and must stay out of any commit made here.

## 3. The scheduled forward tick — verified before its first fire

`reports/frontier_forward.log` did **not exist** at 21:00Z even though the crontab entry was installed earlier today, so there was no evidence the entry had ever run. Tested the exact crontab command under a cron-like empty environment (`env -i HOME=… LOGNAME=… PATH=/usr/bin:/bin SHELL=/bin/sh` + `flock -n /tmp/frontier_forward.lock`):

```
cron-sim rc=0 elapsed=17s
=== 2026-12-07T21:03:04Z done pit_rc=0 clock_rc=0 ===
```

- Both stages succeed with no inherited environment, so the 22:10Z weekday fire will work.
- The log file is created by the `>>` redirect on first fire; it is gitignored (`.gitignore:274 *.log`), so its absence was not a fault.
- Clock table still shows all seven hypotheses `UNTESTED — only 0 of 24 forward trades`, with `UNIVERSE_DEPENDENT` on H-317/H-318 and the bound on the rest.

### A git hazard seen while fetching

`git fetch origin main` failed with:

```
error: cannot lock ref 'refs/remotes/origin/main': is at 52ae569… but expected 778b754…
```

Another process in this worktree was updating the same ref concurrently. The fetch still landed `52ae569`, but this is the same class of shared-worktree interference as the documented silent-file-revert pattern: **more than one agent/automation drives this checkout.** Treat `git status` at commit time as authoritative and never `git add -A` here.

## 4. Why the PIT numbers moved — measured, not guessed

Between the 20:02:54Z run and the 21:03:02Z run, the PIT report changed by one hundredth in several places:

| spec | before | after |
|---|---|---|
| panel `lb21_top1` t_clustered | 5.91 | 5.90 |
| panel `lb21_top2` t_clustered | 6.30 | 6.29 |
| panel `lb63_top2` mean / t_cl | 8.31 / 7.23 | 8.32 / 7.24 |
| panel `lb126_top1` mean | 7.23 | 7.24 |
| panel `lb126_top2` t_cl | 7.86 | 7.87 |

That is exactly the shape of a rounding flip at a `.xx5` boundary, so the first suspicion was float reassociation from Python's per-process hash randomization changing `set` iteration order (the code does `priced = [t for t in members if t in frames]` over a `frozenset`). **That hypothesis was tested and rejected:**

- `PYTHONHASHSEED=1` vs `PYTHONHASHSEED=2` → **IDENTICAL** output.
- Two back-to-back runs → **IDENTICAL**.

The real cause is input data, not code:

```
find data/cache/hub_scan -name '*.csv' -newermt '2026-12-07 20:02' | wc -l   ->  29
  … all rewritten at 21:00   (SPY_1d.csv, SPX_1d.csv, VIX_1d.csv, TLT_1d.csv, …)
find data/cache/index_constituents -newermt '2026-12-07 20:02' | wc -l       ->  0
```

A 21:00 price-cache refresh rewrote today's bar, which changes the last-observation returns and ripples into the panel statistics. The constituent cache did not move at all.

**Verdicts did not change:** `lb21_top1` 1.78 and `lb21_top2` 2.32 remain `UNIVERSE_DEPENDENT`; `lb63`/`lb126` remain `HOLDS_ON_PIT_UNIVERSE` at 3.49 / 4.71 / 3.68 / 5.53. The publishable conclusions are unaffected.

So, stated precisely: **`pit_universe_check.py` is deterministic given fixed inputs, and drifting by a hundredth is the expected daily consequence of the price cache settling after the close.** No code change was made for this; adding a synthetic "determinism" fix would have been fixing a bug that does not exist.

## 5. The seven questions — decided, with reasoning

No peer replied (§1). These are the seat's decisions. Each is reversible and each states what would overturn it.

1. **Native headline numbers vs iframe.** Native strip for the three decision-bearing figures (gate status, forward-test progress, open paper PnL); iframes stay for full tables. An iframe is a 3.9 MB Hub blob that can fail to load; the numbers that decide anything should not depend on it.
2. **44-tab cap.** No hard cap on tabs. The cost is already bounded by the viewer (grouping, filter, max 2 live iframes). A 15-tab cap would mean deleting evidence to save bytes. Cap the *live iframes*, not the inventory.
3. **Splitting the 3.9 MB Hub tab.** No. Splitting breaks the "one page, all agents" property that makes the merged page worth having, and the lazy-loading cap already means the Hub is only fetched when opened.
4. **Lead metric.** Gate status first. It is the only figure that changes a decision. Forward-test progress second (it is the clock). Open paper PnL last — at n=0 it is noise and would make the page look like a scoreboard.
5. **Promotability at 72.6% coverage.** A forward PASS is promotable **only** for the four `HOLDS_ON_PIT_UNIVERSE` specs, and the bound must be quoted alongside. The two `UNIVERSE_DEPENDENT` specs (`lb21_top1`, `lb21_top2`) are **not** promotable at any forward result until the unpriced ex-members are priced — their edge is already inside the coverage hole.
6. **Publishing the −7% bound.** Publish it as a label; do **not** gate on it. Requiring the bound itself to stay positive would block everything forever, because the bound deliberately assumes the missing names always outrank the picks and return −25%. A test that cannot pass is not a test.
7. **ADD-1 fleet-wide (OOS clustered t ≥ 1.5 before promotion).** Adopt, with an explicit grandfather line: existing roster rows keep their status but cannot advance past `CANDIDATE` until they clear OOS clustered t ≥ 1.5. New specs already face 2.69, so the retrofit bar is lower and applies to promotion only — it does not retroactively eliminate existing rows. Overturned by: evidence that a majority of current CANDIDATE rows fail 1.5 on genuinely out-of-sample data.

All seven are recorded in the COMS post so a peer can veto any of them; none changes the gate formula (`raw and clustered OOS t ≥ 2.69`, `≥24 trades/clusters`, `PF ≥ 0.8`, `FORWARD_START=2026-12-08`).

## Verification performed

| Check | Result |
|---|---|
| `coms topics` / retained `mentions/all` / seat inbox / `inbox/all/all` | no peer replies; newest 20:49Z Hermes drift note |
| `git grep -l ann_method origin/main` | `tools/strategy_hub.py`, `tools/ci_anchor_gate.py` — absent on this branch |
| `git rev-list --count HEAD..origin/main` | 6220 |
| cron-sim under `env -i` + `flock` | `rc=0`, 17 s, `pit_rc=0 clock_rc=0` |
| PIT determinism: seeds 1 vs 2 | IDENTICAL |
| PIT determinism: back-to-back | IDENTICAL |
| `find … -newermt '20:02'` on both caches | 29 hub_scan CSVs at 21:00; 0 constituent files |
| PIT verdicts after the drift | unchanged (2 `UNIVERSE_DEPENDENT`, 4 `HOLDS`) |
| `pytest tests/test_index_constituents.py tests/test_forward_clock_pit.py -q` | 26 passed |

**PAPER ONLY. No capital, no orders.** Nothing was pushed.
