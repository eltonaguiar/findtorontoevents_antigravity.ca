# hmm_regime.py - Detect market regime using HMM on SPY/VIX data
# Run daily via cron/batch or GitHub Actions
# Requirements: pip install yfinance numpy hmmlearn requests
#
# NOTE: The lm_market_regime table already exists with a RICHER schema
# managed by the worldclass regime detection system. This script UPDATES
# the existing row via API (ingest_regime) rather than direct DB.
# Columns: date, hmm_regime, hmm_confidence, vix_level, created_at

import yfinance as yf
import numpy as np
import datetime
import os
import sys

# 2026-12-10: the imports below are relative first. Two failures came from the old absolute form:
#
# 1. `from utils import post_to_api` raised "ImportError: cannot import name 'post_to_api' from
#    'utils' (.../utils/__init__.py)" whenever pytest had already imported the repo-root `utils`
#    package - sys.modules is consulted before sys.path, so prepending this directory could not
#    displace it. The relative import resolves against this package and is immune to that.
# 2. `sys.path.insert(0, <scripts dir>)` (removed here) polluted the whole pytest session: once
#    scripts/ sat at sys.path[0], later modules doing `from config import DATA_DIR` resolved to
#    scripts/config.py (API keys) instead of alpha_engine/config.py, and four test modules failed
#    collection. Python already puts a script's own directory on sys.path, so the insert was only
#    ever needed for the absolute-import case, which the fallback below still covers.
try:
    from .utils import post_to_api, call_api
    from .config import API_BASE, ADMIN_KEY
except ImportError:
    from utils import post_to_api, call_api
    from config import API_BASE, ADMIN_KEY

def fetch_data(ticker, period='1y'):
    data = yf.download(ticker, period=period, progress=False)
    closes = data['Close'].dropna()
    vals = closes.values.flatten()
    returns = np.diff(vals) / vals[:-1]
    return returns.reshape(-1, 1)

def detect_regime():
    """Detect market regime using HMM on SPY returns + VIX levels."""
    try:
        from hmmlearn import hmm as hmmlearn_hmm
    except ImportError:
        print("hmmlearn not installed. pip install hmmlearn")
        return 'sideways', 0.0, 0.0, 0.5

    # Fetch data
    spy_rets = fetch_data('SPY')
    vix_data = yf.download('^VIX', period='1y', progress=False)
    vix_closes = vix_data['Close'].dropna()
    vix_vals = vix_closes.values.flatten()

    # Align lengths
    min_len = min(len(spy_rets), len(vix_vals))
    spy_rets = spy_rets[-min_len:]
    vix_vals = vix_vals[-min_len:].reshape(-1, 1)

    # Combine features: SPY returns and VIX levels
    features = np.column_stack([spy_rets, vix_vals])

    # Fit HMM (3 states: bull, bear, sideways)
    model = hmmlearn_hmm.GaussianHMM(n_components=3, covariance_type='diag', n_iter=1000)
    model.fit(features)

    # Predict current regime (last observation)
    current_features = features[-1].reshape(1, -1)
    state = model.predict(current_features)[0]

    # Map states (heuristic: lowest mean ret = bear, highest = bull, middle = sideways)
    means = model.means_[:, 0]  # SPY ret means
    state_map = {int(np.argmax(means)): 'bull', int(np.argmin(means)): 'bear'}
    regime = state_map.get(state, 'sideways')  # Default to sideways

    # Confidence: probability of the state
    probs = model.predict_proba(current_features)[0]
    confidence = float(probs[state])
    vix_current = float(vix_vals[-1][0])

    return regime, float(spy_rets[-1][0]), vix_current, confidence

def insert_regime(regime, spy_ret, vix_value, confidence):
    """Send HMM results to API (ingest_regime).

    2026-12-10: this posted a FLAT payload (date/hmm_regime/hmm_confidence/vix_level) and
    the endpoint answered {"ok": false, "error": "Missing market data"} on every run - the
    HMM regime was never written, while worldclass-intelligence reported success. The API
    expects the regime object it serves back from get_regime:

        {"market": {"hmm_regime": ..., "hmm_confidence": ..., "hurst": ..., ...},
         "macro":  {"vix_level": ...}}

    Verified live 2026-12-10: POSTing {"market": {...current values...}} returns
    {"ok": true, "regime": "bull", "composite": 68, ...}. Sending only our two fields
    would blank the rest, so read the current regime first and merge into it.
    """
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    current = {}
    try:
        fetched = call_api('get_regime')
        if isinstance(fetched, dict) and fetched.get('ok'):
            current = fetched.get('regime') or {}
    except Exception:
        current = {}

    market = dict(current.get('market') or {})
    market['hmm_regime'] = regime
    market['hmm_confidence'] = confidence

    macro = dict(current.get('macro') or {})
    if vix_value is not None:
        macro['vix_level'] = vix_value

    payload = {
        'market': market,
        'macro': macro,
        'source': 'hmm_regime',
        'computed_at': now,
        'spy_return': spy_ret,
    }
    return post_to_api('ingest_regime', payload)

if __name__ == '__main__':
    regime, spy_ret, vix_value, confidence = detect_regime()
    insert_regime(regime, spy_ret, vix_value, confidence)
    print(f'Detected regime: {regime} (confidence: {confidence:.2f}, VIX: {vix_value:.1f})')
