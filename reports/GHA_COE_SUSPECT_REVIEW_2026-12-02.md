# The 10 `SUSPECT` scripts, read — 2026-12-02

`tools/gha_coe_fatal_scan.py` classified 10 scripts as `SUSPECT` (they swallow exceptions and
write a deployed output, but no strong signal). A swallow is only a problem when it hides a
failure the rest of the pipeline trusts, so each site was read. **One is a real defect; nine are
benign or already handled.**

| # | script:line | what is swallowed | verdict |
|---|---|---|---|
| 1 | `alpha_engine/pipeline_health_monitor.py:195` | any exception reading `genome/data/universal_picks.json` in `check_consensus_health()` | **DEFECT** — see below |
| 2 | `alpha_engine/growth_stock_screener.py:233` | `CACHE_DIR.mkdir(parents=True)` | benign — directory already exists |
| 3 | `alpha_engine/growth_stock_screener.py:258` | writing an optional price cache | benign — cache miss only costs a refetch |
| 4 | `sync_all_picks_to_mysql.py:262` | `ZeroDivisionError`/`TypeError` in an R:R ratio | benign — returns `None`, caller tolerates it |
| 5 | `sync_all_picks_to_mysql.py:277` | `datetime.fromisoformat` on one timestamp format | benign — falls through to the epoch parser |
| 6 | `tools/ai_tournament/export_tier_rating_algorithms.py:60` | `json.loads` of a pick's `features` blob | benign — only drops an optional "scoring" annotation |
| 7 | `tools/db_health_check.py:244` | closing a cursor in `finally`-style cleanup | benign — cleanup |
| 8 | `tools/generate_shap_report.py:66` | SHAP feature extraction of a batch | benign — falls back to another feature source |
| 9 | `tools/generate_shap_report.py:143` | `model.get_booster().feature_names` | benign — falls back to unnamed features |
| 10 | `tools/operator_status_check.py:93` / `:99` | parsing blacklist counts out of source text | benign — counts stay 0, status text still renders |

Also read: `tools/top_n_rank_backtest.py` — its swallows are an `import pymysql` guard, a date
parse that `continue`s the row, and a DB connect failure that prints to stderr **and** writes a
graceful payload. Nothing silent there.

## The one defect: a health monitor that reports healthy when it is blind

```python
# alpha_engine/pipeline_health_monitor.py:178-196
def check_consensus_health():
    alerts = []
    uni_path = REPO_ROOT / "genome/data/universal_picks.json"
    if not uni_path.exists():
        return alerts
    try:
        with open(uni_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        ...
    except Exception:
        pass            # <-- corrupted file becomes "no alerts"
    return alerts
```

A truncated write, a schema change, or a permissions error on `universal_picks.json` makes the
monitor return `[]` — i.e. **engine consensus is reported as healthy because the monitor could not
read the file**. This is the one place where a swallow is worse than a crash: a crashed monitor
is visible, a lying one is not. It also sits under `continue-on-error`, so the job stays green.

**Fix (not shipped — `alpha_engine/` is not this agent's path):**

```python
    except Exception as exc:
        alerts.append(HealthCheck("CONSENSUS_UNREADABLE", "\U0001f534 CRITICAL",
            f"Cannot read {uni_path.name}: {exc}", {"path": str(uni_path)}))
    return alerts
```

The other `check_*` functions in the same file follow the same `try/except/pass` shape, so the
same change should be applied to each when the file is next touched.

## What this changes about the earlier audit

`reports/GHA_COE_AUDIT_2026-12-02.md` concluded "0 provably fatal-while-green". That still holds
for the *data* path: no script silently drops picks or prices. This review refines it — one
script (the monitor) fails silently in a way that matters, because its *output* is the judgement
about everything else. Static signals could not separate it from the other nine; reading could.
