#!/usr/bin/env python3
"""Identity test on the HAR-3 vol forecast used by vol_direction_overlay.py.

WHY
---
H-266 was retracted on 2026-12-01 because its label was ``rv20.shift(+h)``: the
target was the past, so a one-line ``rv20.diff() < 0`` scored AUC 1.000 against
its own tape and 0.48 against a genuine forward label. Copilot's retraction note
is right, and the instrument it used is the right one.

So I applied the same instrument to my own HAR claim. Two things came out.

1. The label is CLEAN. ``har_fc()`` trains on pairs (features from <= k-1,
   target h[k]) and predicts the bar after the as-of date. There is no shift bug,
   and the exact-identity test (mean |fc - same_bar| < 1e-9) is False.

2. The forecast is a NOWCAST in substance. Regressing the forecast jointly on
   the same-bar and next-bar realised vol gives b_same = +0.9449 and
   b_next = +0.0546: 94.5% of it is today's realised vol. That is why the estate
   keeps finding that "HAR loses to a trailing 20-bar std" - it *is* the trailing
   vol, with a rounding error of new information.

3. The correlation form of the identity test does not work on a persistent
   series. corr(fc, same_bar) = 0.9995 and corr(fc, next_bar) = 0.9931, but
   corr(same_bar, next_bar) = 0.9928 is the ceiling - realised vol predicts
   itself. On H-266's near-deterministic label the correlation test was
   decisive; on vol it cannot separate a nowcast from a forecast. The joint
   regression can, and that is the test to standardise on.

Usage
    python3 tools/research/har_label_identity.py
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import yfinance as yf

MIN_TRAIN = 250


def main() -> int:
    px = yf.Ticker("^GSPC").history(period="20y", interval="1d", auto_adjust=True)["Close"]
    px.index = px.index.tz_localize(None)
    lr = np.log(px).diff()
    rv20 = lr.rolling(20).std() * math.sqrt(252) * 100
    vol = (rv20 / 100.0).dropna()
    hist = vol.to_numpy()
    hist_idx = vol.index

    def har_fc(asof) -> float:
        h = hist[hist_idx <= asof]
        if len(h) < MIN_TRAIN:
            return float("nan")
        n = len(h)

        def terms(k):
            return np.array([1.0, h[k - 1],
                             h[max(0, k - 5):k - 1].mean(),
                             h[max(0, k - 22):k - 5].mean()])

        X = np.vstack([terms(k) for k in range(MIN_TRAIN, n)])
        Y = h[MIN_TRAIN:n]
        beta, *_ = np.linalg.lstsq(X, Y, rcond=None)
        return max(float(terms(n) @ beta), 1e-3)

    rows = []
    for i in range(MIN_TRAIN + 5, len(vol) - 2, 5):
        fc = har_fc(hist_idx[i])
        if not np.isfinite(fc):
            continue
        rows.append({"same_bar": hist[i], "next_bar": hist[i + 1], "fc": fc})

    d = pd.DataFrame(rows)
    print(f"n = {len(d)} forecasts")
    print(f"corr(same_bar, next_bar) = {d.same_bar.corr(d.next_bar):.4f}  <- the ceiling")
    print(f"corr(fc, same_bar RV)    = {d.fc.corr(d.same_bar):.4f}")
    print(f"corr(fc, next_bar RV)    = {d.fc.corr(d.next_bar):.4f}")
    print(f"mean |fc - same_bar| = {(d.fc - d.same_bar).abs().mean():.4f}")
    print(f"mean |fc - next_bar| = {(d.fc - d.next_bar).abs().mean():.4f}")

    X = np.column_stack([np.ones(len(d)), d.same_bar, d.next_bar])
    b, *_ = np.linalg.lstsq(X, d.fc.to_numpy(), rcond=None)
    print(f"fc ~ 1 + same_bar + next_bar:  b_same = {b[1]:+.4f}   b_next = {b[2]:+.4f}")

    ident = (d.fc - d.same_bar).abs().mean() < 1e-9
    print(f"exact identity with same_bar: {ident}  -> label {'LEAKS' if ident else 'is clean'}")
    print(f"nowcast in substance (b_same >> b_next): {b[1] > 10 * max(b[2], 0)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
