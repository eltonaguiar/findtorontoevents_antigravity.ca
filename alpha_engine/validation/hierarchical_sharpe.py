"""
hierarchical_sharpe.py — Bayesian hierarchical model for cross-asset edge sharing.

Fits a hierarchical Normal-means model across assets within the same strategy family:
  z_i ~ Normal(0, 1)                         (non-centred)
  mu_i = mu_global + tau_global * z_i
  observed_mean_i ~ Normal(mu_i, sigma_i / sqrt(N_i))

The asset effects are non-centred on purpose. In the centred form
(mu_i ~ Normal(mu_global, tau_global)) the geometry is a funnel whenever
tau_global is small, and NUTS diverges there: with chains=4 and
target_accept=0.99 the centred model still produced 3/4/4/31 divergent
transitions on four of six live strategies (run 49148753510, issue #2229).
Sampling z and reconstructing mu deterministically removes that funnel without
loosening the convergence gate.

This "borrows strength" across assets so that low-trade symbols get shrunk toward
the group mean, reducing false-positive edge estimates.

Requirements: pymc>=5.10, arviz>=0.16, pandas, numpy, mysql-connector-python
Install: pip install pymc arviz pandas numpy mysql-connector-python

References:
  - Gelman et al., Bayesian Data Analysis (3rd ed.), Chapter 5
  - Testing Protocol Section 4 (Layer 4): Bayesian posterior of edge

Usage:
  python -m alpha_engine.validation.hierarchical_sharpe --strategy-id ema_crossover_v3
"""

import os
import sys
import json
import argparse
import datetime as dt
import numpy as np
import pandas as pd

try:
    import pymc as pm
    import arviz as az
    HAS_PYMC = True
except ImportError:
    HAS_PYMC = False

try:
    import mysql.connector
    HAS_MYSQL = True
except ImportError:
    HAS_MYSQL = False


# ---------------------------------------------------------------------------
# Convergence gate (issue #2226)
# ---------------------------------------------------------------------------
# A posterior table computed from badly mixed chains is indistinguishable from a
# trustworthy one once it is written: nothing downstream can tell them apart.
# Every fit is therefore assessed against the standard Stan/PyMC thresholds and
# rejected before publication when it fails. "Unmeasurable" counts as failed -
# publishing on the assumption that sampling was fine is exactly the defect.
CONVERGENCE_MAX_RHAT = 1.01
CONVERGENCE_MIN_ESS = 100.0
CONVERGENCE_MAX_DIVERGENCES = 0
DEFAULT_CHAINS = 4
# Non-centred is the default because the centred model funnels (issue #2229).
# "centred" is kept only to reproduce the pre-#2229 geometry when diagnosing.
SIGMA_OBS_FLOOR = 1e-6
DEFAULT_PARAMETRIZATION = "non_centred"
PARAMETRIZATIONS = ("non_centred", "centred")


def convergence_diagnostics(trace) -> dict:
    """Sampler diagnostics for one fitted trace.

    Returns {"divergences", "max_rhat", "min_ess"} with None for anything that
    could not be measured (the reason is kept in a *_error key).
    """
    diag = {"divergences": None, "max_rhat": None, "min_ess": None}
    try:
        diverging = np.asarray(trace.sample_stats["diverging"].values)
        diag["divergences"] = int(diverging.sum())
    except Exception as exc:
        diag["divergences_error"] = f"{type(exc).__name__}: {exc}"
    try:
        rhat = np.asarray(az.rhat(trace).to_array().values, dtype=float)
        if rhat.size:
            diag["max_rhat"] = float(np.nanmax(rhat))
    except Exception as exc:
        diag["rhat_error"] = f"{type(exc).__name__}: {exc}"
    try:
        ess = np.asarray(az.ess(trace).to_array().values, dtype=float)
        if ess.size:
            diag["min_ess"] = float(np.nanmin(ess))
    except Exception as exc:
        diag["ess_error"] = f"{type(exc).__name__}: {exc}"
    return diag


def assess_convergence(diag: dict) -> tuple:
    """Return (converged: bool, reasons: list[str]) for a diagnostics dict."""
    reasons = []
    divergences = diag.get("divergences")
    if divergences is None:
        reasons.append("divergences unmeasurable")
    elif divergences > CONVERGENCE_MAX_DIVERGENCES:
        reasons.append(f"{divergences} divergent transitions after tuning")

    max_rhat = diag.get("max_rhat")
    if max_rhat is None or not np.isfinite(max_rhat):
        reasons.append("max R-hat unmeasurable")
    elif max_rhat > CONVERGENCE_MAX_RHAT:
        reasons.append(f"max R-hat {max_rhat:.4f} > {CONVERGENCE_MAX_RHAT:g}")

    min_ess = diag.get("min_ess")
    if min_ess is None or not np.isfinite(min_ess):
        reasons.append("min ESS unmeasurable")
    elif min_ess < CONVERGENCE_MIN_ESS:
        reasons.append(f"min ESS {min_ess:.1f} < {CONVERGENCE_MIN_ESS:g}")

    return (not reasons), reasons


def get_db_connection():
    """Create MySQL connection from environment variables.

    Uses `or` fallback so that empty strings (e.g. from a blank GitHub secret)
    also trigger the default, not just absent variables.
    """
    if not HAS_MYSQL:
        raise ImportError("mysql-connector-python is required")
    return mysql.connector.connect(
        user=os.getenv("MYSQL_USER") or "ejaguiar1_stocks",
        password=os.getenv("MYSQL_PASSWORD") or "",
        host=os.getenv("MYSQL_HOST") or "mysql.50webs.com",
        database=os.getenv("MYSQL_DB") or "ejaguiar1_stocks",
        raise_on_warnings=True,
    )


def load_returns_from_db(strategy_id: str, test_layer: str = "walk_forward") -> dict:
    """
    Load per-asset return statistics from strategy_test_runs.
    Returns dict of {symbol: {"n": int, "mean": float, "var": float}}.
    """
    cnx = get_db_connection()
    cursor = cnx.cursor(dictionary=True)
    cursor.execute("""
        SELECT symbol, trades, win_rate, profit_factor, sharpe,
               JSON_EXTRACT(metadata_json, '$.mean_return') AS mean_return,
               JSON_EXTRACT(metadata_json, '$.return_variance') AS return_variance
        FROM strategy_test_runs
        WHERE strategy_id = %s AND test_layer = %s
          AND symbol IS NOT NULL AND trades >= 20
        ORDER BY created_at DESC
    """, (strategy_id, test_layer))
    rows = cursor.fetchall()
    cursor.close()
    cnx.close()

    stats = {}
    for row in rows:
        sym = row["symbol"]
        if sym in stats:
            continue  # take most recent per symbol
        mean_r = float(row["mean_return"]) if row.get("mean_return") else None
        var_r = float(row["return_variance"]) if row.get("return_variance") else None
        if mean_r is not None and var_r is not None and var_r > 0:
            stats[sym] = {
                "n": int(row["trades"]),
                "mean": mean_r,
                "var": var_r,
            }
    return stats


# ---------------------------------------------------------------------------
# Live source: at_pick_outcomes
# ---------------------------------------------------------------------------
# strategy_test_runs has no live producer: its 51 rows were all written inside a
# 20-second window on 2026-04-03, every one has symbol NULL, and the repository's
# only writers (scripts/sync_backtests_to_mysql.py, scripts/sync_winners_to_mysql.py)
# never populate the symbol column and are not called by any workflow. The
# walk_forward query above therefore cannot return assets, ever (issue #2216).
#
# The pick resolver does write a live per-symbol, per-strategy record for every
# closed paper pick: at_pick_outcomes(symbol, strategy, status, pnl_pct,
# resolved_at). That table is the real source of realised per-asset returns.
PICK_OUTCOMES_DAYS = 120
PICK_OUTCOMES_MIN_TRADES = 20


def load_returns_from_pick_outcomes(
    strategy_id: str,
    days: int = PICK_OUTCOMES_DAYS,
    min_trades: int = PICK_OUTCOMES_MIN_TRADES,
) -> dict:
    """Load per-symbol realised-return stats from at_pick_outcomes (live source).

    Returns dict of {symbol: {"n": int, "mean": float, "var": float}} where mean
    and var are in the same unit as pnl_pct (percent). Only symbols with at
    least `min_trades` resolved outcomes inside the lookback window are kept.
    """
    cnx = get_db_connection()
    cursor = cnx.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT symbol,
                   COUNT(*) AS trades,
                   AVG(pnl_pct) AS mean_return,
                   VAR_POP(pnl_pct) AS return_variance
            FROM at_pick_outcomes
            WHERE strategy = %s
              AND status IN ('WON', 'LOST')
              AND symbol IS NOT NULL AND symbol <> ''
              AND pnl_pct IS NOT NULL
              AND resolved_at >= (NOW() - INTERVAL %s DAY)
            GROUP BY symbol
            HAVING COUNT(*) >= %s
            """,
            (strategy_id, int(days), int(min_trades)),
        )
        rows = cursor.fetchall()
    finally:
        cursor.close()
        cnx.close()

    stats = {}
    for row in rows:
        mean_r = row.get("mean_return")
        var_r = row.get("return_variance")
        if mean_r is None or var_r is None:
            continue
        mean_r = float(mean_r)
        var_r = float(var_r)
        if var_r <= 0:
            continue
        stats[row["symbol"]] = {"n": int(row["trades"]), "mean": mean_r, "var": var_r}
    return stats


def load_asset_stats(
    strategy_id: str, test_layer: str = "walk_forward", source: str = "auto"
) -> tuple:
    """Return (asset_stats, source_used).

    source="test_runs"    - legacy query only (returns empty for every strategy today)
    source="pick_outcomes" - live per-symbol outcomes only
    source="auto"          - test_runs first, fall back to at_pick_outcomes when it
                             yields fewer than 2 assets (the only path that can work)
    """
    if source not in ("auto", "test_runs", "pick_outcomes"):
        raise ValueError(f"unknown source {source!r}")

    if source in ("auto", "test_runs"):
        stats = load_returns_from_db(strategy_id, test_layer)
        print(f"  strategy_test_runs: {len(stats)} usable asset(s)")
        if source == "test_runs" or len(stats) >= 2:
            return stats, "strategy_test_runs"

    stats = load_returns_from_pick_outcomes(strategy_id)
    print(
        f"  at_pick_outcomes: {len(stats)} usable asset(s)"
        f" (>= {PICK_OUTCOMES_MIN_TRADES} resolved picks per symbol, {PICK_OUTCOMES_DAYS}d)"
    )
    return stats, "at_pick_outcomes"


def build_hierarchical_model(
    asset_stats: dict, parametrization: str = DEFAULT_PARAMETRIZATION
) -> tuple:
    """Construct the PyMC model without sampling.

    Split out of fit_hierarchical_model so the graph itself is testable: the
    parametrization is the fix for issue #2229, and a test can assert which
    nodes exist without paying for a 3000-draw NUTS fit.

    Returns (model, assets, sigma_obs, observed_means).
    """
    if parametrization not in PARAMETRIZATIONS:
        raise ValueError(
            f"unknown parametrization {parametrization!r}; expected one of {PARAMETRIZATIONS}"
        )
    assets = list(asset_stats.keys())
    n_assets = len(assets)
    if n_assets < 2:
        raise ValueError(f"Need >= 2 assets for hierarchical model, got {n_assets}")

    if not HAS_PYMC:
        raise ImportError("PyMC 5+ is required: pip install pymc")

    sigma_obs = []
    observed_means = []
    for a in assets:
        n_i = asset_stats[a]["n"]
        var_i = asset_stats[a]["var"]
        # A zero-variance asset (identical returns, or a single trade) would hand
        # the likelihood sigma=0 and make the fit invalid rather than merely
        # divergent. Floor it far below any real Sharpe scale.
        sigma_obs.append(max(float(np.sqrt(var_i / n_i)), SIGMA_OBS_FLOOR))
        observed_means.append(asset_stats[a]["mean"])

    with pm.Model() as model:
        # Hyper-priors (weakly informative)
        mu_global = pm.Normal("mu_global", mu=0.0, sigma=1.0)
        tau_global = pm.HalfCauchy("tau_global", beta=0.5)

        # Asset-specific latent Sharpe. Non-centred: the centred form
        # mu_asset ~ Normal(mu_global, tau_global) is a funnel in tau_global and
        # NUTS diverges in it even at target_accept=0.99 (issue #2229). Drawing
        # the standardised effect and reconstructing mu_asset keeps the same
        # prior but removes the geometry the sampler cannot explore.
        if parametrization == "centred":
            mu_asset = pm.Normal("mu_asset", mu=mu_global, sigma=tau_global, shape=n_assets)
        else:
            z_asset = pm.Normal("z_asset", mu=0.0, sigma=1.0, shape=n_assets)
            mu_asset = pm.Deterministic("mu_asset", mu_global + tau_global * z_asset)

        # Likelihood
        pm.Normal("obs", mu=mu_asset, sigma=sigma_obs, observed=observed_means)

    return model, assets, sigma_obs, observed_means


def fit_hierarchical_model(
    asset_stats: dict,
    draws: int = 3000,
    tune: int = 3000,
    target_accept: float = 0.99,
    target_sharpe: float = 0.0,
    chains: int = DEFAULT_CHAINS,
    parametrization: str = DEFAULT_PARAMETRIZATION,
) -> tuple:
    """
    Fit a hierarchical Bayesian model to per-asset return statistics.

    Parameters
    ----------
    asset_stats : dict
        {symbol: {"n": int, "mean": float, "var": float}}
    target_sharpe : float
        Sharpe target for posterior probability calculation.
    parametrization : str
        "non_centred" (default) samples z_asset ~ Normal(0, 1) and sets
        mu_asset = mu_global + tau_global * z_asset. "centred" reproduces the
        pre-#2229 funnel geometry and exists only for diagnosis; it is not a
        supported way to make the gate pass.

    Returns
    -------
    (pd.DataFrame, dict)
        The table has columns asset_id, posterior_mean_sharpe, hdi_lower,
        hdi_upper, prob_gt_target. The dict carries the sampler diagnostics
        (chains, divergences, max_rhat, min_ess), a `converged` flag and the
        `reasons` a fit was rejected. Callers must gate publication on it.
    """
    model, assets, _, _ = build_hierarchical_model(asset_stats, parametrization)

    with model:
        # Inference
        # chains=4 is PyMC's own recommendation for R-hat/ESS diagnostics;
        # the previous default (= cores = 2) made the convergence check weaker
        # than the thresholds it is compared against (issue #2226).
        trace = pm.sample(
            draws=draws, tune=tune, target_accept=target_accept,
            chains=max(2, int(chains)),
            cores=min(2, os.cpu_count() or 1), random_seed=123,
            progressbar=True,
        )

    # Extract posterior summaries
    results = []
    for i, a in enumerate(assets):
        mu_samples = trace.posterior["mu_asset"].sel(mu_asset_dim_0=i).values.flatten()
        mean_sr = float(mu_samples.mean())
        hdi = az.hdi(mu_samples, hdi_prob=0.95)
        prob_gt = float((mu_samples > target_sharpe).mean())

        results.append({
            "asset_id": a,
            "posterior_mean_sharpe": round(mean_sr, 4),
            "hdi_lower": round(float(hdi[0]), 4),
            "hdi_upper": round(float(hdi[1]), 4),
            "prob_gt_target": round(prob_gt, 4),
        })

    diag = convergence_diagnostics(trace)
    diag["chains"] = int(max(2, int(chains)))
    diag["parametrization"] = parametrization
    diag["converged"], diag["reasons"] = assess_convergence(diag)
    return pd.DataFrame(results), diag


def write_results_to_db(strategy_id: str, results_df: pd.DataFrame, test_layer: str = "walk_forward"):
    """Write posterior metrics into strategy_test_runs.metadata_json.

    Only columns that exist on the live table are touched. The previous version
    also set `deflated_sharpe` and `prob_sharpe`, which do not exist on the
    deployed schema; every call raised MySQL 1054 and the surrounding loop
    attributed that to a failed model fit (see run 49143720931). Posterior
    values are the additive part, so they go into metadata_json only.

    Returns the number of rows actually updated. A 0 is normal: no row exists
    for a strategy that has only ever traded through at_pick_outcomes, and the
    JSON artifact is the durable output in that case.
    """
    cnx = get_db_connection()
    cursor = cnx.cursor()

    # Cheap existence probe first: UPDATE ... LIMIT 1 on nothing is a no-op,
    # but the probe lets the log say "no row" instead of "wrote nothing".
    cursor.execute(
        "SELECT COUNT(*) FROM strategy_test_runs"
        " WHERE strategy_id = %s AND test_layer = %s AND symbol IS NOT NULL",
        (strategy_id, test_layer),
    )
    candidates = cursor.fetchone()[0]
    if candidates == 0:
        cursor.close()
        cnx.close()
        print(
            f"  strategy_test_runs has no per-symbol row for strategy_id="
            f"{strategy_id!r}/test_layer={test_layer!r}; skipping DB write"
            " (posterior is in the artifact)."
        )
        return 0

    update_sql = """
        UPDATE strategy_test_runs
        SET metadata_json = JSON_SET(
                COALESCE(metadata_json, '{}'),
                '$.posterior_mean_sharpe', %s,
                '$.hdi_lower', %s,
                '$.hdi_upper', %s,
                '$.prob_sharpe', %s,
                '$.bayesian_model', 'hierarchical_normal_means'
            )
        WHERE strategy_id = %s AND test_layer = %s AND symbol = %s
        ORDER BY created_at DESC LIMIT 1
    """

    updated = 0
    for _, row in results_df.iterrows():
        cursor.execute(update_sql, (
            row["posterior_mean_sharpe"],
            row["hdi_lower"],
            row["hdi_upper"],
            row["prob_gt_target"],
            strategy_id,
            test_layer,
            row["asset_id"],
        ))
        updated += max(cursor.rowcount, 0)

    cnx.commit()
    cursor.close()
    cnx.close()
    print(
        f"Updated {updated}/{len(results_df)} strategy_test_runs row(s) with posterior"
        f" values in metadata_json (strategy_id={strategy_id!r})."
    )
    if updated == 0:
        print(
            "  NOTE: candidate rows exist but none matched a fitted symbol; the"
            " posterior is artifact-only until a producer writes per-symbol rows."
        )
    return updated


def diagnose_assets(strategy_id: str, test_layer: str) -> str:
    """Explain why fewer than 2 usable assets were found (read-only).

    A zero-asset run used to print one line and exit, which made the cause
    invisible in CI logs (issue #2216). This reports the row counts and the
    strategy_id/test_layer values that actually exist.
    """
    cnx = get_db_connection()
    cursor = cnx.cursor(dictionary=True)
    lines = []
    try:
        cursor.execute("SELECT COUNT(*) AS n FROM strategy_test_runs")
        lines.append(f"strategy_test_runs total rows: {cursor.fetchone()['n']}")

        cursor.execute(
            "SELECT COUNT(*) AS n FROM strategy_test_runs"
            " WHERE strategy_id = %s AND test_layer = %s",
            (strategy_id, test_layer),
        )
        lines.append(
            f"rows for strategy_id={strategy_id!r} test_layer={test_layer!r}: "
            f"{cursor.fetchone()['n']}"
        )

        cursor.execute(
            "SELECT COUNT(*) AS n FROM strategy_test_runs"
            " WHERE strategy_id = %s AND test_layer = %s"
            " AND symbol IS NOT NULL AND trades >= 20",
            (strategy_id, test_layer),
        )
        lines.append(
            f"rows passing symbol IS NOT NULL and trades >= 20: {cursor.fetchone()['n']}"
        )

        cursor.execute(
            "SELECT strategy_id, test_layer, COUNT(*) AS n FROM strategy_test_runs"
            " GROUP BY strategy_id, test_layer ORDER BY n DESC LIMIT 10"
        )
        rows = cursor.fetchall()
        if rows:
            combos = ", ".join(
                f"{r['strategy_id']}/{r['test_layer']}={r['n']}" for r in rows
            )
            lines.append(f"top strategy_id/test_layer rows: {combos}")
        else:
            lines.append("strategy_test_runs is empty")

        # Live source (see load_returns_from_pick_outcomes). "0 rows in
        # strategy_test_runs" (no producer) and "0 rows in at_pick_outcomes"
        # (nothing ever traded this strategy) are different defects and the log
        # has to say which one it is.
        try:
            cursor.execute(
                "SELECT COUNT(*) AS n FROM at_pick_outcomes WHERE strategy = %s",
                (strategy_id,),
            )
            lines.append(
                f"at_pick_outcomes rows for strategy={strategy_id!r}: "
                f"{cursor.fetchone()['n']}"
            )
            cursor.execute(
                "SELECT COUNT(*) AS n FROM ("
                "  SELECT symbol FROM at_pick_outcomes"
                "  WHERE strategy = %s AND status IN ('WON','LOST')"
                "    AND symbol IS NOT NULL AND symbol <> '' AND pnl_pct IS NOT NULL"
                "    AND resolved_at >= (NOW() - INTERVAL %s DAY)"
                "  GROUP BY symbol HAVING COUNT(*) >= %s) t",
                (strategy_id, PICK_OUTCOMES_DAYS, PICK_OUTCOMES_MIN_TRADES),
            )
            lines.append(
                f"at_pick_outcomes symbols with >= {PICK_OUTCOMES_MIN_TRADES} resolved"
                f" picks in {PICK_OUTCOMES_DAYS}d: {cursor.fetchone()['n']}"
            )
            cursor.execute(
                "SELECT strategy, COUNT(*) AS n FROM at_pick_outcomes"
                " WHERE status IN ('WON','LOST') GROUP BY strategy"
                " ORDER BY n DESC LIMIT 5"
            )
            top = cursor.fetchall()
            if top:
                lines.append(
                    "top strategies by resolved picks: "
                    + ", ".join(f"{r['strategy']}={r['n']}" for r in top)
                )
        except Exception as exc:  # diagnostics must never mask the real exit
            lines.append(
                f"at_pick_outcomes diagnostics unavailable: {type(exc).__name__}: {exc}"
            )
    finally:
        cursor.close()
        cnx.close()
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Hierarchical Bayesian edge sharing")
    parser.add_argument("--strategy-id", required=True, help="Strategy ID to evaluate")
    parser.add_argument("--test-layer", default="walk_forward", help="Test layer to pull data from")
    parser.add_argument("--target-sharpe", type=float, default=0.0, help="Target Sharpe for posterior prob")
    parser.add_argument("--draws", type=int, default=3000, help="MCMC draws")
    parser.add_argument(
        "--tune", type=int, default=3000, help="Tuning (warm-up) draws per chain"
    )
    parser.add_argument(
        "--chains",
        type=int,
        default=DEFAULT_CHAINS,
        help=(
            f"Number of chains (default {DEFAULT_CHAINS}; PyMC recommends >= 4 so"
            " R-hat and ESS are meaningful)"
        ),
    )
    parser.add_argument(
        "--target-accept",
        type=float,
        default=0.99,
        help=(
            "NUTS target acceptance rate (default 0.99; the old 0.95 produced"
            " hundreds of divergent transitions on real data, issue #2226)"
        ),
    )
    parser.add_argument(
        "--parametrization",
        choices=list(PARAMETRIZATIONS),
        default=DEFAULT_PARAMETRIZATION,
        help=(
            "Asset-effect parametrization (default non_centred). The centred form"
            " funnels in tau_global and diverges on live data (issue #2229); use it"
            " only to reproduce that geometry, never to make a fit pass the gate"
        ),
    )
    parser.add_argument(
        "--allow-unconverged",
        action="store_true",
        help=(
            "Debug only: write the posterior table even when the sampler"
            " diagnostics fail. The JSON is then marked converged=false"
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compatibility alias: skipping the DB write is the default unless --write-db is given",
    )
    parser.add_argument(
        "--write-db",
        action="store_true",
        help=(
            "Also update strategy_test_runs.metadata_json for matching rows."
            " Off by default: the live table has no rows for these strategies, and"
            " the previous unconditional write failed on a schema mismatch (1054)"
        ),
    )
    parser.add_argument(
        "--source",
        choices=["auto", "test_runs", "pick_outcomes"],
        default="auto",
        help=(
            "Where per-asset return stats come from: strategy_test_runs (no live"
            " producer), at_pick_outcomes (live resolved picks), or auto = try the"
            " former then fall back to the latter"
        ),
    )
    parser.add_argument(
        "--out-json",
        default=None,
        help="Also write the posterior table to this JSON path",
    )
    args = parser.parse_args()

    print(f"Loading data for strategy: {args.strategy_id} (source={args.source})")
    asset_stats, used_source = load_asset_stats(
        args.strategy_id, args.test_layer, args.source
    )
    print(f"  source used: {used_source}")

    if len(asset_stats) < 2:
        print(
            f"Insufficient assets ({len(asset_stats)}) from {used_source}."
            " Need >= 2 for hierarchical model."
        )
        try:
            print(diagnose_assets(args.strategy_id, args.test_layer))
        except Exception as exc:  # diagnostics must never mask the real exit
            print(f"Diagnostics unavailable: {type(exc).__name__}: {exc}")
        sys.exit(1)

    print(f"Fitting hierarchical model across {len(asset_stats)} assets...")
    results_df, diagnostics = fit_hierarchical_model(
        asset_stats,
        draws=args.draws,
        tune=args.tune,
        target_accept=args.target_accept,
        target_sharpe=args.target_sharpe,
        chains=args.chains,
        parametrization=args.parametrization,
    )

    diag_line = (
        f"Convergence: chains={diagnostics['chains']}"
        f" divergences={diagnostics['divergences']}"
        f" max_rhat={diagnostics['max_rhat']}"
        f" min_ess={diagnostics['min_ess']}"
    )
    print(diag_line)
    if diagnostics["converged"]:
        print("Convergence gate: PASSED")
    else:
        print("Convergence gate: FAILED - " + "; ".join(diagnostics["reasons"]))

    print("\n=== Posterior Sharpe Summary ===")
    print(results_df.to_string(index=False))

    # Gate check
    passing = results_df[results_df["prob_gt_target"] >= 0.95]
    failing = results_df[results_df["prob_gt_target"] < 0.95]
    print(f"\nPassing P(Sharpe > {args.target_sharpe}) >= 0.95: {len(passing)}/{len(results_df)}")
    if len(failing) > 0:
        print(f"Failing assets: {', '.join(failing['asset_id'].tolist())}")

    publish = diagnostics["converged"] or args.allow_unconverged
    if args.out_json:
        if not publish:
            print(
                f"Not writing {args.out_json}: posterior did not converge, so it is"
                " not published (issue #2226). Re-run with --allow-unconverged for"
                " debugging only."
            )
        else:
            out_dir = os.path.dirname(os.path.abspath(args.out_json))
            if out_dir:
                os.makedirs(out_dir, exist_ok=True)
            payload = {
                "strategy_id": args.strategy_id,
                "source": used_source,
                "test_layer": args.test_layer,
                "target_sharpe": args.target_sharpe,
                "draws": args.draws,
                "tune": args.tune,
                "target_accept": args.target_accept,
                "assets": len(asset_stats),
                "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                "converged": bool(diagnostics["converged"]),
                "parametrization": diagnostics.get("parametrization"),
                "diagnostics": {
                    k: diagnostics.get(k)
                    for k in (
                        "chains",
                        "parametrization",
                        "divergences",
                        "max_rhat",
                        "min_ess",
                        "reasons",
                    )
                },
                "results": results_df.to_dict(orient="records"),
            }
            with open(args.out_json, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2)
            print(f"Wrote posterior table to {args.out_json}")

    if args.write_db and not args.dry_run:
        if publish:
            write_results_to_db(args.strategy_id, results_df, args.test_layer)
        else:
            print("(DB write skipped: posterior did not converge)")
    else:
        print("(no DB write — pass --write-db to update strategy_test_runs.metadata_json)")

    if not diagnostics["converged"]:
        # Exit 2 (not 1) so the workflow log distinguishes "sampler did not
        # converge" from "could not load/fit data" failures.
        print(
            "Unconverged posterior rejected: "
            + "; ".join(diagnostics["reasons"])
        )
        sys.exit(2)


if __name__ == "__main__":
    main()
