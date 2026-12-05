# Swarm Follow-Up — 2026-12-05 (Phase 2: hardening tests)

6 distinct FreeLLMAPI backends (deepseek-v4.1-flash, GLM-5.3-Flash,
gemini-3.5-flash-lite, gpt-oss-120b, agnes-3.0-flash,
nvidia/nemotron-3-ultra-550b-a55b) reviewed three new measurements.

## 1. Z_FADE VIX regime diagnostic — `z_fade_vix_diagnostic.json`
| Regime | n | t | PF | comp | maxDD |
|---|---|---|---|---|---|
| VIX<25 (filter on) | 141 | 3.00 | 2.1 | +223% | −26.4% |
| VIX≥25 (stress) | 51 | −1.41 | 0.54 | −45.7% | −52.7% |
| All | 158 | 2.79 | 1.92 | +208% | −26.5% |

**Verdict (2 models): the edge is regime-conditional, not general.** VIX<25 is a
regime selector, not a risk control — the stress bucket is the honest picture
(t=−1.41, −52.7% DD). Correlated USD legs make effective n << 141.
- **Action: mandatory VIX<25 entry filter + max-DD kill-switch (e.g. halt at
  −25% from equity peak); treat VIX≥25 as a hard no-trade zone.**
- ⚠ Method note (GLM catch): n_below(141)+n_over(51)=192 ≠ n_all(158) because the
  VIX gate also masks exit bars, so straddling trades exit late. Buckets are not
  clean partitions; stress behavior is directionally correct but the exact n overlap
  is not fully isolated.

## 2. ETF momentum SPY>200dMA filter — `etf_momentum_filter_variants.json`
| Variant | n | t | PF | maxDD |
|---|---|---|---|---|
| hold42, no filter | 381 | 4.73 | 1.90 | −58.6% |
| hold42 + SPY200MA | 306 | 5.78 | 2.35 | −30.9% |
| hold60 + SPY200MA | 195 | 2.96 | 1.73 | −53.3% |
| hold84 + SPY200MA | 153 | 5.25 | 2.85 | −35.3% |

**Verdict (2 models): filter contributes but is "curve-fit-adjacent".** t 4.73→5.78
and maxDD halving are attractive, but the MA filter is a blunt instrument that also
amputates the sample; the effect may be timing-driven rather than structural.
- **Action: keep hold42 + SPY200MA (best t/DD trade-off); demand strict walk-forward
  OOS before live commitment; note base maxDD −58.6% is unacceptable uncapped.**

## 3. TA_CANDLE FDR + 40bps reprice — `tac_fdr_audit.json`
- All 13 survivors pass BH FDR q=0.10 (k_max=13, t≥3.17).
- Crypto at 40bps (2× slippage): 4/6 keep t>3 — keltner 3.58, donchian 3.30,
  bb_break 3.23, range_break 3.00; **vol_break 2.88 and mom_12 2.51 fail.**

**Verdict (2 models): FDR on 13 correlated momentum-ish patterns gives weak
protection; the t-range is spurious-adjacent without true independent OOS.**
- **Action: drop vol_break & mom_12 crypto survivors (fail 40bps gate); keep the 4
  that survive double-cost; require independent-universe OOS for the rest.**

## Consolidated recommendation (from all 6)
1. Promote nothing to live trading on backtest alone — all three candidates now have
   a measured failure mode (regime-conditional, filter-timing, or cost-sensitive).
2. Hard gates before any forward money: VIX<25 no-trade zone + max-DD kill-switch
   (Z_FADE); SPY200MA cash override (ETF mom); drop crypto vol_break/mom_12 (TA).
3. The KYT ID reconciliation + per-class cost/MTM engine work (dispatched subagents)
   must land before forward execution is meaningful.
