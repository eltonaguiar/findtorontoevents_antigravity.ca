# Strategy Pipeline — Solidified Verdicts, Specs & Sequencing (2026-12-15)

**Author:** swarm agent `strategy-solidifier`.
**Inputs:** 8 deep-analysis board posts (#216 CRYPTO, #225 ETF, #219 COMMODITY, #224 BOND, #220 PENNY, #218/#230 MEME, #221 MUTUAL_FUND, #237 FOREX), the 5-proposal table in [strategy_improvement_proposals_20261215.md](strategy_improvement_proposals_20261215.md) (verifier PASS #223/#227), the 3 PREREG manifests, the cost standard (#143), and gameplan rules 1–2 (payer rule, cost ceiling) in [gameplan_per_asset_class_2026-12-15.md](gameplan_per_asset_class_2026-12-15.md).
**Status:** PRE-REGISTRATION + DISPOSITION document. No backtests were run to produce it. Every spec below fails closed on its own data gates. Nothing here opens a new money lane; trial-freeze A6 stays in force.

---

## 1. Master verdict table (10 classes)

| Class | Verdict | Root cause (one line) | Single next action |
|---|---|---|---|
| **CRYPTO** | **KILL directional / FORWARD-ONLY carry** | Long-biased directional signals with negative GROSS expectancy (−0.29%/trade); costs, funding, coin concentration all ruled out as primary | Kill all 16 long-biased directional strategies + the "unknown" bucket (kill verdict already fired); keep the class alive ONLY via carry slot-5 forward paper |
| **ETF** | **KILL sleeve trading / FIX measurement** | Daily TP_HIT labeling ignores intrabar touch order → 19.4× PF inflation (0.0796 intrabar vs 1.5444 policy-clean); unfiltered daily core is PF 1.01 = no edge | Extend `tools/reresolve_intrabar.py` to ETF (dry-run) and re-quote the class from intrabar truth only |
| **COMMODITY** | **FIX plumbing / PARK capital** | Dormant emitter (fires only when `day<=3` + 4/6 yfinance `=F` symbols healthy → n=20), momentum mislabeled as carry, no term-structure data ever fetched | Re-label `contango_roll_yield` → `commodity_tsmom_3m`, repair the basis-carry emitter (day≤5, retry+stale-cache fallback, dormancy heartbeat), fetch real term structure |
| **BOND** | **FIX (data) — measurement failure, not strategy failure** | Price-only feeds erase coupons: TLT 0.04% measured vs 3.56% TR — the 352bp gap IS the distribution yield | Rebuild on iShares NAV TR series (Yahoo Adj Close cross-check), validated ≤2bp/day vs published TR before any strategy n counts |
| **PENNY** | **FIX (pipeline) — NO_TEST, not failed** | Resolver `SYSTEM_SOURCES` points at a file no emitter writes → 567 picks, 0 outcomes; non-unique pick IDs collapse 331 rows to 95 events; survivorship by construction | One-line SYSTEM_SOURCES fix + per-pick timestamp/id stamp, then delisting-aware outcome backfill of the 567 picks |
| **MEME** | **PARK (kill-side)** | Structural concentration (DOGE+SHIB ≈69%, 73% of trades on one day → effective n≈28) + power (≈775 OOS trades needed) + no edge after the 40bp class cost ceiling | DB-level label canonicalization (MEME→MEMECOIN) + emissions stay frozen; open ONE payer-gated PAPER-ONLY reversal lane (requires named payer, gameplan rule 1) |
| **MUTUAL_FUND** | **KILL prediction lane / KEEP screener** | NAV history is synthetic (4/5 independent checks) and the lane is untestable on power: MDE 0.83%/mo at n=59 OOS vs hoped-for effect ~0.4%/mo | Close the prediction lane permanently on power grounds; keep the fee-based screener (H-MF-01 style, deterministic fee drag, no alpha claim) |
| **FOREX** | **KILL directional / FIX data first** | Feed death (`fx_prices` ends 2026-02-09 → 211 picks unpriceable) + label leaks (EURUSDT in-ledger) + freeze not enforced + true no-edge (AUC<0.5 on 8/8 pairs, 0/35 cells) | Run `tools/fx_backfill.py --apply --since 2026-02-10` + cron, then a 30-day Yahoo↔Frankfurter dual-source gate (like-for-like timestamps) |
| **FUTURES** | **FORWARD-ONLY (data-gated)** | No roll-adjusted series exists; 0/4 data-first gates pass; the one benchmark-beater (Donchian N04, gross 1.44 n=625 t=2.32) is OBSERVE-only until the roll pipeline lands | Rebuild roll-adjusted series via `data/build_continuous_futures.py` and clear the 4 gates in `PREREG_futures_roll_tsmom` before any net-cost test |
| **EQUITY** | **NOT-PROVEN (no deep analysis assigned)** | PF 1.036 n=1,007, alpha CI crosses 0; slot-4 raw-momentum REJECTED (#162) | Adopt the vol-adjusted variant as a forward-only re-quote on a stamped population (§3.2); no new lane |

**Cross-cutting finding (hub-audit #233):** CRYPTO PF varies 4× across /audit surfaces (0.25–1.02, five different populations). Every verdict above is quoted from its named population; audit4's P0 R2 ("ONE headline PF + cost model") remains the blocking infra item for all re-quotes.

---

## 2. Cost model standard (all specs use 1× measured, 2× stress)

| Class | 1× (bp RT) | 2× (bp RT) | Source |
|---|---|---|---|
| CRYPTO | 9.85 | 19.7 | measured (#143 standard) |
| FOREX | 7.53 | 15.1 | measured (#143) |
| ETF / BOND | 8 (unmeasured fallback) | 16 | #143 fallback until class-specific measurement lands |
| FUTURES | 10 (roll-adjusted floor: 6 exec + 2 roll + 2 spread/slip) | 20 | manifest §3, `PREREG_futures_roll_tsmom` |
| COMMODITY | 8 (6.32 measured + 2 buffer) | 16 | commodity-analyst #219; harmonize the 12bp vs 15-18bp tables to this single source |
| PENNY | 30 | 60 | `fix_penny.py COST=30` spread floor |
| MEME | 40 (class ceiling) | 80 if measurement lands; paper lane runs at 40 | gameplan rule 2; crypto measured 9.97 shows the ceiling is generous |

---

## 3. Solidified strategy specs (FIXABLE paths only)

Every spec: hypothesis → universe → entry/exit → sizing → cost (2× measured) → kill metrics → min-n → benchmark → PREREG manifest. Specs whose manifest data-gates currently fail are marked **DATA-GATED**; they fail closed and no backtest is permitted until the gates pass.

### 3.1 CRYPTO — delta-neutral funding carry (slot 5) — FORWARD-ONLY, DATA-GATED
- **Manifest:** `PREREG_crypto_basis_carry_v2_20261215.md` (H-243b; aligns to frozen slot-5 gates from PR #2347). Persisted to `docs/` this session.
- **Hypothesis:** Delta-neutral spot-long/perp-short carry (BTC/ETH + top-10 USDT perps) earns positive excess vs cash/T-bill after costs.
- **Universe:** BTC/ETH + top-10 USDT-M perps, spot hedge leg per symbol. Collateral yield = NONE (Binance USDⓈ-M margin earns no interest — do not credit).
- **Entry:** 30d mean funding > 40bp/mo (hysteresis trigger). **Exit:** 7d funding < 0bp/mo or < −10bp/mo (hysteresis). **Rebalance:** drift-band ±7.5%, no monthly reset.
- **Sizing:** 1/N across qualifying legs; 3.5x notional cap (liquidation distance ~28% adverse at median margin_ratio 0.41 — safe for delta-neutral); returns on capital committed (margin+collateral).
- **Cost:** 20bp RT/leg 1×, 40bp 2×. **Note:** OOS carry goes negative at 2× — this edge survives at 1× cost ONLY.
- **Data-first gates (currently FAIL, board #169):** spot/perp stored separately; mark-price MTM; funding at actual settlement timestamps (00/08/16 UTC); borrow rates, venue fee tiers; N_eff deflation for cross-asset corr 0.53.
- **Kill metrics (forward):** forward excess-vs-cash CI includes 0 after 12 monthly marks, OR trailing 3-mo funding income < fees, OR any leg's funding negative 2 consecutive months.
- **Min-n:** ≥1,080 8h funding cycles at DSR 0.95 (106-trial registry). **Benchmark:** cash/T-bill hurdle (excess vs cash, NOT vs hold).
- **Companion kill test (CR-BREADTH-MA50200):** MA50/200 sign on top-20 USDT perps, trade only when ≥12/20 symbols agree, 1/N across agreeing symbols, 5d cooldown after cross reversal; cost 9.85/19.7; kill if breadth-filtered net PF CI-LB ≤ unfiltered control (1.353) or any symbol >25% of PnL; min-n 1,075 trades (=149×(3.49/1.30)² — distinct from the carry's 1,080 cycles, do not conflate). Expected to FAIL if the long-bias diagnosis holds; its value is a clean class-level kill vs the carry pivot.

### 3.2 ETF — vol-adjusted 12-1 momentum re-quote + leveraged-ETF auction study — FORWARD-ONLY / MEASUREMENT-GATED
- **XSMOM-VOLADJ re-quote (forward-only):** weekly rank (252d ret skip 21d)/60d vol on a frozen 25-ETF list; top-8 inverse-vol; drift-band re-rank; sector cap 2/8; NO futures-based funds (USO ban per #225). Cost 8/16 until measured. Kill: CI includes 0 at n≥26 weekly marks, or DD convergence to hold. Benchmark: EW 25-ETF hold (beta-neutral alpha claim). **Precondition:** the three PF populations reconcile into ONE intrabar-truth ledger with resolution-basis stamps (A5) — the daily PF ~1.01 core means this enters as a measurement, not a belief.
- **Leveraged-ETF closing-auction fade — EVENT STUDY ONLY:** manifest `PREREG_leveraged_etf_auction_study_20261215.md` (sealed board #177). Non-directional measurement of close→next-open/10:00 ET reversion after ≥5% LETF decoupling days vs 3 matched controls; two-way clustered SEs; gate to directional prereg = p<0.01 AND Cohen's d ≥0.35 AND ≥70% ticker sign-consistency. Fails closed until leveraged-ETF intraday data exists (data_inventory.json MISSING, :178).

### 3.3 FUTURES — vol-scaled TSMOM (Donchian N04-ROLL-NET) — FORWARD-ONLY, DATA-GATED
- **Manifest:** `PREREG_futures_roll_tsmom_20261215.md`. Persisted to `docs/` this session.
- **Hypothesis:** Single-rule vol-scaled TSMOM on ES/NQ/ZN/ZC/ZS/CL/GC front-month keeps net PF >1 after roll-adjusted costs (prior gross 1.44, n=625, t=2.32).
- **Data-first gates (0/4 pass):** contract history + roll calendar ≥10y; deterministic point-in-time roll series (`futures_roll/{sym}_CONT_1d.csv` from `data/build_continuous_futures.py`, ROLL_OFFSET_BD=5); explicit roll P&L + per-transition costs; zero continuous-splice.
- **Entry/exit:** 20d-high breakout, vol-target 10%; exit 10d-low breakout or 2×ATR trail.
- **Cost:** 10/20 (roll-adjusted floor). **Kill:** net PF CI-LB ≤1.0 at 2× cost, OR roll rebuild fails splice test, OR 2×-cost CI includes 0.
- **Min-n:** ≥1,770 independent OOS trades + 100 forward. **Benchmark:** buy-and-hold of the exact same contract sequence (zero-excess hurdle).

### 3.4 BOND — TR-REBUILD-GATE — DATA-GATED (class stays PARK until gate passes)
- **Hypothesis:** The KILL verdict was a measurement artifact; on a coupon-true series the class becomes measurable (no alpha claim yet).
- **Universe:** ZN/ZB + TLT; coupon-accrual overlay from iShares NAV TR (primary) / Yahoo Adj Close (fallback) / H.15 CMT reconstruction (long history; splice the 1986-93 and 2002-06 gaps).
- **Gate:** rebuilt TR must track iShares published TR within **≤2bp/day** over any 252-day overlap → else data pipeline inadequate → KILL class outright. 252 daily reconciliation points count before ANY strategy n.
- **Cost:** 8/16 until measured. **Post-gate kill:** TR-based PF < 1.0 net or alpha CI includes 0 at n≥100 trades → PARK permanently.

### 3.5 PENNY — outcome backfill then one falsifiable re-test — PIPELINE-GATED
- **Hypothesis:** None yet — n=0 outcomes means NO_TEST. After backfill, the class gets exactly one delisting-aware test.
- **Fix (L1+L2, ~30 min, one PR):** `SYSTEM_SOURCES += ("penny_screener", "findstocks/portfolio2/data/penny_picks_latest.json")` (the file that actually exists — mirrors the 2026-05-09 stocksunify2 retrofit); stamp per-pick `timestamp` (from file `generated_at`) + `id` in `scripts/penny_stock_picks.py` so `make_pick_id()` stops collapsing same-price daily picks.
- **Backfill (L3):** resolve the 567 historical picks from yfinance OHLC through delist date; mark terminal delists as −100% (Shumway delisting return), never missing.
- **Reopen test:** n≥100 resolved picks, outcome coverage ≥80%, costed at 30/60bp RT. **Kill:** net PF CI-LB ≤0 at 2× cost on n≥100, OR delisting-imputed PF drops >50% vs survivor-only (confirms flattery), OR wired coverage <80% after 2 weeks → lane unfixable, kill. No new penny emitters until these pass (A6).

### 3.6 COMMODITY — true carry only after real term structure — PLUMBING-GATED
- **Hypothesis (future):** True basis/roll-yield carry (front vs second month) predicts cross-sectional commodity returns (Erb & Harvey 2006; Koijen et al. 2018). NOT testable today — the stack has never fetched a curve; the existing "basis" is an SMA proxy and `contango_roll_yield` is TSMOM in a carry costume.
- **Spec (pre-registration only, after steps 1-3 of #219 land):** universe = 6 CME roots with real front+second-month data; entry = annualized roll yield > 0 (long front/short second or long-only roll-rich); exit = roll-yield sign flip; sizing = vol-target 10%; cost 8/16; benchmark = equal-weight long-only basket.
- **Kill metrics (from #219):** 90 days after emitter repair with forward sample still n<50 → KILL class (label-only). n≥50 and net PF (8bp) <1.0 with binomial p>0.10 → KILL. Tripwire: `contango_roll_yield` (now `commodity_tsmom_3m`) forward WR <45% over next 30 picks → retire it regardless.
- **Recompute first:** class net PF at 8bp on the full n=201 alpha_engine population — one number, one population, one cost table.

### 3.7 FOREX — ledger decontamination, then one symmetric pod — DATA-GATED
- **Hypothesis (post-gate, ONE pod):** USDJPY trend (gameplan spec) with DXY benchmark and bounded tail, OR the carry pod with real per-currency rates (F1_G10_carry is BLOCKED today — only USD FRED rates in cache; needs BoE/ECB-SDW/BoJ/RBA/RBNZ/SNB/BoC, all free official).
- **Precondition — FX-LEDGER-REPAIR-GATE (the corrected proposal, #251):** FOREX's FAILED verdict is robust — gross expectancy is already −22.6bp/trade against only 2.9bp cost (cost is 11% of the hole; the 9.97bp slippage figure was CRYPTO's). Sequence: (a) purge the 635 non-FX ledger rows (FX-05: 552 NG/HG/GC/SI/CL=F; FX-01: 83 FXA) + 355 CM-02 =X rows; (b) hard emission block for frozen classes (return [] in scanner, not −60); (c) purge the 11 open FX picks from active_picks.json; (d) refresh the 15/19 stale caches; run `tools/fx_backfill.py --apply --since 2026-02-10` + cron; purge EURUSDT → CRYPTO.
- **30-day dual-source gate:** Yahoo ↔ Frankfurter (api.frankfurter.dev, 16:00 CET fix), like-for-like timestamps. Kill the class permanently if direction agreement <95% or level diff >5bp twice in 30 days (today's naive probe: 64.5% agreement, 24bp mean diff — the current Yahoo tape fails a naive gate).
- **Clean-ledger kill (pre-registered):** clean-ledger gross expectancy ≤0, OR direction AUC <0.5 on any pair at n≥100 → PERMANENT KILL (already indicated: AUC 0.477–0.498 on 8/8 pairs, 0/35 cells per #237). ONLY if clean gross >0: pre-register the ONE symmetric pod — cost 7.53/15.1 upper bound (measured weekday overlap 0.3–0.4bp); kill if forward n≥100 with net CI-LB ≤0 at 2× measured cost; carry rate-feed not wired within 2 sprints → class unmeasurable-by-construction → kill.
- **Demoted proposal:** FX-SPREAD-GATE's premise (cost-driven failure) is retracted per #251 — a spread gate cannot create 22.6bp of gross alpha that isn't there. Do NOT reopen on the broker-challenge t=−0.18 (under-powered ≠ edge).

### 3.8 MEME — payer-gated paper lane only — PAYER-GATED
- **Spec (PAPER-ONLY):** 1-day reversal, top-5 liquid memes equal-weight, symbol cap 35%, cost 40bp RT, no new backtests. Requires a named payer before any real-money lane (gameplan rule 1) — none exists, so this lane cannot open.
- **Hygiene (do now):** DB-level canonicalization MEME→MEMECOIN (read-time map in `_intrabar_truth_map` + `CANONICAL_ASSET_CLASSES`), emissions stay frozen.
- **Kill (permanent):** 100 clean forward paper trades with net CI-LB ≤0 at 2× measured cost, OR lane can't reach n=100 within 12 months, OR any single symbol >60% of trades again.

### 3.9 MUTUAL_FUND — no strategy spec (deliberately)
- Prediction lane closed on power grounds: MDE (2.8 × 2.29%/√n_OOS) > 0.8%/mo at any feasible n (0.83% at n=59; 0.41% even at 20 years) vs hoped-for effect ~0.4%/mo. No re-test unless the universe expands to 500+ funds with weekly rebalance (~2× spread Sharpe). Screener (fee-drag, FXAIX/FZROX endorsement) is the only surviving artifact. H-MF-02's H-MF result is VOID, not a kill — synthetic data never tested anything.

---

## 4. Sequencing — dependency order with effort

Waves are parallelizable inside each wave. "Wall-clock" items cannot be compressed by effort.

| # | Step | Blocks | Effort |
|---|---|---|---|
| S0 | Persist both remaining PREREG manifests to `docs/` (done in this commit) + adopt ONE headline PF + population/cost stamping (A5) on all dashboards | everything below | done / 2–3d |
| **Wave 1 — plumbing & data (parallel)** | | | |
| 1a | Kill 16 CRYPTO directional strategies + "unknown" bucket (emissions off; kill verdict already fired) | 2a | 0.5h |
| 1b | PENNY L1+L2: SYSTEM_SOURCES one-liner + per-pick timestamp/id | 1c | 0.5h |
| 1c | PENNY L3: delisting-aware backfill of 567 picks (−100% delist returns) | 2c | 0.5–1d |
| 1d | ETF: extend `tools/reresolve_intrabar.py` to ETF (dry-run), reconcile 3 populations into one stamped ledger | 2b | 0.5–1d |
| 1e | COMMODITY: re-label → `commodity_tsmom_3m` + emitter repair (day≤5, retry, dormancy heartbeat) | 1f, 2d | 0.5d |
| 1f | COMMODITY: fetch real term structure (front+second month) | 2d | 1–2d |
| 1g | FOREX: ledger decontamination (635 non-FX + 355 =X rows), purge 11 open picks, `fx_backfill.py --apply --since 2026-02-10` + cron, hard emission block | 1h, 2e | 0.5d |
| 1h | FOREX: 30-day dual-source gate (Yahoo↔Frankfurter, like-for-like) | 2e | 30d wall-clock |
| 1i | BOND: iShares NAV TR rebuild + ≤2bp/day validation vs published TR | 2f | 0.5–1d |
| 1j | MEME: DB label canonicalization MEME→MEMECOIN (emissions stay frozen) | — | 1h |
| 1k | FUTURES: roll-adjusted series rebuild (`build_continuous_futures.py`) + splice test vs 4 manifest gates | 2g | 1–2d |
| **Wave 2 — measurement & falsification (after Wave 1)** | | | |
| 2a | CRYPTO carry v2: build spot/perp split + mark-price MTM + funding-settlement capture to clear H-243b data gates → slot-5 forward paper | slot-5 lane | 2–4d |
| 2b | ETF: re-quote class from intrabar truth only; re-quote XSMOM-VOLADJ on stamped ledger (forward-only, kill at n=26) | successor lanes | 0.5d |
| 2c | PENNY: evaluate backfill vs kill metrics (n≥100, coverage ≥80%, 30/60bp) | reopen-or-kill | 0.5d |
| 2d | COMMODITY: recompute n=201 at 8bp; pre-register true-carry spec only if term structure lands | class verdict | 0.5d |
| 2e | FOREX: re-measure gross on the clean ledger → if ≤0 (expected), PERMANENT KILL; if >0, pre-register the ONE symmetric pod | class verdict | 0.5d |
| 2f | BOND: re-run backtest on TR series; verify holding pattern first (always-long ⇒ only absolute return shifts) | class verdict | 0.5d |
| 2g | FUTURES: N04-ROLL-NET net-cost test (only if 1k clears 0/4 gates); n≥1,770 OOS → forward slot | class verdict | 1d + forward |
| **Wave 3 — forward-only lanes & checkpoints** | | | |
| 3a | CRYPTO carry slot-5 forward paper (12 monthly marks; kill gates per §3.1) | — | 12mo wall-clock |
| 3b | Leveraged-ETF auction study (non-directional) once intraday data gate passes | directional prereg | 2–3w build + study |
| 3c | Kill-metric checkpoint cadence: each lane reports against its §3 kill metrics monthly; any fired metric executes same day | — | monthly |

**Critical path:** S0 → 1d → 2b (ETF re-quote) and 1g → 1h → 2e (FOREX). Everything else runs in parallel. Total active effort ≈ 8–11 agent-days; wall-clock is dominated by the 30-day FOREX gate and 12-month slot-5 window.

---

## 5. Explicitly killed / parked (no reopen path)

- **CRYPTO directional** — kill verdict MET (net CI [−0.66,−0.14] < 0, DSR 0.0). No short-side promotion without n≥914.
- **ETF sleeve trading** — intrabar PF 0.0796 at n=75; kill metric ALREADY FIRED. Class tradeable only as beta wrappers.
- **MUTUAL_FUND prediction lane** — closed on power grounds (untestable, not unprofitable).
- **FOREX directional** — 0/35 cells, AUC<0.5 on 8/8 pairs, gross-negative; reopen only through the §3.7 gate.
- **MEME money lane** — no payer, no reopen (gameplan rule 1).
- **COMMODITY capital** — zero allocation until n≥50 forward picks with net PF ≥1.3 and binomial p<0.05.
