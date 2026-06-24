# Tri-Axis Review: June 11 Money-Maker-Ready × 8 Open PRs × 196 Incidents

**Scope:** 3 input streams -- (a) `/money-maker-ready June 11 2026 edition` (canonical `reports/money_maker_ready_20260611.md` + operator summary `updates/2026-06-23-money-maker-ready-june11-edition.md` + full 22KB re-run `reports/money_maker_ready_20260623T235825Z.md`), (b) all 8 OPEN PRs on the user-fork via `gh pr list --state open`, (c) `https://findtorontoevents.ca/audit/incidents.html` (live 196 incidents/9 asset classes, last refresh 2026-06-24 01:52 EDT).
**Method:** cross-reference matrix -> blindspot / synergy / conflict detection.
**Worktree:** `review/jun11-mmready-prs-20260624-145024` on `origin/main @ 268d2223e0`.

---

## TL;DR

The 8 open PRs (~36K net insertions across ~140 files) INVEST heavily in **measurement scaffolding** (intrabar replay, pass-hunter, per-class kill, honest-tier candidate_paper) and **diagnostic documentation** (Grok ratchet action plan, sessions, plans). But they leave ~5 P0/P1 incidents fully UNCOVERED -- most critically the **MySQL LAN block producer restart**, **backfill contamination reward-write ratio guard**, **HC JS/Python parity drift**, **41-quarantined CI tests**, and **profitable-but-filtered picks surfacing lane**. Two real merge-conflict risks on `audit_trail/quality_gates.py` (~2x collision) and `audit_dashboard/template.html` (2x collision) require sequencing.

---

## 1. Inputs

### 1.A Money-Maker-Ready -- June 11 trail
| Edition | Path | Size | Key head |
|---|---|---|---|
| Original June 11 audit | `reports/money_maker_ready_20260611.md` | 4 KB | 0/9 money-ready; 2 at n>=100 FAIL; WF 2 months stale (#132 P1); 87 rows re-quarantined for corrupt exits (#130); 737 NULL-pnl regrowing (#131 P2) |
| Operator summary (post-June 23 re-run) | `updates/2026-06-23-money-maker-ready-june11-edition.md` | 8 KB | reframes P0/P1 as restart producer + restore sidecar + FOREX prune + forward-track cycle |
| Canonical re-run | `reports/money_maker_ready_20260623T235825Z.md` | 22 KB | full 11-section skill v1.1; FOREX is closest (n=101 WR=43.6% PF=1.17); Appendix A = stalled-producer evidence |

### 1.B Open PRs -- 8 total, all `head -> base=main`, all `draft=false`
| # | Title | Files | +/- | Updated |
|---|---|---:|---|---|
| **#665** | audit(stalled-producer-detector): v2.0+2 frame-correction + health-step cron wiring | 10 | +1260 -14 | 2026-06-24 |
| **#657** | feat(contract-test): cold-merge atomic contract-test gate (4 files) | 4 | +984 -0 | 2026-06-22 |
| **#622** | feat(honest-kill-switch): 5-commit worktree push -- per-class thresholds, gotjob expansion | 29 | +6453 -54 | 2026-06-21 |
| **#600** | feat(edge): money-ready hunt -- intrabar tools + 4-agent verdict (0 regime-controlled edges) | 7 | +1635 -0 | 2026-06-13 |
| **#595** | feat(validate): non-crypto intrabar replay scaffold (Stage-4 gate) | 1 | +316 -0 | 2026-06-13 |
| **#581** | feat(audit): P2-9 model_portfolios.html + P1-4/6/7/8 investigations | 42 | +11216 -659 | 2026-06-19 |
| **#564** | docs: Audit Edge Hunt Action Plan & Deep Dive (2026-06-12) | 27 | +11911 -1011 | 2026-06-19 |
| **#562** | feat(audit): edge hunt session docs, pass-hunter tools, P0/P1 plans | 18 | +5005 -0 | 2026-06-19 |

### 1.C Incidents page -- 196 entries / 9 asset classes
- Status mix: **P0 OPEN = 5**, **P1 OPEN = 10+**, rest RESOLVED / TRIAGED / IN_PROGRESS.
- Asset-class distribution: OVERALL (126) + EQUITY (32) + FOREX (12) + COMMODITY (10) + CRYPTO (8) + ETF (3) + BOND (2) + FUTURES (2) + MEMECOIN (1).

---

## 2. Cross-Reference Matrix

| P-rank | Action / Open Issue | Source | Open PR(s) addressing | Coverage | Gap |
|---|---|---|---|---|---|
| **P0** | Restart stalled data producer + cron health-step | June 23 sec 10 P0.1, P0.2; Jun 11 #132 | **#665** + **#581** | partial | root cause MYSQL_PASSWORD LAN block NOT in any PR |
| **P0** | Restore `entry_conditions_forward.json` sidecar | June 23 sec 10 P0.3 | **#562** | partial | discovery only; no scheduled re-instantiation |
| **P0** | 0/9 money-ready verdict -- quantification + tool chain | June 11/23; Incidents | **#600** + **#562** + **#581** | **YES** | excellent |
| **P0** | Resolver-version selection bias 4-6x PF spread | Incidents P0 OPEN | **#595** + **#600** | partial | quarantine backfill rows suggested, not done |
| **P0** | 70-95% TIME_EXPIRED across all classes | Incidents P0 OPEN | **#595** + **#600** | partial | needs `crypto_ohlcv` >=180d 1h backfill (June 23 P1.3) - NO PR |
| **P0** | S-tier/A-tier score-bands survivorship artifact | Incidents P0 OPEN | NONE | **BLINDSPOT** | #622 may inadvertently relate; not addressed directly |
| **P0** | Non-crypto classes sub-coinflip WR | Incidents P0 OPEN | **#622** + **#595** | partial | kill reduces bleed but does NOT increase WR |
| **P0** | Backfill contamination (forward_test_only=0 ALL) | Incidents P0 OPEN | NONE | **BLINDSPOT** | June 11 #130 partial guard only at writer -- upstream resolution-write guard absent |
| **P0** | Profitable-but-filtered picks not surfaced | Incidents P0 OPEN (gpt-5.4) | NONE | **BLINDSPOT** | no PR adds an observational lane |
| **P0** | HC JS/Python parity drift can change eligibility by surface | Incidents P0 OPEN | NONE | **BLINDSPOT** | canonical HC contract not in any PR |
| **P1** | FOREX prune (P1.1 -- ban worst 1-2 pairs; first Tier-3 class) | June 23 sec 10 P1.1 | **#622** | partial | 3-axis mutation first; user-approval gate honored -- sequencing pending |
| **P1** | Forward-track cycle (granular cells n>=30 + WR>50%) | June 23 sec 10 P1.2 | **#562** + **#600** | partial | `tools/select_forward_track_candidates.py` NOT written -- direct gap |
| **P1** | HF `concept_drift` 30d stale | Incidents P1 OPEN | NONE | **BLINDSPOT** | drift dashboard sub-block stuck at 2026-05-14; no PR regenerates |
| **P1** | Walk-forward 2 months stale (#132) | June 11/23 + Incidents | **#581** | partial | 6 of 8 wf JSONs are individual per-strategy graphs; per-class wf aggregate is what #132 needs -- verify post-merge |
| **P1** | 41 CI tests quarantined for code/test drift | Incidents P1 OPEN | NONE (only `#657` + `#665` add tests) | **BLINDSPOT** | |
| **P1** | Copilot session FOREX false-claim, vault unvalidated edges | Incidents P1 OPEN | NONE | **BLINDSPOT** | no PR revokes/supersedes these claims |
| **P1** | ETF 0% / FUTURES zombie / portfolio caps/sharpe mislabel | June 23 sec 4 + Incidents | **#622** + **#581** | partial | portfolio-math audit (`tools/portfolios/run_daily.py` windowed sharpe) -- no PR |
| **P1** | FDR analysis stale Apr 6 (only 3/56 pass) | Incidents P1 OPEN | NONE | **BLINDSPOT** | re-run `tools/promote_strategy.py` not in any PR |
| **P2** | Drift-aware sizing FOREX; adaptive exit COMMODITY; FRED API | June 23 sec 10 P2.2-P2.4 | NONE | **BLINDSPOT** | (acceptable -- scoreboarded as P2) |
| **P3** | FRED API key wire + Kalshi overlay + BOND coverage | June 23 sec 10 P2.4 / P2.5 / P3.2 | **#581** | partial | FRED API key wire not in any PR |

---

## 3. Blindspots (P0/P1 incidents without in-flight PR)

| # | Blindspot | Why it matters | What would close it |
|---|---|---|---|
| **B1** | Backfill contamination / corrupt-exit at resolution-write | June 11 BACKFILL produced SOFI +2280%, AUDUSD +93,965%; corrupts class WR | PR touching `audit_trail/universal_pick_resolver.py` + price-sanity guard at resolution-write (entry +/-50% window per class) |
| **B2** | HC JS/Python parity drift | Same pick can qualify differently across two surfaces | Canonical HC contract + parity test corpus |
| **B3** | 41 quarantined CI tests | Zero merge protection | Single reconciliation PR touching `tests/` -- quarantined test-by-test disposition |
| **B4** | `hf_stats.concept_drift` 30d stale | KS_D 'HALT' debate moot; current not surfaced | New regeneration step in `audit_trail/dashboard_generator.py` |
| **B5** | Forward-track cell selection tool missing | "Start to prove winners" plan cannot fire | New ~80-line tool writing granular (asset x strategy x symbol x TF) cells + `paper_trading/strategies/` writers |
| **B6** | S-tier/A-tier scoring survivorship | Headline tiles mislead even with DISPUTED banner | Scoring-table change in `audit_dashboard/` plus intrabar-true tag |
| **B7** | Profitable-but-filtered picks lane | Reject-aggregate hides valuable signal | New audit lane in `audit_trail/quality_gates.py` + dashboard wires |
| **B8** | FDR stale (Apr 6) -> only 3/56 strategies pass DSR+FDR | Blocks ALL strategy graduation gate | Re-run FDR; wire `tools/promote_strategy.py --audit` to GH cron |

---

## 4. Synergies (PRs that COMPOSE on a shared item)

1. **Walk-Forward restoration (#132):** **#665** restores cron-health visibility; **#581** brings 10 fresh `walk_forward_*_with_wf.json` per-strategy; **#600** validates them with intrabar OHLC against placebo. Triple-composed; the per-class wf aggregate needs only a small `aggregate_walkforward_results.py` call to close #132 cleanly post-merge.
2. **Honest edge accounting:** **#600** (0-winner verdict), **#562** (pass-hunter), **#622** (per-class kill thresholds), **#581** (`metric_honesty_tiers.json::candidate_paper`). Together they DOCUMENT exactly why 0/9 classes are money-ready AND provide brakes.
3. **CI tests drift:** **#665** ships 5 test files; **#657** ships a contract test. B3 (41 quarantines) can fold into a single reconciliation PR by porting `#657`'s contract-test pattern.

---

## 5. Conflicts (PRs that STEP on each other -- merge order matters)

| Files | Touched by | Risk |
|---|---|---|
| `audit_trail/quality_gates.py` | **#622** + **#564** (2x) | #622: kill-switch + blocker list; #564: ratchet action plan. Likely semantic merge conflict -- must sequence. |
| `audit_dashboard/template.html` | **#581** + **#622** (2x) | Both add EXP-column / honest-tier chips. UI-level conflict. |
| `.gitignore` | **#581** + **#622** (2x) | low risk -- additive |
| `alpha_engine/emitter_discipline.py` | **#600** + **#564** | low risk -- surgical |
| `memory/2026-06-13.md` | **#622** + **#564** (2x) | low (collaborative doc) |

**Recommended merge order:** `#595 -> #562 -> #600 -> #581 -> #622 -> #564 -> #657 -> #665` (each only after the prior lands and main is replayed). Or, if reviewer wants tighter batching: rebase `#622` and `#564` against each other before any merges against main.

---

## 6. Executive 1-pager

**System reality (Jun 24, 2026):** 0/9 asset classes are money-ready. The honest intrabar ledger and post-incident audit surface both say the same thing. Backtests suffer from look-ahead + contamination yielding 0 surviving strategies when OOS-verified. The data producer is silently stalled ~20 days (MySQL 1045 block per `updates/2026-06-23-mysql-lan-block-unblock-runbook.md`); manually patched by the audit run but unroot-caused. Documentation + tooling + measurement scaffolding now dwarfs the actual fix surface.

**PR pipeline reality:** 8 OPEN PRs ~= 36K lines across ~140 files -- overwhelmingly *measurement* and *diagnostic* code, light *actual fix* code. Five P0/P1 incidents have NO PR. Two real merge conflicts.

**Three asks before merging:**

1. **Sequence the `audit_trail/quality_gates.py` collision** -- rebase #564 against #622 first (or vice versa), cannot land in parallel.
2. **Open the 5 uncovered P0/P1 blindspots (B1-B8) as new PRs.** Minimum viable pair is **B1 (backfill price guard)** + **B5 (forward-track selector tool)** -- highest-leverage missing pieces.
3. **Promote `#595` + `#665` first** -- both small-surface and unblock downstream work (#581 needs #595's intrabar scaffold; #622 needs #665's clean cron output).

---

## 7. Files used / referenced

- `reports/money_maker_ready_20260611.md` (canonical June 11)
- `reports/money_maker_ready_20260623T235825Z.md` (full 22KB canonical re-run)
- `updates/2026-06-23-money-maker-ready-june11-edition.md` (operator summary)
- `https://findtorontoevents.ca/audit/incidents.html` (cached `/tmp/incidents.html`, 1.2 MB / 9,731 lines)
- PR bodies + files via `gh pr view N --json`
- Worktree: `review/jun11-mmready-prs-20260624-145024 @ origin/main 268d2223e0`
