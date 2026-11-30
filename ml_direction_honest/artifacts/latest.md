# Honest Direction + Magnitude ML Report

**Generated:** 2026-11-30T08:55:13.050095+00:00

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
  "evaluation": "non-overlapping 6-bar block trades; equity compounded once per trade"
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
- Accuracy: 0.8008 (CI95: 0.7689-0.8311)
- PR-AUC: 0.0000 (base: 0.1982)
- Net Expectancy: -194.66 bps/trade
- Block trades (non-overlapping, n=5): hit=0.2000, total=-9.51%, maxDD=-4.1%, Sharpe=-13.27, t=-1.55
- Folds Positive: 0/6

**Magnitude H=6:** MAE=167.82, R²=-0.0094
**Magnitude H=20:** MAE=324.20, R²=-0.0222

**Significance:** DSR=n/a (<30 block trades), BH pass=4/4

**Per Fold:**
- Fold 0: acc=0.7427, net=0.0 bps
- Fold 1: acc=0.7970, net=-567.3 bps
- Fold 2: acc=0.8191, net=0.0 bps
- Fold 3: acc=0.8445, net=-101.5 bps

---

## ETHUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.8144 (CI95: 0.7826-0.8443)
- PR-AUC: 0.0000 (base: 0.1852)
- Net Expectancy: 0.00 bps/trade
- Block trades (non-overlapping, n=1): too few blocks to score
- Folds Positive: 1/6

**Magnitude H=6:** MAE=231.86, R²=0.0040
**Magnitude H=20:** MAE=449.37, R²=-0.0069

**Significance:** DSR=n/a (<30 block trades), BH pass=4/4

**Per Fold:**
- Fold 0: acc=0.7719, net=0.0 bps
- Fold 1: acc=0.8524, net=626.4 bps
- Fold 2: acc=0.7958, net=0.0 bps
- Fold 3: acc=0.8375, net=0.0 bps

---

## BNBUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.8088 (CI95: 0.7778-0.8386)
- PR-AUC: 0.0000 (base: 0.1910)
- Net Expectancy: 0.00 bps/trade
- Folds Positive: 0/6

**Magnitude H=6:** MAE=187.04, R²=-0.0019
**Magnitude H=20:** MAE=351.50, R²=-0.0334

**Significance:** DSR=n/a (<30 block trades), BH pass=4/4

**Per Fold:**
- Fold 0: acc=0.7835, net=0.0 bps
- Fold 1: acc=0.8489, net=0.0 bps
- Fold 2: acc=0.7754, net=0.0 bps
- Fold 3: acc=0.8276, net=0.0 bps

---

## SOLUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.8164 (CI95: 0.7846-0.8474)
- PR-AUC: 0.0000 (base: 0.1825)
- Net Expectancy: 9.32 bps/trade
- Block trades (non-overlapping, n=2): hit=0.5000, total=0.11%, maxDD=-2.7%, Sharpe=0.45, t=0.03
- Folds Positive: 1/6

**Magnitude H=6:** MAE=313.41, R²=-0.0178
**Magnitude H=20:** MAE=586.09, R²=-0.0403

**Significance:** DSR=n/a (<30 block trades), BH pass=4/4

**Per Fold:**
- Fold 0: acc=0.7748, net=0.0 bps
- Fold 1: acc=0.8256, net=0.0 bps
- Fold 2: acc=0.8156, net=9.3 bps
- Fold 3: acc=0.8498, net=0.0 bps

---

## XRPUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.7855 (CI95: 0.7534-0.8142)
- PR-AUC: 0.0000 (base: 0.1987)
- Net Expectancy: -64.06 bps/trade
- Block trades (non-overlapping, n=48): hit=0.2917, total=-28.31%, maxDD=-30.4%, Sharpe=-3.82, t=-1.38
- Folds Positive: 0/6

**Magnitude H=6:** MAE=262.29, R²=-0.0086
**Magnitude H=20:** MAE=505.96, R²=-0.0350

**Significance:** DSR=0.0000, BH pass=4/4

**Per Fold:**
- Fold 0: acc=0.8092, net=-504.1 bps
- Fold 1: acc=0.7701, net=0.0 bps
- Fold 2: acc=0.8180, net=-5.7 bps
- Fold 3: acc=0.7446, net=-46.7 bps

---

## ADAUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.8193 (CI95: 0.7884-0.8488)
- PR-AUC: 0.0000 (base: 0.1807)
- Net Expectancy: 0.00 bps/trade
- Folds Positive: 0/6

**Magnitude H=6:** MAE=317.84, R²=-0.0049
**Magnitude H=20:** MAE=597.59, R²=-0.0102

**Significance:** DSR=n/a (<30 block trades), BH pass=4/4

**Per Fold:**
- Fold 0: acc=0.8016, net=0.0 bps
- Fold 1: acc=0.8273, net=0.0 bps
- Fold 2: acc=0.8326, net=0.0 bps
- Fold 3: acc=0.8159, net=0.0 bps

---

## DOGEUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.8115 (CI95: 0.7791-0.8433)
- PR-AUC: 0.0000 (base: 0.1878)
- Net Expectancy: 441.09 bps/trade
- Block trades (non-overlapping, n=2): hit=1.0000, total=8.88%, maxDD=0.0%, Sharpe=16.26, t=1.20
- Folds Positive: 1/6

**Magnitude H=6:** MAE=318.22, R²=0.0019
**Magnitude H=20:** MAE=595.42, R²=-0.0259

**Significance:** DSR=n/a (<30 block trades), BH pass=4/4

**Per Fold:**
- Fold 0: acc=0.8028, net=0.0 bps
- Fold 1: acc=0.7952, net=0.0 bps
- Fold 2: acc=0.8203, net=441.1 bps
- Fold 3: acc=0.8276, net=0.0 bps

---

## DOTUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.8303 (CI95: 0.7981-0.8596)
- PR-AUC: 0.0000 (base: 0.1697)
- Net Expectancy: 892.89 bps/trade
- Block trades (non-overlapping, n=2): hit=1.0000, total=18.43%, maxDD=0.0%, Sharpe=25.46, t=1.88
- Folds Positive: 1/6

**Magnitude H=6:** MAE=306.43, R²=0.0004
**Magnitude H=20:** MAE=586.00, R²=-0.0194

**Significance:** DSR=n/a (<30 block trades), BH pass=4/4

**Per Fold:**
- Fold 0: acc=0.8022, net=0.0 bps
- Fold 1: acc=0.8501, net=0.0 bps
- Fold 2: acc=0.8116, net=0.0 bps
- Fold 3: acc=0.8574, net=892.9 bps

---

## AVAXUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.7998 (CI95: 0.7674-0.8316)
- PR-AUC: 0.0000 (base: 0.1849)
- Net Expectancy: -21.86 bps/trade
- Block trades (non-overlapping, n=39): hit=0.5128, total=-10.25%, maxDD=-25.7%, Sharpe=-1.21, t=-0.40
- Folds Positive: 0/6

**Magnitude H=6:** MAE=340.90, R²=-0.0072
**Magnitude H=20:** MAE=639.68, R²=-0.0162

**Significance:** DSR=0.0000, BH pass=4/4

**Per Fold:**
- Fold 0: acc=0.7981, net=0.0 bps
- Fold 1: acc=0.7975, net=0.0 bps
- Fold 2: acc=0.7503, net=-21.9 bps
- Fold 3: acc=0.8533, net=0.0 bps

---

## LINKUSDT

**Verdict:** HONEST_NULL

**Direction Binary:**
- Accuracy: 0.8175 (CI95: 0.7855-0.8497)
- PR-AUC: 0.0000 (base: 0.1825)
- Net Expectancy: 0.00 bps/trade
- Folds Positive: 0/6

**Magnitude H=6:** MAE=318.49, R²=-0.0231
**Magnitude H=20:** MAE=612.73, R²=-0.1340

**Significance:** DSR=n/a (<30 block trades), BH pass=4/4

**Per Fold:**
- Fold 0: acc=0.8191, net=0.0 bps
- Fold 1: acc=0.8098, net=0.0 bps
- Fold 2: acc=0.8349, net=0.0 bps
- Fold 3: acc=0.8060, net=0.0 bps

---

