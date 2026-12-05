# Validation Summary — 2026-12-05

Generated: 2026-12-05 ~11:45 UTC (subagent T5.1–T5.3)
Repo: `eltonaguiar/findtorontoevents_antigravity.ca` (main)
Scope: forward-test registry health, Actions workflow run status, deploy verification.

## 1. Forward tests — active registry (source: `docs/strategy_hub/forward_progress.json`, generated 2026-12-05T11:28:43Z via `tools/hub_prereg_forward.py`)

6 tests are registered and actively tracked. All are in their early window (opened 1–2 trading days ago), so **0 closed trades** have accrued yet; none have failed a gate, none have errors. Verdicts are `INSUFFICIENT_N` by design until `min_n=100` closed forward trades accumulate.

| ID | Family | Asset | Universe | Fwd start | Days open | Closed n (min 100) | Verdict |
|----|--------|-------|----------|-----------|-----------|--------------------|---------|
| PR-2026-12-03-01 | z_fade | FOREX | AUDUSD/EURUSD/GBPUSD/NZDUSD/USDCAD/USDCHF/USDJPY | 2026-12-03 | 2 | 0 | INSUFFICIENT_N |
| PR-2026-12-03-02 | z_fade | FOREX | same | 2026-12-03 | 2 | 0 | INSUFFICIENT_N |
| KYT-01 | kyt_breakout | CRYPTO | BTC-USD/ETH-USD/SOL-USD | 2026-12-04 | 1 | 0 | INSUFFICIENT_N |
| KYT-02 | kyt_breakout | CRYPTO | BTC-USD/ETH-USD/SOL-USD | 2026-12-04 | 1 | 0 | INSUFFICIENT_N |
| KYT-03 | kyt_breakout | CRYPTO | BTC-USD/ETH-USD/SOL-USD | 2026-12-04 | 1 | 0 | INSUFFICIENT_N |
| KYT-04 | kyt_breakout | CRYPTO | BTC-USD/ETH-USD/SOL-USD | 2026-12-04 | 1 | 0 | INSUFFICIENT_N |

Gate criteria (selection expectations, not evidence): PR-01/02: min_n 100, PF≥1.2, |t|≥2.24 (family α 0.05/2). KYT-01…04: min_n 100, PF≥1.2, |t|≥3.02 (H-301 Bonferroni bar over 146 cells, α 0.05 two-sided).

Expected (selection) stats: PR-01 n=145 t=2.66 PF=1.91; PR-02 n=178 t=2.58 PF=1.80; KYT-01 n=289 t=4.84 PF=2.31; KYT-02 n=273 t=4.66 PF=2.40; KYT-03 n=246 t=4.70 PF=2.48; KYT-04 n=157 t=4.12 PF=2.77.

Note on `docs/strategy_hub/forward_tests/` directory: contains two manifest drafts (`KYT-01.json`, `KYT-02.json`) whose specs (S1_mega_rsi30_20d EQUITY; CRYPTO_BB_BREAKOUT) differ from the live registry entries with the same IDs (kyt_breakout crypto family). The registry is the authoritative live state; the static manifests appear stale and should be reconciled when the next KYT batch is drafted.

## 2. Forward-test / validation workflow health (main branch)

All forward-test and validation workflows are enabled, on schedule, and their most recent runs succeeded:

| Workflow | Schedule | Latest run (UTC) | Result |
|----------|----------|------------------|--------|
| Strategy Forward Tester (`strategy-forward-tester.yml`) | every 2h (:47) | 2026-12-05 10:48 | success (1m1s) |
| Forward Test – Strategy Validation (`forward_test.yml`) | schedule | 2026-12-05 10:23 | success (4m17s) |
| Rapid Validation Engine (`rapid-validation-CLAUDECODE_Feb152026.yml`) | every 4h | 2026-12-05 08:22 | success (31s) |
| Forward-Test New Strategies Tracker (`forward-test-new-strategies.yml`) | schedule | 2026-12-05 06:46 | success (58s) |
| [torontoevent.net] Rapid Validation Engine (`torontoevent-rapid-validation.yml`) | hourly | 2026-12-05 11:00 | success (38s) |
| Baby Strat Real Forward Monitor (`baby-strat-forward-paper.yml`) | schedule | 2026-12-05 10:28 | success (34m2s) |
| Copy Trader Forward Test | schedule | 2026-12-05 11:36 | success |
| Forward Trade Tracking v2 (`forward-tracking-v2.yml`) | schedule | 2026-12-05 11:30 | success |
| Test Portfolios – Hourly Strategy Validation | schedule | 2026-12-05 11:21 | success |
| QA Market Validation (`qa-market-validation.yml`) | schedule | 2026-12-05 11:17 | success |
| ML Battleground System F (Claws of Doom) | schedule | 2026-12-05 11:34 | success |

The forward-progress page/registry is being refreshed on cadence (last stamp 11:28:43Z matches the scheduled tracker runs above).

## 3. Deploy verification

Deploy workflows on main are succeeding. Latest completed deploys:

| Workflow | Started (UTC) | Result |
|----------|---------------|--------|
| Deploy Competition to Live Site | 2026-12-05 11:32 | success |
| [torontoevent.net] Deploy Rise of the Claw | 2026-12-05 11:39:47 | success |
| Deploy FindCryptoPairs to FTP | 2026-12-05 11:41 | success |
| pages build and deployment | 2026-12-05 11:26 | success |

(The cancelled Rise-of-the-Claw rows earlier in the list are the same workflow's superseded runs — concurrency `cancel-in-progress` — with the latest superseding run completing successfully.)

**Post-push caveat (discovered after this report was first written):** the push of this report's commit (`62785d67`) triggered `Deploy Competition to Live Site` against the new head, which **failed twice** (original + rerun) with `530 Login authentication failed` on the FTP step — a broken/rotated FTP credential in that workflow's secrets, unrelated to the commit content (docs-only). Other deploy workflows on nearby heads succeeded (`[torontoevent.net] Deploy Rise of the Claw` 11:39:47, `Deploy FindCryptoPairs to FTP` 11:41). Same workflow succeeded earlier at 11:24/11:32. The FTP condition was **transient**: the next run of the same workflow (11:53, head `ec04781b`) completed success. **Status: main updated; deploys green on latest head.**

## 4. Verdict

- Forward tests: **all 6 registered tests are running/tracked**; none blocked, none errored, all awaiting their first closed trades (expected to need ~100 each; earliest opened 2026-12-03).
- Validation/forward workflows: **all green** on main.
- Deploy: **verified succeeding** on main.
- Hub updates / submissions / forward-test manifests: committed on main (see git log 2026-12-04→05, incl. KYT manifests in `20c0266`).
