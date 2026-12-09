"""HyroTrader prop-challenge gate — the five challenge rules, applied to picks.

`tools/hyro_filter_from_dashboard.py` calls this on every hyro-daily run:

    from alpha_engine.prop_challenge_gate import prop_challenge_gate
    result = prop_challenge_gate(picks, challenge_cfg, account_state,
                                 conservative=True)
    result.accepted   # list of pick dicts that satisfy the rules
    result.rejected   # list of {"symbol", "pick_id", "reason", "detail"}
    result.summary()  # {"accepted_count", "rejected_count", "breach_count",
                      #  "rejections_by_reason"}

Everything below is taken from the repo's own prop-challenge sources — no
invented thresholds:

  * docs/PROP_BET_CHALLENGE_PICKS_APRIL2026.md — free-trial terms:
    10k USDT account, 5% profit target, 5% daily drawdown, 10% max loss,
    >= 5 trading days, stop loss mandatory.
  * docs/HYROTRADER_CHALLENGE_STRATEGY.md — locked 5K profile:
    0.75% recommended risk per trade, 3% hard risk cap, -2.5% daily soft stop
    (no new trades), -5% daily limit, -10% trailing max loss, 40% consistency.
  * tools/hyrotrader_merge_defaults.json — machine-readable challenge config
    (account_size_usdt, phase targets, max_daily_loss_*, max_overall_loss_*,
    hyro_max_risk_per_trade_pct, recommended_conservative_risk_pct,
    consistency_rule_pct_of_eval_profit, consistency_max_profit_day_*).
  * reports/hyrotrader_prop_firm_audit_2026_05_12.md — consistency rule as
    ~$200/day in phase 1 and ~$100/day in phase 2.

The five rules enforced here:

  1. Stop loss obligatory — every pick needs an entry and a stop on the
     correct side of it (Hyro requires a hard SL on the platform).
  2. Max risk per trade — 3% of the account hard cap; 0.75% when the caller
     asks for the conservative profile.
  3. Max daily loss — -5% is a hard breach; at the -2.5% daily soft stop no
     new picks may be opened.
  4. Max overall (trailing) loss — -10% from the high-water equity, or from
     the challenge start baseline when no high-water mark is known.
  5. Consistency — a single day's profit may not exceed 40% of the phase
     profit target (~$200 phase 1 / ~$100 phase 2), including the profit the
     candidate pick is projecting.

`breach_count` counts account-level rules that are *already* broken by the
account state (daily loss, overall loss, consistency cap). Pick-level rule
violations are reported through `rejected` /
`rejections_by_reason`, not as breaches.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

__all__ = [
    "ChallengeDefaults",
    "GateResult",
    "prop_challenge_gate",
    "DEFAULT_CHALLENGE",
]

# Grounded in tools/hyrotrader_merge_defaults.json + the two challenge docs.
DEFAULT_CHALLENGE: dict[str, Any] = {
    "account_size_usdt": 5000,
    "phase1_profit_target_usdt": 500,
    "phase2_profit_target_usdt": 250,
    "phase1_profit_target_pct": 10,
    "phase2_profit_target_pct": 5,
    "max_daily_loss_pct": 5,
    "max_daily_loss_usdt": 250,
    "daily_soft_stop_pct": 2.5,
    "daily_soft_stop_usdt": 125,
    "max_overall_loss_pct": 10,
    "max_overall_loss_usdt": 500,
    "hyro_max_risk_per_trade_pct": 3,
    "hyro_max_risk_per_trade_usdt": 150,
    "recommended_conservative_risk_pct": 0.75,
    "recommended_conservative_risk_usdt": 37.5,
    "stop_loss_obligatory": True,
    "consistency_rule_pct_of_eval_profit": 40,
    "consistency_max_profit_day_phase1_usdt": 200,
    "consistency_max_profit_day_phase2_usdt": 100,
}

_EPS = 1e-9


def _f(value: Any, default: float | None = 0.0) -> float | None:
    """Best-effort float coercion; None stays None (unlike float(None))."""
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _first_positive(*values: Any) -> float | None:
    for v in values:
        f = _f(v, None)
        if f is not None and f > 0:
            return f
    return None


@dataclass(frozen=True)
class ChallengeDefaults:
    """Resolved challenge thresholds (config overrides, then doc defaults)."""

    account_size: float
    phase: int
    profit_target_usdt: float
    max_risk_usdt: float
    conservative_risk_usdt: float
    max_daily_loss_usdt: float
    daily_soft_stop_usdt: float
    max_overall_loss_usdt: float
    consistency_cap_usdt: float
    stop_loss_obligatory: bool


def _resolve_phase(challenge_cfg: dict) -> int:
    for key in ("phase", "current_phase", "active_phase", "step"):
        raw = str(challenge_cfg.get(key) or "").strip().lower()
        if raw in {"2", "phase2", "phase_2", "step2", "step_2"}:
            return 2
        if raw in {"1", "phase1", "phase_1", "step1", "step_1"}:
            return 1
    mode = str(challenge_cfg.get("active_mode") or "").strip().lower()
    # "evaluation_5k_two_step" is phase 1; only an explicit phase-2 marker
    # moves the cap.
    if any(marker in mode for marker in ("phase2", "phase_2", "step2", "step_2")):
        return 2
    return 1


def _resolve_defaults(challenge_cfg: dict | None) -> ChallengeDefaults:
    # Only caller-supplied values are treated as absolute USD amounts; the
    # USD defaults in DEFAULT_CHALLENGE are tied to the 5K profile, so any
    # other account size derives them from the percentage limits instead.
    user = challenge_cfg if isinstance(challenge_cfg, dict) else {}

    account = _first_positive(
        user.get("account_size_usdt"),
        user.get("challenge_start_equity_usdt"),
    ) or float(DEFAULT_CHALLENGE["account_size_usdt"])

    phase = _resolve_phase(user)
    if phase == 2:
        target_pct = _first_positive(
            user.get("phase2_profit_target_pct"),
            DEFAULT_CHALLENGE["phase2_profit_target_pct"],
        )
        target = _first_positive(user.get("phase2_profit_target_usdt")) or (
            account * target_pct / 100.0
        )
        consistency_cap = _first_positive(
            user.get("consistency_max_profit_day_phase2_usdt")
        )
    else:
        target_pct = _first_positive(
            user.get("phase1_profit_target_pct"),
            DEFAULT_CHALLENGE["phase1_profit_target_pct"],
        )
        target = _first_positive(user.get("phase1_profit_target_usdt")) or (
            account * target_pct / 100.0
        )
        consistency_cap = _first_positive(
            user.get("consistency_max_profit_day_phase1_usdt")
        )

    consistency_pct = _first_positive(
        user.get("consistency_rule_pct_of_eval_profit"),
        DEFAULT_CHALLENGE["consistency_rule_pct_of_eval_profit"],
    )
    if consistency_cap is None:
        consistency_cap = target * consistency_pct / 100.0

    max_risk = _first_positive(user.get("hyro_max_risk_per_trade_usdt")) or (
        account
        * _first_positive(
            user.get("hyro_max_risk_per_trade_pct"),
            DEFAULT_CHALLENGE["hyro_max_risk_per_trade_pct"],
        )
        / 100.0
    )

    conservative_risk = _first_positive(
        user.get("recommended_conservative_risk_usdt")
    ) or (
        account
        * _first_positive(
            user.get("recommended_conservative_risk_pct"),
            DEFAULT_CHALLENGE["recommended_conservative_risk_pct"],
        )
        / 100.0
    )

    max_daily = _first_positive(user.get("max_daily_loss_usdt")) or (
        account
        * _first_positive(
            user.get("max_daily_loss_pct"), DEFAULT_CHALLENGE["max_daily_loss_pct"]
        )
        / 100.0
    )

    soft_stop = _first_positive(user.get("daily_soft_stop_usdt")) or (
        account
        * _first_positive(
            user.get("daily_soft_stop_pct"), DEFAULT_CHALLENGE["daily_soft_stop_pct"]
        )
        / 100.0
    )

    max_overall = _first_positive(user.get("max_overall_loss_usdt")) or (
        account
        * _first_positive(
            user.get("max_overall_loss_pct"), DEFAULT_CHALLENGE["max_overall_loss_pct"]
        )
        / 100.0
    )

    obligatory = user.get("stop_loss_obligatory", True)
    if isinstance(obligatory, str):
        obligatory = obligatory.strip().lower() not in {"0", "false", "no", "off"}
    else:
        obligatory = bool(obligatory)

    return ChallengeDefaults(
        account_size=account,
        phase=phase,
        profit_target_usdt=target,
        max_risk_usdt=max_risk,
        conservative_risk_usdt=conservative_risk,
        max_daily_loss_usdt=max_daily,
        daily_soft_stop_usdt=soft_stop,
        max_overall_loss_usdt=max_overall,
        consistency_cap_usdt=consistency_cap,
        stop_loss_obligatory=obligatory,
    )


@dataclass
class GateResult:
    """Outcome of one gate pass. `accepted` holds the original pick objects."""

    accepted: list = field(default_factory=list)
    rejected: list = field(default_factory=list)
    breaches: list = field(default_factory=list)
    reason_counts: dict = field(default_factory=dict)

    def summary(self) -> dict:
        return {
            "accepted_count": len(self.accepted),
            "rejected_count": len(self.rejected),
            "breach_count": len(self.breaches),
            "rejections_by_reason": dict(sorted(self.reason_counts.items())),
        }


def _reject(result: GateResult, pick: Any, reason: str, detail: str = "") -> None:
    symbol = None
    pick_id = None
    if isinstance(pick, dict):
        symbol = pick.get("symbol") or pick.get("symbol_hint")
        pick_id = pick.get("id")
    result.rejected.append(
        {
            "symbol": symbol,
            "pick_id": pick_id,
            "reason": reason,
            "detail": detail,
        }
    )
    result.reason_counts[reason] = result.reason_counts.get(reason, 0) + 1


def _account_metrics(account_state: dict, d: ChallengeDefaults) -> dict:
    state = account_state if isinstance(account_state, dict) else {}
    equity = _f(state.get("equity_usdt"), None)
    if equity is None:
        equity = d.account_size
    day_start = _f(state.get("day_start_equity_usdt"), None)
    if day_start is None:
        day_start = equity

    realized = _f(state.get("today_realized_pnl_usdt"), None)
    if realized is None:
        realized = equity - day_start
    unrealized = _f(state.get("today_unrealized_pnl_usdt"), 0.0) or 0.0
    daily_pnl = realized + unrealized

    # Daily loss used: the worst of the running P&L and the declared meter.
    declared_daily = _f(state.get("daily_drawdown_used_usdt"), 0.0) or 0.0
    daily_loss = max(0.0, -daily_pnl, declared_daily)

    high_water = _f(state.get("high_water_equity_usdt"), None)
    cumulative = _f(state.get("cumulative_pnl_usdt"), None)
    dd_from_peak = (high_water - equity) if high_water is not None else 0.0
    dd_from_start = -cumulative if cumulative is not None and cumulative < 0 else 0.0
    declared_overall = _f(state.get("overall_drawdown_used_usdt"), 0.0) or 0.0
    overall_loss = max(0.0, dd_from_peak, dd_from_start, declared_overall)

    return {
        "equity": equity,
        "day_start": day_start,
        "today_realized": realized,
        "today_unrealized": unrealized,
        "daily_pnl": daily_pnl,
        "daily_loss": daily_loss,
        "overall_loss": overall_loss,
    }


def _risk_blocks(pick: dict) -> tuple[float | None, float | None]:
    """Risk (USDT) carried by the pick's conservative / max sizing blocks."""
    def block_risk(key: str) -> float | None:
        block = pick.get(key)
        if isinstance(block, dict):
            value = _f(block.get("risk_amount_usdt"), None)
            if value is not None:
                return value
        return None

    return block_risk("position_size_conservative"), block_risk("position_size_max")


def _pick_profit_potential(pick: dict, account: float) -> float:
    """Profit the pick projects at TP (USDT), 0 when unknown."""
    explicit = _f(pick.get("potential_profit_at_tp"), None)
    if explicit is not None:
        return max(0.0, explicit)

    entry = _f(pick.get("entry_price"), None)
    tp = _f(pick.get("take_profit"), None)
    stop = _f(pick.get("stop_loss"), None)
    if entry and tp and stop and entry != stop:
        # Implied size at the conservative risk budget, then value the move.
        risk_budget = account * 0.0075
        units = risk_budget / abs(entry - stop)
        return max(0.0, abs(tp - entry) * units)
    return 0.0


def _pick_stop_valid(pick: dict) -> tuple[bool, str]:
    entry = _f(pick.get("entry_price"), None)
    stop = _f(pick.get("stop_loss"), None)
    if entry is None or entry <= 0:
        return False, "missing_entry_price"
    if stop is None or stop <= 0:
        return False, "missing_stop_loss"
    if abs(entry - stop) <= _EPS:
        return False, "invalid_stop_loss:degenerate"

    direction = str(pick.get("direction") or pick.get("side") or "").strip().upper()
    if direction in {"BUY"}:
        direction = "LONG"
    elif direction in {"SELL"}:
        direction = "SHORT"
    if direction == "LONG" and stop >= entry:
        return False, "invalid_stop_loss:long_stop_not_below_entry"
    if direction == "SHORT" and stop <= entry:
        return False, "invalid_stop_loss:short_stop_not_above_entry"
    return True, ""


def prop_challenge_gate(
    picks: Iterable[dict] | None,
    challenge_cfg: dict | None,
    account_state: dict | None,
    conservative: bool = True,
) -> GateResult:
    """Apply the five HyroTrader challenge rules to `picks`.

    Args:
        picks: pick dicts (same shape as hyrotrader_picks.json entries).
        challenge_cfg: the `challenge` block from hyrotrader_picks.json /
            tools/hyrotrader_merge_defaults.json. Missing keys fall back to
            the documented Hyro 5K defaults.
        account_state: the `account_snapshot` block (equity, day-start
            equity, realized/unrealized P&L, high-water mark, drawdown meters).
        conservative: use the 0.75% recommended risk per trade instead of the
            3% Hyro hard cap.

    Returns:
        GateResult with `.accepted`, `.rejected`, `.summary()`.
    """
    defaults = _resolve_defaults(challenge_cfg)
    metrics = _account_metrics(account_state or {}, defaults)
    result = GateResult()

    # ---- Account-level rules: breaches halt new risk entirely. -------------
    if metrics["daily_loss"] + _EPS >= defaults.max_daily_loss_usdt:
        result.breaches.append("daily_loss")
        halt_reason = "daily_loss_breached"
        halt_detail = (
            f"daily loss ${metrics['daily_loss']:.2f} >= "
            f"${defaults.max_daily_loss_usdt:.2f} daily limit"
        )
    elif metrics["daily_loss"] + _EPS >= defaults.daily_soft_stop_usdt:
        halt_reason = "daily_soft_stop"
        halt_detail = (
            f"daily loss ${metrics['daily_loss']:.2f} >= soft stop "
            f"${defaults.daily_soft_stop_usdt:.2f} soft-stop limit"
        )
    else:
        halt_reason = ""
        halt_detail = ""

    if metrics["overall_loss"] + _EPS >= defaults.max_overall_loss_usdt:
        result.breaches.append("overall_loss")
        if not halt_reason:
            halt_reason = "overall_loss_breached"
            halt_detail = (
                f"overall drawdown ${metrics['overall_loss']:.2f} >= "
                f"${defaults.max_overall_loss_usdt:.2f} overall limit"
            )

    consistency_cap = defaults.consistency_cap_usdt
    realized_today = max(0.0, metrics["today_realized"])
    consistency_already_hit = consistency_cap > 0 and realized_today + _EPS >= consistency_cap
    if consistency_already_hit:
        result.breaches.append("consistency_max_day_profit")

    # ---- Pick-level rules. -------------------------------------------------
    risk_cap = defaults.conservative_risk_usdt if conservative else defaults.max_risk_usdt
    risk_profile = "conservative" if conservative else "hard_cap"
    hard_cap = defaults.max_risk_usdt

    for pick in picks or []:
        if not isinstance(pick, dict):
            _reject(result, pick, "invalid_pick", "pick is not a mapping")
            continue

        if halt_reason:
            _reject(result, pick, halt_reason, halt_detail)
            continue

        if defaults.stop_loss_obligatory:
            ok, stop_reason = _pick_stop_valid(pick)
            if not ok:
                _reject(result, pick, stop_reason.split(":", 1)[0], stop_reason)
                continue

        conservative_risk, max_risk = _risk_blocks(pick)
        effective_risk = conservative_risk if conservative_risk is not None else risk_cap
        if effective_risk > risk_cap + _EPS:
            _reject(
                result,
                pick,
                "risk_per_trade_exceeded",
                f"{risk_profile} risk ${effective_risk:.2f} > ${risk_cap:.2f}",
            )
            continue
        if max_risk is not None and max_risk > hard_cap + _EPS:
            _reject(
                result,
                pick,
                "risk_per_trade_exceeded",
                f"max risk ${max_risk:.2f} > Hyro 3% cap ${hard_cap:.2f}",
            )
            continue

        if consistency_cap > 0:
            projected = realized_today + _pick_profit_potential(pick, defaults.account_size)
            if projected > consistency_cap + _EPS:
                _reject(
                    result,
                    pick,
                    "consistency_cap_reached",
                    f"projected day profit ${projected:.2f} > "
                    f"{DEFAULT_CHALLENGE['consistency_rule_pct_of_eval_profit']}% cap "
                    f"${consistency_cap:.2f} (phase {defaults.phase})",
                )
                continue

        result.accepted.append(pick)

    return result
