# Honest Direction + Magnitude ML Report

**Generated:** 2026-11-30T10:28:24.039458+00:00

**Config:** {
  "symbols": [
    "BTCUSDT",
    "ETHUSDT",
    "BNBUSDT",
    "SOLUSDT",
    "XRPUSDT",
    "ADAUSDT",
    "DOGEUSDT",
    "DOTUSDT",
    "AVAXUSDT",
    "LINKUSDT"
  ],
  "timeframe": "4h",
  "horizons_bars": [
    6,
    20
  ],
  "cost_bps_round_trip": {
    "BTCUSDT": 26.0,
    "ETHUSDT": 26.0,
    "BNBUSDT": 30.0,
    "SOLUSDT": 34.0,
    "XRPUSDT": 34.0,
    "ADAUSDT": 40.0,
    "DOGEUSDT": 40.0,
    "DOTUSDT": 40.0,
    "AVAXUSDT": 40.0,
    "LINKUSDT": 40.0
  },
  "cost_model": "ROUND_TRIP_FEE + 2*SLIPPAGE_MAP[pair] (taker both sides)",
  "n_trials_declared": 120,
  "folds": 6,
  "evaluation": "non-overlapping 6-bar block trades; equity compounded once per trade",
  "signal_rule": "symmetric: long if calibrated P(up) > 0.5 else short (long/short legs reported separately)"
}

**Leakage Tests:** {
  "L8a_train_on_future": true,
  "L8b_shuffle_future": true,
  "L1_feat_no_future": true,
  "L2_label_no_barT": true,
  "L3_purge_gap": true,
  "L4_scaler_train_only": true,
  "L5_loader_dedup": true,
  "L6_funding_ffill": true,
  "L7_pit_universe": true,
  "all_pass": true
}

## BTCUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.8185 (CI95: 0.7955-0.8410)
- PR-AUC: 0.0000 (base: 0.1802)
- Base rate UP-vs-not: 0.1802; majority-class acc (always NOT-UP): 0.8198; predicted-UP share: 0.0032
- Net Expectancy: -23.28 bps/trade
- Block trades (non-overlapping, n=2052): hit=0.4298, total=-99.60%, maxDD=-99.8%, Sharpe=-1.66, t=-3.92
- Folds Positive: 1/6

**Magnitude H=6:** MAE=186.34, R²=-0.0099
**Magnitude H=20:** MAE=360.29, R²=-0.0360

**Significance:** DSR=0.0000, BH pass=0/1

**Per Fold:**
- Fold 0: acc=0.8331, net(long-only)=0.0 bps, net(sym)=-15.8 bps over 422 trades
- Fold 1: acc=0.7606, net(long-only)=-120.0 bps, net(sym)=-48.8 bps over 422 trades
- Fold 2: acc=0.8012, net(long-only)=0.0 bps, net(sym)=-38.8 bps over 422 trades
- Fold 3: acc=0.8434, net(long-only)=0.0 bps, net(sym)=-12.0 bps over 422 trades
- Fold 4 [BEAR]: acc=0.8598, net(long-only)=0.0 bps, net(sym)=2.6 bps over 364 trades

---

## ETHUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.8027 (CI95: 0.7788-0.8249)
- PR-AUC: 0.0000 (base: 0.1686)
- Base rate UP-vs-not: 0.1686; majority-class acc (always NOT-UP): 0.8314; predicted-UP share: 0.0798
- Net Expectancy: -10.89 bps/trade
- Block trades (non-overlapping, n=2052): hit=0.4518, total=-97.24%, maxDD=-98.9%, Sharpe=-0.57, t=-1.36
- Folds Positive: 1/6

**Magnitude H=6:** MAE=254.47, R²=0.0011
**Magnitude H=20:** MAE=488.58, R²=-0.0007

**Significance:** DSR=0.0000, BH pass=0/1

**Per Fold:**
- Fold 0: acc=0.8312, net(long-only)=85.5 bps, net(sym)=-9.5 bps over 422 trades
- Fold 1: acc=0.6544, net(long-only)=12.1 bps, net(sym)=-12.1 bps over 422 trades
- Fold 2: acc=0.8170, net(long-only)=0.0 bps, net(sym)=-31.7 bps over 422 trades
- Fold 3: acc=0.8422, net(long-only)=0.0 bps, net(sym)=-4.2 bps over 422 trades
- Fold 4 [BEAR]: acc=0.8790, net(long-only)=0.0 bps, net(sym)=5.2 bps over 364 trades

---

## BNBUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.8332 (CI95: 0.8107-0.8549)
- PR-AUC: 0.0000 (base: 0.1668)
- Base rate UP-vs-not: 0.1668; majority-class acc (always NOT-UP): 0.8332; predicted-UP share: 0.0000
- Net Expectancy: -27.60 bps/trade
- Block trades (non-overlapping, n=2052): hit=0.4288, total=-99.86%, maxDD=-99.9%, Sharpe=-1.77, t=-4.19
- Folds Positive: 0/6

**Magnitude H=6:** MAE=221.69, R²=-0.1229
**Magnitude H=20:** MAE=477.56, R²=-0.5837

**Significance:** DSR=0.0000, BH pass=0/1

**Per Fold:**
- Fold 0: acc=0.8454, net(long-only)=0.0 bps, net(sym)=-23.9 bps over 422 trades
- Fold 1: acc=0.8075, net(long-only)=0.0 bps, net(sym)=-45.0 bps over 422 trades
- Fold 2: acc=0.8091, net(long-only)=0.0 bps, net(sym)=-40.9 bps over 422 trades
- Fold 3: acc=0.8367, net(long-only)=0.0 bps, net(sym)=-16.1 bps over 422 trades
- Fold 4 [BEAR]: acc=0.8726, net(long-only)=0.0 bps, net(sym)=-9.5 bps over 364 trades

---

## SOLUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.8241 (CI95: 0.8018-0.8483)
- PR-AUC: 0.0000 (base: 0.1713)
- Base rate UP-vs-not: 0.1713; majority-class acc (always NOT-UP): 0.8287; predicted-UP share: 0.0077
- Net Expectancy: -23.59 bps/trade
- Block trades (non-overlapping, n=1876): hit=0.4733, total=-99.89%, maxDD=-100.0%, Sharpe=-0.90, t=-2.04
- Folds Positive: 1/6

**Magnitude H=6:** MAE=351.37, R²=-0.0520
**Magnitude H=20:** MAE=675.17, R²=-0.0683

**Significance:** DSR=0.0000, BH pass=0/1

**Per Fold:**
- Fold 0: acc=0.8238, net(long-only)=0.0 bps, net(sym)=-21.3 bps over 378 trades
- Fold 1: acc=0.7947, net(long-only)=0.0 bps, net(sym)=-83.6 bps over 378 trades
- Fold 2: acc=0.8123, net(long-only)=0.0 bps, net(sym)=-38.9 bps over 378 trades
- Fold 3: acc=0.8339, net(long-only)=-60.7 bps, net(sym)=-16.7 bps over 378 trades
- Fold 4 [BEAR]: acc=0.8571, net(long-only)=0.0 bps, net(sym)=45.0 bps over 364 trades

---

## XRPUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.8011 (CI95: 0.7772-0.8235)
- PR-AUC: 0.0000 (base: 0.1839)
- Base rate UP-vs-not: 0.1839; majority-class acc (always NOT-UP): 0.8161; predicted-UP share: 0.0270
- Net Expectancy: -32.28 bps/trade
- Block trades (non-overlapping, n=2052): hit=0.4547, total=-99.98%, maxDD=-100.0%, Sharpe=-1.50, t=-3.56
- Folds Positive: 0/6

**Magnitude H=6:** MAE=272.36, R²=-0.0025
**Magnitude H=20:** MAE=504.88, R²=-0.0116

**Significance:** DSR=0.0000, BH pass=0/1

**Per Fold:**
- Fold 0: acc=0.8252, net(long-only)=0.0 bps, net(sym)=-19.4 bps over 422 trades
- Fold 1: acc=0.8008, net(long-only)=-170.0 bps, net(sym)=-45.8 bps over 422 trades
- Fold 2: acc=0.7732, net(long-only)=0.0 bps, net(sym)=-72.5 bps over 422 trades
- Fold 3: acc=0.7751, net(long-only)=-55.8 bps, net(sym)=-11.4 bps over 422 trades
- Fold 4 [BEAR]: acc=0.8361, net(long-only)=0.0 bps, net(sym)=-9.2 bps over 364 trades

---

## ADAUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.8328 (CI95: 0.8107-0.8549)
- PR-AUC: 0.0000 (base: 0.1636)
- Base rate UP-vs-not: 0.1636; majority-class acc (always NOT-UP): 0.8364; predicted-UP share: 0.0041
- Net Expectancy: -23.23 bps/trade
- Block trades (non-overlapping, n=2052): hit=0.4654, total=-99.91%, maxDD=-100.0%, Sharpe=-0.97, t=-2.30
- Folds Positive: 2/6

**Magnitude H=6:** MAE=319.48, R²=-0.0158
**Magnitude H=20:** MAE=606.72, R²=-0.0656

**Significance:** DSR=0.0000, BH pass=0/1

**Per Fold:**
- Fold 0: acc=0.8292, net(long-only)=-37.8 bps, net(sym)=-18.4 bps over 422 trades
- Fold 1: acc=0.8256, net(long-only)=0.0 bps, net(sym)=-45.0 bps over 422 trades
- Fold 2: acc=0.8130, net(long-only)=0.0 bps, net(sym)=-56.1 bps over 422 trades
- Fold 3: acc=0.8347, net(long-only)=-92.5 bps, net(sym)=1.0 bps over 422 trades
- Fold 4 [BEAR]: acc=0.8662, net(long-only)=0.0 bps, net(sym)=6.4 bps over 364 trades

---

## DOGEUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.8265 (CI95: 0.8023-0.8493)
- PR-AUC: 0.0000 (base: 0.1735)
- Base rate UP-vs-not: 0.1735; majority-class acc (always NOT-UP): 0.8265; predicted-UP share: 0.0000
- Net Expectancy: -31.66 bps/trade
- Block trades (non-overlapping, n=2052): hit=0.4532, total=-99.99%, maxDD=-100.0%, Sharpe=-1.27, t=-3.00
- Folds Positive: 0/6

**Magnitude H=6:** MAE=329.83, R²=-0.0171
**Magnitude H=20:** MAE=635.44, R²=-0.0662

**Significance:** DSR=0.0000, BH pass=0/1

**Per Fold:**
- Fold 0: acc=0.8359, net(long-only)=0.0 bps, net(sym)=-28.4 bps over 422 trades
- Fold 1: acc=0.8178, net(long-only)=0.0 bps, net(sym)=-53.2 bps over 422 trades
- Fold 2: acc=0.7890, net(long-only)=0.0 bps, net(sym)=-55.5 bps over 422 trades
- Fold 3: acc=0.8497, net(long-only)=0.0 bps, net(sym)=-4.1 bps over 422 trades
- Fold 4 [BEAR]: acc=0.8425, net(long-only)=0.0 bps, net(sym)=-14.7 bps over 364 trades

---

## DOTUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.8159 (CI95: 0.7930-0.8381)
- PR-AUC: 0.0000 (base: 0.1474)
- Base rate UP-vs-not: 0.1474; majority-class acc (always NOT-UP): 0.8526; predicted-UP share: 0.0461
- Net Expectancy: -28.95 bps/trade
- Block trades (non-overlapping, n=1868): hit=0.4641, total=-99.92%, maxDD=-99.9%, Sharpe=-1.29, t=-2.92
- Folds Positive: 0/6

**Magnitude H=6:** MAE=302.22, R²=-0.0204
**Magnitude H=20:** MAE=571.51, R²=-0.0614

**Significance:** DSR=0.0000, BH pass=0/1

**Per Fold:**
- Fold 0: acc=0.8598, net(long-only)=0.0 bps, net(sym)=-28.5 bps over 376 trades
- Fold 1: acc=0.8200, net(long-only)=0.0 bps, net(sym)=-40.8 bps over 376 trades
- Fold 2: acc=0.8271, net(long-only)=0.0 bps, net(sym)=-29.9 bps over 376 trades
- Fold 3: acc=0.8501, net(long-only)=0.0 bps, net(sym)=-5.6 bps over 376 trades
- Fold 4 [BEAR]: acc=0.7196, net(long-only)=-141.6 bps, net(sym)=-40.2 bps over 364 trades

---

## AVAXUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.8169 (CI95: 0.7929-0.8403)
- PR-AUC: 0.0000 (base: 0.1784)
- Base rate UP-vs-not: 0.1784; majority-class acc (always NOT-UP): 0.8216; predicted-UP share: 0.0094
- Net Expectancy: -26.81 bps/trade
- Block trades (non-overlapping, n=1840): hit=0.4592, total=-99.93%, maxDD=-100.0%, Sharpe=-1.03, t=-2.31
- Folds Positive: 1/6

**Magnitude H=6:** MAE=353.38, R²=-0.0363
**Magnitude H=20:** MAE=669.26, R²=-0.0641

**Significance:** DSR=0.0000, BH pass=0/1

**Per Fold:**
- Fold 0: acc=0.7932, net(long-only)=0.0 bps, net(sym)=-27.8 bps over 369 trades
- Fold 1: acc=0.8126, net(long-only)=-697.4 bps, net(sym)=-74.3 bps over 369 trades
- Fold 2: acc=0.8009, net(long-only)=0.0 bps, net(sym)=-32.9 bps over 369 trades
- Fold 3: acc=0.8333, net(long-only)=-99.6 bps, net(sym)=-21.9 bps over 369 trades
- Fold 4 [BEAR]: acc=0.8447, net(long-only)=0.0 bps, net(sym)=23.5 bps over 364 trades

---

## LINKUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.7979 (CI95: 0.7745-0.8194)
- PR-AUC: 0.0000 (base: 0.1705)
- Base rate UP-vs-not: 0.1705; majority-class acc (always NOT-UP): 0.8295; predicted-UP share: 0.0615
- Net Expectancy: -29.78 bps/trade
- Block trades (non-overlapping, n=2052): hit=0.4596, total=-99.97%, maxDD=-100.0%, Sharpe=-1.25, t=-2.97
- Folds Positive: 0/6

**Magnitude H=6:** MAE=331.10, R²=-0.0077
**Magnitude H=20:** MAE=611.20, R²=-0.0248

**Significance:** DSR=0.0000, BH pass=0/1

**Per Fold:**
- Fold 0: acc=0.7665, net(long-only)=-28.9 bps, net(sym)=-18.0 bps over 422 trades
- Fold 1: acc=0.8024, net(long-only)=0.0 bps, net(sym)=-58.9 bps over 422 trades
- Fold 2: acc=0.8016, net(long-only)=0.0 bps, net(sym)=-50.9 bps over 422 trades
- Fold 3: acc=0.8272, net(long-only)=37.0 bps, net(sym)=-7.4 bps over 422 trades
- Fold 4 [BEAR]: acc=0.7909, net(long-only)=-69.2 bps, net(sym)=-11.2 bps over 364 trades

---

