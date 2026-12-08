"""
Master-Picks Performance Tracker

Tracks all signals sent to #master-picks Discord channel
Monitors performance and calculates health-score
Shows active picks with unrealized P/L and closed picks with realized P/L
"""

import json
import os
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

# EST timezone handling
try:
    from zoneinfo import ZoneInfo
    HAS_ZONEINFO = True
except ImportError:
    HAS_ZONEINFO = False
    logger.warning("zoneinfo not available, using manual EST offset")

DATA_DIR = Path(__file__).resolve().parent / "data"
TRACKER_FILE = DATA_DIR / "master_picks_tracker.json"
HISTORY_FILE = DATA_DIR / "master_picks_history.json"


def to_est(timestamp_str: str) -> str:
    """Convert ISO timestamp to EST/EDT formatted string"""
    if not timestamp_str:
        return "N/A"
    
    try:
        # Parse the timestamp
        ts = timestamp_str.replace('Z', '+00:00')
        dt = datetime.fromisoformat(ts)
        
        # Ensure it's UTC aware
        if dt.tzinfo is None:
            import datetime as dt_module
            dt = dt.replace(tzinfo=dt_module.timezone.utc)
        
        # Convert to EST/EDT (UTC-5 or UTC-4)
        if HAS_ZONEINFO:
            est_tz = ZoneInfo("America/New_York")
            dt_est = dt.astimezone(est_tz)
        else:
            # Manual offset (EST = UTC-5 standard time)
            # Note: This doesn't account for DST, but is close enough
            dt_est = dt - timedelta(hours=5)
        
        return dt_est.strftime("%m/%d %H:%M EST")
    except Exception as e:
        logger.error(f"Error converting timestamp: {e}")
        return timestamp_str[:16] if len(timestamp_str) > 16 else timestamp_str


def get_current_price(symbol: str) -> Optional[float]:
    """Get current market price for a symbol"""
    # Try to get from crypto_data.db first
    try:
        import sqlite3
        db_path = Path("crypto_data.db")
        if db_path.exists():
            conn = sqlite3.connect(str(db_path))
            cursor = conn.cursor()
            
            # Try different table names
            for table in ['crypto_prices', 'prices', 'market_data']:
                try:
                    cursor.execute(
                        f"SELECT price FROM {table} WHERE symbol = ? ORDER BY timestamp DESC LIMIT 1",
                        (symbol,)
                    )
                    result = cursor.fetchone()
                    if result and result[0]:
                        conn.close()
                        return float(result[0])
                except:
                    continue
            conn.close()
    except Exception as e:
        logger.debug(f"DB price lookup failed for {symbol}: {e}")
    
    # Try to get from consensus output
    try:
        consensus_file = DATA_DIR / "consensus_output.json"
        if consensus_file.exists():
            with open(consensus_file, 'r') as f:
                data = json.load(f)
                signals = data.get('signals', {})
                if symbol in signals:
                    sig_data = signals[symbol]
                    # Look for current price in signals
                    for sig in sig_data.get('signals', []):
                        if 'current_price' in sig:
                            return float(sig['current_price'])
                        if 'entry_price' in sig:
                            return float(sig['entry_price'])
    except Exception as e:
        logger.debug(f"Consensus price lookup failed for {symbol}: {e}")
    
    return None


def calculate_unrealized_pnl(pick: Dict, current_price: float) -> float:
    """Calculate unrealized P/L percentage"""
    entry = pick.get('entry_price', 0)
    if not entry or not current_price:
        return 0.0
    
    direction = pick.get('direction', 'LONG')
    if direction == 'LONG':
        return ((current_price - entry) / entry) * 100
    else:
        return ((entry - current_price) / entry) * 100


def format_pnl(pnl: float) -> str:
    """Format P/L with sign and color indicator"""
    if pnl is None:
        return "N/A"
    sign = "+" if pnl >= 0 else ""
    return f"{sign}{pnl:.2f}%"


def get_pnl_percent(pick: Dict) -> Optional[float]:
    """Return a pick's realized P/L as a float, or ``None`` when it is unknown.

    ``MasterPick.pnl_percent`` is ``Optional[float]``: an active pick has
    ``None`` until it closes, and a closed pick with no exit price keeps
    ``None``. ``dict.get("pnl_percent", 0)`` returns that ``None`` (the key
    exists), so any ``> 0`` comparison against it raises
    ``TypeError: '>' not supported between instances of 'NoneType' and 'int'``.
    Every metric calculation must go through this coercion, and must treat
    ``None`` as "unscored", never as a 0% trade.
    """
    raw = pick.get("pnl_percent")
    if raw is None:
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    # Reject NaN / inf: they poison sums and look like data in an embed
    if value != value or value in (float("inf"), float("-inf")):
        return None
    return value


TRACKER_FILE = DATA_DIR / "master_picks_tracker.json"
HISTORY_FILE = DATA_DIR / "master_picks_history.json"


@dataclass
class MasterPick:
    """Represents a single master-pick signal"""
    id: str
    timestamp: str
    symbol: str
    direction: str
    entry_price: float
    tp_price: float
    sl_price: float
    confidence: float
    systems: List[str]
    status: str = "active"  # active, hit_tp, hit_sl, expired, manual_close
    exit_price: Optional[float] = None
    exit_time: Optional[str] = None
    pnl_percent: Optional[float] = None
    notes: str = ""
    
    @property
    def r_multiple(self) -> Optional[float]:
        """Calculate R-multiple (profit in terms of risk units)"""
        if self.pnl_percent is None:
            return None
        risk_percent = abs(self.tp_price - self.sl_price) / self.entry_price * 100
        if risk_percent == 0:
            return None
        return self.pnl_percent / risk_percent
    
    @property
    def duration_hours(self) -> Optional[float]:
        """Calculate trade duration in hours"""
        if not self.exit_time:
            return None
        entry = datetime.fromisoformat(self.timestamp.replace('Z', '+00:00'))
        exit_t = datetime.fromisoformat(self.exit_time.replace('Z', '+00:00'))
        return (exit_t - entry).total_seconds() / 3600


class MasterPicksTracker:
    """Tracks and monitors master-picks performance"""
    
    def __init__(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.tracker_data = self._load_tracker()
        self.history_data = self._load_history()
    
    def _load_tracker(self) -> Dict:
        """Load current tracker data"""
        if TRACKER_FILE.exists():
            try:
                with open(TRACKER_FILE, 'r') as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Error loading tracker: {e}")
        return {
            "version": "1.0",
            "last_updated": datetime.utcnow().isoformat(),
            "active_picks": [],
            "stats": {
                "total_picks": 0,
                "winning_picks": 0,
                "losing_picks": 0,
                "total_pnl": 0.0
            }
        }
    
    def _load_history(self) -> List[Dict]:
        """Load historical closed picks"""
        if HISTORY_FILE.exists():
            try:
                with open(HISTORY_FILE, 'r') as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Error loading history: {e}")
        return []
    
    def _save_tracker(self):
        """Save tracker data"""
        self.tracker_data["last_updated"] = datetime.utcnow().isoformat()
        with open(TRACKER_FILE, 'w') as f:
            json.dump(self.tracker_data, f, indent=2)
    
    def _save_history(self):
        """Save history data"""
        with open(HISTORY_FILE, 'w') as f:
            json.dump(self.history_data, f, indent=2)
    
    def add_pick(self, signal: Dict, systems: List[str]) -> str:
        """Add a new master-pick to tracking"""
        pick_id = f"{signal['symbol']}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
        
        pick = MasterPick(
            id=pick_id,
            timestamp=datetime.utcnow().isoformat(),
            symbol=signal['symbol'],
            direction=signal['direction'],
            entry_price=signal.get('entry_price', 0),
            tp_price=signal.get('tp_price', 0),
            sl_price=signal.get('sl_price', 0),
            confidence=signal.get('consensus_score', signal.get('confidence', 0)),
            systems=systems,
            status="active"
        )
        
        # Add to active picks
        self.tracker_data["active_picks"].append(asdict(pick))
        self.tracker_data["stats"]["total_picks"] += 1
        self._save_tracker()
        
        logger.info(f"Added master-pick: {pick_id}")
        return pick_id
    
    def update_pick_status(self, pick_id: str, status: str, 
                           exit_price: Optional[float] = None,
                           notes: str = "") -> bool:
        """Update status of an active pick"""
        for pick in self.tracker_data["active_picks"]:
            if pick["id"] == pick_id:
                pick["status"] = status
                pick["exit_time"] = datetime.utcnow().isoformat()
                pick["exit_price"] = exit_price
                pick["notes"] = notes
                
                # Calculate PnL
                if exit_price:
                    if pick["direction"] == "LONG":
                        pick["pnl_percent"] = ((exit_price - pick["entry_price"]) / 
                                               pick["entry_price"] * 100)
                    else:
                        pick["pnl_percent"] = ((pick["entry_price"] - exit_price) / 
                                               pick["entry_price"] * 100)
                
                # Move to history if closed
                if status in ["hit_tp", "hit_sl", "expired", "manual_close"]:
                    self.history_data.append(pick)
                    self.tracker_data["active_picks"].remove(pick)
                    
                    # Update stats — a close with no exit price has an unknown
                    # P/L (None); count it separately instead of comparing it
                    # with 0 (TypeError) or silently booking it as 0%.
                    pnl = get_pnl_percent(pick)
                    if pnl is None:
                        stats = self.tracker_data["stats"]
                        stats["unscored_picks"] = stats.get("unscored_picks", 0) + 1
                    else:
                        if pnl > 0:
                            self.tracker_data["stats"]["winning_picks"] += 1
                        else:
                            self.tracker_data["stats"]["losing_picks"] += 1
                        self.tracker_data["stats"]["total_pnl"] += pnl
                
                self._save_tracker()
                self._save_history()
                return True
        
        return False
    
    def get_active_picks(self) -> List[Dict]:
        """Get all currently active picks"""
        return self.tracker_data["active_picks"]
    
    def get_recent_history(self, days: int = 30) -> List[Dict]:
        """Get picks from last N days"""
        cutoff = datetime.utcnow() - timedelta(days=days)
        recent = []
        for pick in self.history_data:
            try:
                pick_time = datetime.fromisoformat(pick["timestamp"].replace('Z', '+00:00'))
                if pick_time >= cutoff:
                    recent.append(pick)
            except:
                continue
        return recent
    
    def calculate_health_score(self, days: int = 7) -> Dict:
        """
        Calculate comprehensive health score for master-picks
        Returns score 0-100 with breakdown
        """
        recent_picks = self.get_recent_history(days)
        
        # Add active picks that are older than 1 hour (avoid skewing with brand new picks)
        one_hour_ago = datetime.utcnow() - timedelta(hours=1)
        for pick in self.tracker_data["active_picks"]:
            try:
                pick_time = datetime.fromisoformat(pick["timestamp"].replace('Z', '+00:00'))
                if pick_time < one_hour_ago:
                    recent_picks.append(pick)
            except:
                continue
        
        # Active picks carry pnl_percent=None until they close, so split the
        # sample into picks with a known realized P/L and picks without one.
        # Unknown P/L is reported honestly rather than coerced to 0% or
        # compared with an int (which raised TypeError before this split).
        scored_picks = []
        for pick in recent_picks:
            pnl = get_pnl_percent(pick)
            if pnl is not None:
                scored_picks.append((pick, pnl))

        tracked_picks = len(recent_picks)
        unscored_picks = tracked_picks - len(scored_picks)

        if not scored_picks:
            # No fabricated neutral score: the embed says "n/a" instead of
            # claiming a 50/100 grade it cannot support.
            return {
                "overall_score": None,
                "grade": "N/A (no realized P/L yet)",
                "win_rate": None,
                "profit_factor": None,
                "avg_trade": None,
                "total_trades": 0,
                "tracked_picks": tracked_picks,
                "unscored_picks": unscored_picks,
                "gross_profit": 0,
                "gross_loss": 0,
                "period_days": days,
                "components": {
                    "win_rate_score": None,
                    "profit_factor_score": None,
                    "consistency_score": None,
                    "recency_score": None
                }
            }

        # Calculate metrics from the picks whose P/L is actually known
        winning_trades = [pnl for _, pnl in scored_picks if pnl > 0]
        losing_trades = [pnl for _, pnl in scored_picks if pnl <= 0]
        
        total_trades = len(scored_picks)
        win_rate = len(winning_trades) / total_trades * 100
        
        gross_profit = sum(winning_trades)
        gross_loss = abs(sum(losing_trades))
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')
        
        avg_trade = sum(pnl for _, pnl in scored_picks) / total_trades
        
        # Calculate component scores (0-100)
        # Win rate: 50%+ is good (100 score), <30% is bad (0 score)
        win_rate_score = min(100, max(0, (win_rate - 30) / 20 * 100))
        
        # Profit factor: 2.0+ is excellent (100), 1.0 is breakeven (50), <0.5 is bad (0)
        if profit_factor == float('inf'):
            profit_factor_score = 100
        else:
            profit_factor_score = min(100, max(0, (profit_factor - 0.5) / 1.5 * 100))
        
        # Consistency: Standard deviation of returns (lower is better)
        if len(scored_picks) > 1:
            import statistics
            returns = [pnl for _, pnl in scored_picks]
            try:
                std_dev = statistics.stdev(returns)
                # Lower std dev is better, target <5% std dev
                consistency_score = min(100, max(0, (10 - std_dev) / 10 * 100))
            except:
                consistency_score = 50
        else:
            consistency_score = 50
        
        # Recency: More recent trades = more reliable data
        # Scale from 0-20 trades (0 trades = 0 score, 20+ = 100)
        recency_score = min(100, total_trades / 20 * 100)
        
        # Calculate overall score (weighted average)
        overall_score = (
            win_rate_score * 0.35 +
            profit_factor_score * 0.30 +
            consistency_score * 0.20 +
            recency_score * 0.15
        )
        
        # Determine grade
        if overall_score >= 80:
            grade = "A (Excellent)"
        elif overall_score >= 65:
            grade = "B (Good)"
        elif overall_score >= 50:
            grade = "C (Fair)"
        elif overall_score >= 35:
            grade = "D (Poor)"
        else:
            grade = "F (Failing)"
        
        return {
            "overall_score": round(overall_score, 1),
            "grade": grade,
            "win_rate": round(win_rate, 1),
            "profit_factor": round(profit_factor, 2) if profit_factor != float('inf') else "∞",
            "avg_trade": round(avg_trade, 2),
            "total_trades": total_trades,
            "tracked_picks": tracked_picks,
            "unscored_picks": unscored_picks,
            "period_days": days,
            "gross_profit": round(gross_profit, 2),
            "gross_loss": round(gross_loss, 2),
            "components": {
                "win_rate_score": round(win_rate_score, 1),
                "profit_factor_score": round(profit_factor_score, 1),
                "consistency_score": round(consistency_score, 1),
                "recency_score": round(recency_score, 1)
            }
        }
    
    def get_active_picks_with_pnl(self) -> List[Dict]:
        """Get active picks with current unrealized P/L"""
        active = []
        for pick in self.tracker_data["active_picks"]:
            current_price = get_current_price(pick["symbol"])
            unrealized_pnl = None
            if current_price:
                unrealized_pnl = calculate_unrealized_pnl(pick, current_price)
            
            active.append({
                **pick,
                "current_price": current_price,
                "unrealized_pnl": unrealized_pnl,
                "entry_time_est": to_est(pick["timestamp"])
            })
        
        # Sort by unrealized P/L (best performers first)
        active.sort(key=lambda x: x.get("unrealized_pnl") or -999, reverse=True)
        return active
    
    def get_closed_picks_summary(self, days: int = 30) -> Dict:
        """Get summary of closed picks performance.

        Closed picks without a recorded P/L are counted but excluded from the
        win-rate / profit-factor maths, which would raise TypeError on a
        ``None`` comparison otherwise.
        """
        recent_closed = self.get_recent_history(days)
        scored = []
        for pick in recent_closed:
            pnl = get_pnl_percent(pick)
            if pnl is not None:
                scored.append((pick, pnl))

        unscored_closed = len(recent_closed) - len(scored)

        if not scored:
            return {
                "total_closed": len(recent_closed),
                "scored_closed": 0,
                "unscored_closed": unscored_closed,
                "winners": 0,
                "losers": 0,
                "win_rate": None,
                "avg_realized_pnl": None,
                "total_realized_pnl": 0,
                "profit_factor": None,
                "gross_profit": 0,
                "gross_loss": 0,
                "best_trade": None,
                "worst_trade": None
            }

        winners = [pnl for _, pnl in scored if pnl > 0]
        losers = [pnl for _, pnl in scored if pnl <= 0]

        total_pnl = sum(pnl for _, pnl in scored)
        gross_profit = sum(winners)
        gross_loss = abs(sum(losers))

        best_pick, best_pnl = max(scored, key=lambda item: item[1])
        worst_pick, worst_pnl = min(scored, key=lambda item: item[1])

        return {
            "total_closed": len(recent_closed),
            "scored_closed": len(scored),
            "unscored_closed": unscored_closed,
            "winners": len(winners),
            "losers": len(losers),
            "win_rate": round(len(winners) / len(scored) * 100, 1),
            "avg_realized_pnl": round(total_pnl / len(scored), 2),
            "total_realized_pnl": round(total_pnl, 2),
            "profit_factor": round(gross_profit / gross_loss, 2) if gross_loss > 0 else float('inf'),
            "gross_profit": round(gross_profit, 2),
            "gross_loss": round(gross_loss, 2),
            "best_trade": {
                "symbol": best_pick["symbol"],
                "pnl": round(best_pnl, 2)
            },
            "worst_trade": {
                "symbol": worst_pick["symbol"],
                "pnl": round(worst_pnl, 2)
            }
        }

    def format_health_embed(self) -> Dict:
        """Format health score as Discord embed with active picks.

        Degrades honestly when there is nothing to score: a tracker holding
        only unclosed picks (every one carries ``pnl_percent=None``) renders as
        "n/a" with a grey embed instead of raising TypeError or inventing a
        neutral 50/100 score.
        """
        health = self.calculate_health_score(days=7)
        score = health["overall_score"]
        tracked_picks = health.get("tracked_picks", 0)
        unscored_picks = health.get("unscored_picks", 0)

        if score is None:
            color = 0x95a5a6  # Grey: nothing scored yet
            emoji = "[NO DATA]"
            if tracked_picks:
                score_line = (
                    f"**n/a — {tracked_picks} tracked pick(s), none with a "
                    f"realized P/L yet**"
                )
            else:
                score_line = "**n/a — no tracked picks yet**"
        else:
            # Color based on score
            if score >= 70:
                color = 0x00ff00  # Green
                emoji = "[HEALTHY]"
            elif score >= 50:
                color = 0xffaa00  # Orange
                emoji = "[CAUTION]"
            else:
                color = 0xff0000  # Red
                emoji = "[WARNING]"

            # Progress bar (clamped so an out-of-range score can't break it)
            filled = max(0, min(10, int(score / 10)))
            empty = 10 - filled
            progress_bar = "█" * filled + "░" * empty
            score_line = f"**{progress_bar} {score}/100**"

        description = f"{score_line}\nGrade: **{health['grade']}**"
        if score is not None and unscored_picks:
            description += (
                f"\n*{unscored_picks} of {tracked_picks} tracked pick(s) have "
                f"no realized P/L yet*"
            )

        embed = {
            "title": f"{emoji} Master-Picks Health Score",
            "description": description,
            "color": color,
            "fields": [],
            "footer": {
                "text": f"Updated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')} | Use !closed command to see closed picks"
            },
            "timestamp": datetime.utcnow().isoformat()
        }
        
        # Add Active Picks section first (most important)
        active_picks = self.get_active_picks_with_pnl()
        if active_picks:
            active_lines = []
            total_unrealized = 0
            for pick in active_picks[:10]:  # Show top 10
                symbol = pick["symbol"]
                direction = pick["direction"]
                entry = pick["entry_price"]
                pnl = pick.get("unrealized_pnl")
                entry_time = pick.get("entry_time_est", "N/A")
                
                if pnl is not None:
                    pnl_str = format_pnl(pnl)
                    total_unrealized += pnl
                else:
                    pnl_str = "N/A"
                
                active_lines.append(
                    f"{symbol} {direction} | Entry: ${entry:,.2f} | P/L: {pnl_str} | {entry_time}"
                )
            
            active_value = "```\n" + "\n".join(active_lines) + "\n```"
            if len(active_picks) > 10:
                active_value += f"\n*...and {len(active_picks) - 10} more*"
            
            total_str = format_pnl(total_unrealized)
            embed["fields"].append({
                "name": f"Active Picks ({len(active_picks)}) - Unrealized P/L: {total_str}",
                "value": active_value,
                "inline": False
            })
        else:
            embed["fields"].append({
                "name": "Active Picks",
                "value": "No active master-picks at this time",
                "inline": False
            })
        
        # Add Closed Picks Rollup Summary
        closed_summary = self.get_closed_picks_summary(days=7)
        if closed_summary["total_closed"] > 0:
            win_rate = closed_summary["win_rate"]
            avg_realized = closed_summary["avg_realized_pnl"]
            profit_factor = closed_summary["profit_factor"]
            closed_value = (
                f"```\n"
                f"Closed Trades:   {closed_summary['total_closed']}\n"
                f"Win Rate:        {win_rate if win_rate is not None else 'n/a'}% ({closed_summary['winners']}W/{closed_summary['losers']}L)\n"
                f"Profit Factor:   {profit_factor if profit_factor is not None else 'n/a'}\n"
                f"Avg Realized:    {avg_realized if avg_realized is not None else 'n/a'}%\n"
                f"Total Realized:  {format_pnl(closed_summary['total_realized_pnl'])}\n"
                f"```"
            )
            if closed_summary.get("unscored_closed"):
                closed_value += (
                    f"\n*{closed_summary['unscored_closed']} closed pick(s) have no recorded P/L*"
                )
            if closed_summary.get("best_trade"):
                closed_value += (
                    f"```diff\n"
                    f"+ Best:  {closed_summary['best_trade']['symbol']} {format_pnl(closed_summary['best_trade']['pnl'])}\n"
                    f"- Worst: {closed_summary['worst_trade']['symbol']} {format_pnl(closed_summary['worst_trade']['pnl'])}\n"
                    f"```"
                )
            
            embed["fields"].append({
                "name": f"Closed Picks Summary (7d)",
                "value": closed_value,
                "inline": False
            })
        
        # Add Component Scores (collapsed)
        def _score_str(value: Optional[float]) -> str:
            """Render a component score, or 'n/a' when it is unscored."""
            return "n/a" if value is None else f"{value:.0f}/100"

        embed["fields"].append({
            "name": "Component Scores",
            "value": (
                f"```\n"
                f"Win Rate:     {_score_str(health['components']['win_rate_score'])}\n"
                f"Profit Factor: {_score_str(health['components']['profit_factor_score'])}\n"
                f"Consistency:  {_score_str(health['components']['consistency_score'])}\n"
                f"Sample Size:  {_score_str(health['components']['recency_score'])}\n"
                f"```"
            ),
            "inline": True
        })
        
        return embed
    
    def format_closed_picks_embed(self, days: int = 30) -> Optional[Dict]:
        """Format closed picks as Discord embed for command response"""
        recent_closed = self.get_recent_history(days)
        
        if not recent_closed:
            return {
                "title": "Closed Master-Picks",
                "description": "No closed picks found in the last 30 days",
                "color": 0x95a5a6,
                "timestamp": datetime.utcnow().isoformat()
            }
        
        # Sort by exit time (most recent first)
        recent_closed.sort(
            key=lambda x: x.get("exit_time", x["timestamp"]), 
            reverse=True
        )
        
        # Build closed picks list
        closed_lines = []
        for pick in recent_closed[:20]:  # Show last 20
            symbol = pick["symbol"]
            direction = pick["direction"]
            pnl = pick.get("pnl_percent", 0)
            status = pick.get("status", "closed")
            entry_time = to_est(pick["timestamp"])
            exit_time = to_est(pick.get("exit_time")) if pick.get("exit_time") else "N/A"
            
            pnl_str = format_pnl(pnl)
            status_indicator = "TP" if status == "hit_tp" else "SL" if status == "hit_sl" else status[:4]
            
            closed_lines.append(
                f"{symbol} {direction} | {pnl_str} ({status_indicator}) | {entry_time} -> {exit_time}"
            )
        
        # Get summary
        summary = self.get_closed_picks_summary(days)
        
        total_pnl_str = format_pnl(summary['total_realized_pnl'])
        
        embed = {
            "title": f"Closed Master-Picks (Last {days}d)",
            "description": (
                f"**Total Realized P/L: {total_pnl_str}** | "
                f"Win Rate: {summary['win_rate'] if summary['win_rate'] is not None else 'n/a'}%"
            ),
            "color": 0x3498db if summary['total_realized_pnl'] >= 0 else 0xe74c3c,
            "fields": [
                {
                    "name": f"Trade History ({summary['total_closed']} total)",
                    "value": "```\n" + "\n".join(closed_lines) + "\n```",
                    "inline": False
                },
                {
                    "name": "Statistics",
                    "value": (
                        f"```\n"
                        f"Win Rate:       {summary['win_rate'] if summary['win_rate'] is not None else 'n/a'}%\n"
                        f"Win/Loss:       {summary['winners']}/{summary['losers']}\n"
                        f"Profit Factor:  {summary['profit_factor']}\n"
                        f"Avg Trade:      {summary['avg_realized_pnl']}%\n"
                        f"Gross Profit:   +{summary['gross_profit']}%\n"
                        f"Gross Loss:     -{summary['gross_loss']}%\n"
                        f"```"
                    ),
                    "inline": False
                }
            ],
            "footer": {
                "text": f"Showing last {min(20, len(recent_closed))} of {len(recent_closed)} closed picks"
            },
            "timestamp": datetime.utcnow().isoformat()
        }
        
        return embed


# Singleton instance
_tracker_instance: Optional[MasterPicksTracker] = None


def get_tracker() -> MasterPicksTracker:
    """Get singleton tracker instance"""
    global _tracker_instance
    if _tracker_instance is None:
        _tracker_instance = MasterPicksTracker()
    return _tracker_instance


if __name__ == "__main__":
    # Test
    tracker = get_tracker()
    
    # Add test pick
    test_signal = {
        "symbol": "BTCUSDT",
        "direction": "LONG",
        "entry_price": 50000,
        "tp_price": 55000,
        "sl_price": 48000,
        "consensus_score": 85
    }
    
    pick_id = tracker.add_pick(test_signal, ["alpha_engine", "mercury2"])
    print(f"Added pick: {pick_id}")
    
    # Get health score
    health = tracker.calculate_health_score()
    print(f"\nHealth Score: {health['overall_score']}/100 ({health['grade']})")
    print(f"Win Rate: {health['win_rate']}%")
    print(f"Profit Factor: {health['profit_factor']}")
