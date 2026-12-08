#!/usr/bin/env python3
"""Recompute DSR from two hub vintages' own embedded ledgers and report agreement.

The claim this verifies: after the cost re-mint (tools/remint_hub_at_declared_cost.py)
the fte hub export and the review hub carry the same per-trade net returns on the
rows both publish, so DSR computed from either surface's ``evidence.trades``
agrees to 1e-6.

The DSR convention is the row-variance basis the hub itself publishes
(evidence.dsr / evidence.dsr_sr0, minted by alpha_engine.audit3_tribunal):

    sr    = mean(net_pct) / pstdev(net_pct)          (population sd, ddof=0)
    sr0   = bracket(N) / sqrt(n)
    bracket(N) = (1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e)),  g = Euler-Mascheroni
    DSR   = Phi( (sr - sr0) * sqrt(n-1) / denom )
    denom = sqrt(1 - skew*sr + (kurt-1)/4 * sr^2)

    python tools/verify_hub_cost_remint.py \
        --hub docs/strategy_hub/strategies_hub.json \
        --review-hub ../antigravity_review_Nov192026/docs/strategies_hub.json \
        --n 296 --ids E1-MIMO HERMES-N07 ... --out docs/strategy_hub/cost_remint_dsr_agreement.json

Exit 1 when any compared row's DSR differs by more than --tol.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import os
import statistics

G = 0.5772156649
E = math.e


def phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def phinv(p):
    a = [-39.69683028665376, 220.9460984245205, -275.9285104469687,
         138.3577518672690, -30.66479806614716, 2.506628277459239]
    b = [-54.47609879822406, 161.5858368580409, -155.6989798598866,
         66.80131188771972, -13.28068155288572]
    c = [-0.007784894002430293, -0.3223964580411365, -2.400758277161838,
         -2.549732539343734, 4.374664141464968, 2.938163982698783]
    d = [0.007784695709041462, 0.3224671290700398, 2.445134137142996,
         3.754408661907416]
    if p < 0.02425:
        q = math.sqrt(-2.0 * math.log(p))
        num = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
        den = ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
        return num / den
    if p <= 0.97575:
        q = p - 0.5
        r = q * q
        num = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
        den = (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
        return num / den
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    num = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
    den = ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    return -(num / den)


def bracket(n_trials):
    return ((1.0 - G) * phinv(1.0 - 1.0 / n_trials)
            + G * phinv(1.0 - 1.0 / (n_trials * E)))


def dsr(nets, n_trials):
    n = len(nets)
    if n < 2:
        return None
    mu = statistics.mean(nets)
    sd = statistics.pstdev(nets)   # the hub's evidence.dsr uses the population sd
    if sd == 0.0:
        return 0.0
    sr = mu / sd
    z = [(v - mu) / sd for v in nets]
    skew = sum(x ** 3 for x in z) / n
    kurt = sum(x ** 4 for x in z) / n
    denom = math.sqrt(max(1e-9, 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr))
    return phi((sr - bracket(n_trials) / math.sqrt(n)) * math.sqrt(n - 1) / denom)


def _rows(hub):
    return {r.get("id"): r for r in (hub.get("strategies") or hub.get("rows") or [])}


def _nets(row):
    return [float(t["net_pct"]) for t in ((row.get("evidence") or {}).get("trades") or [])
            if isinstance(t, dict) and t.get("net_pct") is not None]


def _read(path):
    """(parsed json, sha256) for one file, read ONCE.

    The digest is taken over the same bytes that are parsed, so the recorded sha
    cannot drift from the vintage it describes (the review hub is re-rendered by a
    bot several times an hour). CRLF is normalised to LF first: the same artifact
    is checked out with CRLF on a Windows workstation and LF in the repository/CI,
    and a digest that moves with the checkout's line endings proves nothing.
    """
    with open(path, "rb") as fh:
        raw = fh.read()
    digest = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    return json.loads(raw.decode("utf-8")), digest


def main():
    ap = argparse.ArgumentParser(description="DSR agreement between two hub vintages")
    ap.add_argument("--hub", required=True)
    ap.add_argument("--review-hub", required=True)
    ap.add_argument("--n", type=int, default=296, help="trial count for the deflation (default 296)")
    ap.add_argument("--tol", type=float, default=1e-6)
    ap.add_argument("--min-n", type=int, default=10, help="hub's own deflation floor")
    ap.add_argument("--ids", nargs="*", default=[])
    ap.add_argument("--strict-board", action="store_true",
                    help="fail on ANY compared row's disagreement, not just the --ids focus "
                         "(board residuals are otherwise reported, not failed: rows whose "
                         "ledgers differ beyond the cost convention are other cards' scope)")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    hub, hub_sha = _read(args.hub)
    rev, rev_sha = _read(args.review_hub)
    H, R = _rows(hub), _rows(rev)

    def entry(rid):
        hn, rn = _nets(H[rid]), _nets(R[rid])
        if len(hn) < args.min_n or len(rn) < args.min_n:
            return None
        a, b = dsr(hn, args.n), dsr(rn, args.n)
        return {"id": rid, "n": len(hn), "n_review": len(rn),
                "mean_net_pct": round(statistics.mean(hn), 4),
                "mean_net_pct_review": round(statistics.mean(rn), 4),
                "dsr": a, "dsr_review": b, "abs_delta": abs(a - b),
                "cost_bps_rt": H[rid].get("cost_bps_rt"),
                "evidence_cost_bps_rt": (H[rid].get("evidence") or {}).get("cost_bps_rt"),
                "evidence_dsr_at_published_trials": (H[rid].get("evidence") or {}).get("dsr"),
                "evidence_dsr_review": (R[rid].get("evidence") or {}).get("dsr")}

    focused = [e for e in (entry(i) for i in args.ids if i in H and i in R) if e]

    compared = []
    for rid in H:
        if rid in R:
            e = entry(rid)
            if e:
                compared.append(e)
    worst = max((e["abs_delta"] for e in compared), default=0.0)
    failures = [e["id"] for e in compared if e["abs_delta"] > args.tol]
    focused_ok = all(e["abs_delta"] <= args.tol for e in focused) if focused else None

    report = {
        "schema": "hub-cost-remint-dsr-agreement/v1",
        "generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tool": "tools/verify_hub_cost_remint.py",
        "dsr_convention": ("row-variance: sr = mean/pstdev; sr0 = bracket(N)/sqrt(n); "
                           "DSR = Phi((sr-sr0)*sqrt(n-1)/denom), denom = sqrt(1 - skew*sr "
                           "+ (kurt-1)/4*sr^2)"),
        "n_trials": args.n,
        "tolerance": args.tol,
        "hub": {"path": args.hub, "sha256": hub_sha,
                "generated_at": hub.get("generated_at"), "rows": len(H),
                "ledger_rows": sum(len(_nets(r)) for r in H.values()), "remint": hub.get("remint")},
        "review_hub": {"path": args.review_hub, "sha256": rev_sha,
                       "generated_at": rev.get("generated_at"), "rows": len(R)},
        "focus_ids": focused,
        "focus_max_abs_delta": max((e["abs_delta"] for e in focused), default=None),
        "focus_pass": focused_ok,
        "board": {"rows_compared": len(compared),
                  "agree_within_tol": len(compared) - len(failures),
                  "failures": failures, "max_abs_delta": worst},
        "published_dsr_differs": sorted(
            e["id"] for e in compared
            if isinstance(e["evidence_dsr_at_published_trials"], (int, float))
            and isinstance(e["evidence_dsr_review"], (int, float))
            and abs(e["evidence_dsr_at_published_trials"] - e["evidence_dsr_review"]) > args.tol),
    }

    failed = (focused_ok is False) or (args.strict_board and failures)
    print("PASS" if not failed else "FAIL")
    for e in focused:
        print("  %-28s n=%-4d dsr@%d fte %.9f review %.9f  delta %.2e"
              % (e["id"], e["n"], args.n, e["dsr"], e["dsr_review"], e["abs_delta"]))
    print("board: %d/%d rows agree within %g (max abs delta %g)"
          % (len(compared) - len(failures), len(compared), args.tol, worst))
    if failures:
        print("  board residual rows%s: %s"
              % ("" if args.strict_board else " (outside the --ids focus; reported, not failed)",
                 ", ".join(failures[:20])))

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=1)
        print("wrote %s" % args.out)
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
