"""Money-readiness audit for the Gainer Predictor's live picks.

Why this exists
---------------
``gainer-predictor.yml`` carried an inline "Validate proof-protocol metadata"
step requiring ``pf``, ``sharpe``, ``n``, ``wr`` and ``oos_pf`` -- five
**backtest** metrics. The producer it validates
(``incubator/agents/claude_code_01/gainer_scoring_service.py --save``) emits a
live momentum *score*, not a backtest: a pick's keys are ``symbol``, ``price``,
``composite``, ``confidence``, ``sl``, ``tp``, ``rr_ratio``, ``signals_fired``,
``signals_count``, ``rsi14``, ``rsi7``, ``atr``, ``velocity_*``.

So every hourly run scored 20 picks, found all five keys absent on every one and
posted 10 ``::warning::Gainer pick N missing proof-protocol keys`` annotations
(measured on run 51611911106, 2026-12-24 15:11Z). A warning firing on 100% of
the picks carries no signal and drowns the ones that do -- a missing stop.

What is checked instead
-----------------------
For a *live* pick the money-readiness question is not "was this backtested", it
is "can this be acted on and ranked". Two failure classes, deliberately
different:

``error`` (exit 1 -- the payload is unusable, publish nothing)
  - the file is missing or unreadable;
  - the payload carries no candidate list at all (``top``/``picks``/
    ``all_scores``/``candidates``), i.e. the producer changed shape;
  - picks were scored but not one buy is actionable, so the run's headline
    output is worthless.

``warning`` (published, annotated, still green)
  - one buy pick with no usable stop or target (missing, or not a finite
    positive number) -- that pick cannot be sized;
  - one buy pick with no numeric ``confidence`` -- that pick cannot be ranked;
  - one buy pick whose ``rr_ratio`` is missing or not positive.

The split matters: a single unsized pick must not stop the other nineteen from
reaching the ledger, but it must never be silent either.

Backtest metrics are reported when a producer does emit them, and are never
required: a missing ``pf`` on a live score is not a defect.

Usage
-----
    python tools/gainer_proof_check.py <path-to-gainer_scores_latest.json>

Exit codes: 0 publishable, 1 not publishable, 2 bad invocation.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

# Reported when present, never required: backtest metrics, not live ones.
BACKTEST_KEYS = ("pf", "sharpe", "n", "wr", "oos_pf")

# Keys that may carry the candidate list, in order of preference.
CANDIDATE_KEYS = ("top", "picks", "all_scores", "candidates")


def _num(value: Any) -> float | None:
    """Return ``value`` as a finite float, or None. Rejects bools and strings."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    out = float(value)
    return out if math.isfinite(out) else None


def candidates(payload: Any) -> list[dict[str, Any]] | None:
    """Return the candidate list, or None when the payload carries none.

    ``None`` and ``[]`` are deliberately different: a payload whose ``top`` is
    an empty list says "scanned, found nothing", while a payload with no
    candidate key at all says "this is not the shape we expect".
    """
    if isinstance(payload, list):
        return [p for p in payload if isinstance(p, dict)]
    if not isinstance(payload, dict):
        return None
    for key in CANDIDATE_KEYS:
        value = payload.get(key)
        if isinstance(value, list):
            return [p for p in value if isinstance(p, dict)]
    return None


def audit(payload: Any) -> dict[str, Any]:
    """Audit one saved gainer payload. Pure: no I/O beyond the given object."""
    picks = candidates(payload)
    if picks is None:
        return {
            "checked": 0,
            "buys": 0,
            "actionable": 0,
            "with_backtest_metrics": 0,
            "errors": [
                "no candidate list in the payload (looked for "
                + ", ".join(CANDIDATE_KEYS)
                + ") - the producer changed shape, so nothing could be audited"
            ],
            "warnings": [],
            "publishable": False,
        }

    errors: list[str] = []
    warnings: list[str] = []
    buys = actionable = with_backtest = 0

    for idx, pick in enumerate(picks):
        if not bool(pick.get("is_buy")):
            continue
        buys += 1
        symbol = str(pick.get("symbol") or f"#{idx}")
        if any(k in pick for k in BACKTEST_KEYS):
            with_backtest += 1

        confidence = _num(pick.get("confidence"))
        sl = _num(pick.get("sl"))
        tp = _num(pick.get("tp"))
        rr = _num(pick.get("rr_ratio"))

        sized = sl is not None and sl > 0 and tp is not None and tp > 0
        ranked = confidence is not None
        if sized and ranked:
            actionable += 1
        if not sized:
            warnings.append(
                f"{symbol}: buy pick is not sizeable - "
                f"sl={pick.get('sl')!r}, tp={pick.get('tp')!r}"
            )
        if not ranked:
            warnings.append(
                f"{symbol}: buy pick has no numeric confidence "
                f"({pick.get('confidence')!r}) - cannot be ranked"
            )
        if rr is None or rr <= 0:
            warnings.append(
                f"{symbol}: rr_ratio={pick.get('rr_ratio')!r} - reward/risk not computable"
            )

    if buys and not actionable:
        errors.append(
            f"0 of {buys} buy pick(s) are actionable (each needs a positive stop, "
            "a positive target and a numeric confidence) - nothing here is tradeable"
        )

    return {
        "checked": len(picks),
        "buys": buys,
        "actionable": actionable,
        "with_backtest_metrics": with_backtest,
        "errors": errors,
        "warnings": warnings,
        "publishable": not errors,
    }


def report(result: dict[str, Any]) -> list[str]:
    """Render the audit as workflow annotations plus a human summary line."""
    lines: list[str] = []
    lines.extend(f"::error::Gainer: {e}" for e in result["errors"])
    lines.extend(f"::warning::Gainer: {w}" for w in result["warnings"])

    if result["errors"]:
        lines.append(
            "MONEY-READINESS FAILED - this run's picks are not publishable and "
            "must not be committed"
        )
        return lines

    if result["buys"]:
        lines.append(
            f"{result['actionable']}/{result['buys']} buy pick(s) actionable "
            f"(positive stop + target + confidence) out of {result['checked']} scored"
        )
        if result["with_backtest_metrics"]:
            lines.append(
                f"{result['with_backtest_metrics']} pick(s) also carry backtest "
                f"metrics ({', '.join(BACKTEST_KEYS)}) - informational only"
            )
        else:
            lines.append(
                "no backtest metrics present - expected for a live momentum "
                "score, not a defect"
            )
    elif result["checked"]:
        lines.append(
            f"{result['checked']} pick(s) scored, none flagged is_buy - nothing to publish"
        )
    else:
        lines.append("no candidates scored this run - nothing to audit")
    return lines


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(f"usage: {argv[0]} <gainer_scores_latest.json>", file=sys.stderr)
        return 2

    path = Path(argv[1])
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"::error::Gainer: payload not found at {path}")
        return 1
    except (OSError, ValueError) as exc:
        print(f"::error::Gainer: cannot read {path}: {exc}")
        return 1

    result = audit(payload)
    for line in report(result):
        print(line)
    return 0 if result["publishable"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
