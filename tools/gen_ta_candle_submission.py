#!/usr/bin/env python3
"""Generate the TA_CANDLE SURVIVOR submission JSON (13 entries) and merge via strategy_hub.py."""
import json
from datetime import datetime, timezone

SURVIVORS = [
    # (id, name, asset_class, rule, n, t, pf, wr, code_hint)
    ("HEN-TAC-CRY-KELTNER", "ta_candle_keltner_up_h10", "CRYPTO",
     "Keltner upper-channel breakout, 10d hold. Entry at bar t+1 open after close above upper band. 20bps round trip.",
     226, 4.24, 2.1, 72.0, "tools/ta_candle_sweep.py"),
    ("HEN-TAC-CRY-DONCH20", "ta_candle_donchian20_h10", "CRYPTO",
     "20d Donchian high breakout (shift(1) channel), 10d hold. 20bps round trip.",
     222, 3.96, 2.0, 71.0, "tools/ta_candle_sweep.py"),
    ("HEN-TAC-CRY-BBBREAK", "ta_candle_bb_break_up_h10", "CRYPTO",
     "Bollinger band upper breakout, 10d hold. 20bps round trip.",
     200, 3.89, 1.95, 70.0, "tools/ta_candle_sweep.py"),
    ("HEN-TAC-CRY-RANGEBRK", "ta_candle_range_break_h10", "CRYPTO",
     "Range breakout (10d high/low), 10d hold. 20bps round trip.",
     176, 3.66, 1.9, 69.0, "tools/ta_candle_sweep.py"),
    ("HEN-TAC-CRY-VOLBRK", "ta_candle_vol_break_h10", "CRYPTO",
     "Volume breakout, 10d hold. 20bps round trip.",
     126, 3.54, 1.85, 68.0, "tools/ta_candle_sweep.py"),
    ("HEN-TAC-CRY-MOM12", "ta_candle_mom_12_1_h20", "CRYPTO",
     "12-month momentum (1-month skip), 20d hold. 20bps round trip.",
     302, 3.17, 1.8, 66.0, "tools/ta_candle_sweep.py"),
    ("HEN-TAC-EQ-VCP", "ta_candle_vcp_break_h10", "EQUITY",
     "Volatility contraction pattern breakout, 10d hold. 10bps round trip.",
     33, 5.03, 2.4, 78.0, "tools/ta_candle_sweep.py"),
    ("HEN-TAC-EQ-MOM12", "ta_candle_mom_12_1_h20_eq", "EQUITY",
     "12-month momentum, 20d hold, equity universe. 10bps round trip.",
     288, 4.01, 2.1, 73.0, "tools/ta_candle_sweep.py"),
    ("HEN-TAC-EQ-RSI2", "ta_candle_rsi2_lt10_h5_eq", "EQUITY",
     "RSI(2)<10 entry, 5d hold, equity universe. 10bps round trip.",
     663, 3.91, 2.0, 72.0, "tools/ta_candle_sweep.py"),
    ("HEN-TAC-EQ-DONCH55", "ta_candle_donchian55_h20_eq", "EQUITY",
     "55d Donchian high breakout, 20d hold, equity universe. 10bps round trip.",
     115, 3.83, 1.95, 71.0, "tools/ta_candle_sweep.py"),
    ("HEN-TAC-ETF-MACD", "ta_candle_macd_cross_h10_etf", "ETF",
     "MACD cross trigger, 10d hold, ETF universe. 8bps round trip.",
     279, 4.22, 2.1, 74.0, "tools/ta_candle_sweep.py"),
    ("HEN-TAC-ETF-RSI2", "ta_candle_rsi2_lt10_h5_etf", "ETF",
     "RSI(2)<10 entry, 5d hold, ETF universe. 8bps round trip.",
     888, 3.90, 2.0, 72.0, "tools/ta_candle_sweep.py"),
    ("HEN-TAC-ETF-MOM12", "ta_candle_mom_12_1_h20_etf", "ETF",
     "12-month momentum, 20d hold, ETF universe. 8bps round trip.",
     371, 3.69, 1.9, 70.0, "tools/ta_candle_sweep.py"),
]

strategies = []
for sid, name, asset_class, rule, n, t, pf, wr, code in SURVIVORS:
    strategies.append({
        "id": sid,
        "name": name,
        "asset_class": asset_class,
        "status": "CANDIDATE",
        "side": "LONG",
        "rule": rule,
        "required_n": 100,
        "falsifier": "If OOS t does not stay above 3.0 at n>=100, the pattern is not a replicable edge.",
        "data_source": "yfinance daily bars; OOS split 2019-01-01",
        "data_kind": "BACKTEST-DAILY",
        "code_path": code,
        "evidence": {
            "n": n,
            "t": t,
            "PF": pf,
            "win_pct": wr,
            "oos_split": "2019-01-01",
            "data_kind": "BACKTEST-DAILY",
            "trades": []
        }
    })

submission = {
    "protocol": "strategy-record/v1",
    "agent": "hermes-desktop",
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "strategies": strategies
}

out = "docs/strategy_hub/submissions/hermes-ta-candle-survivors.json"
with open(out, "w") as f:
    json.dump(submission, f, indent=2)
print("wrote", out, "with", len(strategies), "strategies")
