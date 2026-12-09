"""P0.11 (2026-11-20) — every headline WR/PF must publish its denominator.

The dashboard headline was computed on wins+losses+flat but rendered without
saying so, while ~59% of closed picks sat outside it. This module is the single
place that arithmetic lives, so a test can hold it still.
"""

from __future__ import annotations


def headline_basis(total_closed, total_resolved, zero_pnl_count) -> dict:
    """Return the denominator block that must accompany every headline WR/PF."""
    tc = max(int(total_closed or 0), 0)
    tr = max(int(total_resolved or 0), 0)
    z = max(min(int(zero_pnl_count or 0), tr), 0)
    excluded = max(tc - tr, 0)
    return {
        "headline_denominator": tr,
        "headline_covers_closed_pct": round(100.0 * tr / tc, 2) if tc else None,
        "closed_excluded_from_headline": excluded,
        "excluded_closed": excluded,
        "zero_pnl_share_pct": round(100.0 * z / tr, 2) if tr else None,
        "headline_basis": (
            "WR/PF are computed on wins+losses+flat only; every other closed row "
            "is excluded and counted in closed_excluded_from_headline"
        ),
    }
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main


def excluded_mix(cohorts) -> dict:
    """Asset-class / PnL mix of the rows the closed book dropped.

    Why: ``headline_covers_closed_pct`` says ~40% of closed rows are excluded from
    the headline WR/PF. On its own that reads like a random sample. It is not —
    measured 2026-12-08, ~82% of the enumerated excluded rows are CRYPTO, so the
    headline's class mix is not the book's. /audit renders this next to the
    coverage %, or the badge would itself be a half-truth.

    ``cohorts`` maps cohort name -> rows (the generator's
    ``_excluded_cohort_rows``). Rows are deduped by their own projected fields,
    not by ``id()``: the collector reuses row objects in-process, but the same
    structure also round-trips through JSON, where identity is lost and a row in
    two cohorts would otherwise be counted twice (measured 2026-12-08: 9,849
    memberships vs 6,400 distinct rows). ``n_rows`` is a row count.

    Per-class arithmetic delegates to
    :func:`audit_trail.excluded_cohorts.summarize_excluded_rows` so there is one
    implementation of the counting rules.
    """
    try:
        from audit_trail.excluded_cohorts import summarize_excluded_rows
    except ImportError:  # direct-script invocation
        from excluded_cohorts import summarize_excluded_rows  # type: ignore[no-redef]

    cohorts = cohorts if isinstance(cohorts, dict) else {}
    seen, rows = set(), []
    for cohort_rows in cohorts.values():
        for row in cohort_rows or []:
            if not isinstance(row, dict):
                continue
            key = (
                row.get("symbol"), row.get("asset_class"), row.get("direction"),
                row.get("pnl_pct"), row.get("closed_at"), row.get("won"),
            )
            if key in seen:
                continue
            seen.add(key)
            rows.append(row)
    try:
        summary = summarize_excluded_rows({"enumerated": rows})
    except Exception as exc:  # a caveat must never break the payload
        return {"available": False, "error": f"{type(exc).__name__}: {exc}"}
    total = int(summary.get("total") or 0)
    by_class = {str(k): int(v) for k, v in (summary.get("by_class") or {}).items()}
    crypto_n = by_class.get("CRYPTO", 0)
    pnls = [
        float(r["pnl_pct"]) for r in rows
        if isinstance(r.get("pnl_pct"), (int, float))
    ]
    n_pnl = len(pnls)
    return {
        "available": total > 0,
        "n_rows": total,
        "by_class": dict(sorted(by_class.items(), key=lambda kv: -kv[1])),
        "crypto_n": crypto_n,
        "crypto_pct": round(100.0 * crypto_n / total, 2) if total else None,
        "n_with_pnl": n_pnl,
        "negative_pct": round(100.0 * sum(1 for v in pnls if v < 0) / n_pnl, 2) if n_pnl else None,
        "mean_pnl_pct": round(sum(pnls) / n_pnl, 4) if n_pnl else None,
        "basis": (
            "enumerated rows the build dropped (deduped by row fields); "
            "summary.closed_excluded_from_headline is the closed-minus-resolved gap, "
            "so the two counts are close but not identical"
        ),
    }
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
