#!/usr/bin/env python3
"""
Forward Trade Executor v2 - Fixed Resolution Tracking
Addresses: 94% signal expiration issue from audit findings

Key Fixes:
- Hourly resolution checking (was: only during CI runs)
- Proper TP/SL calculation using 3x ATR
- Real-time Discord alerts
- Signal state persistence
"""

import json
import pandas as pd
import numpy as np
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple
import requests
import sqlite3
from dataclasses import dataclass, asdict
from enum import Enum
import logging
import time
import sys
import os

# Add project root to path for multi_source_fetcher import
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'KIMI_RISEOFTHECLAW'))

# Symbol hygiene: the single source of truth for "what Yahoo ticker is this".
try:
    from shared.symbol_hygiene import asset_class as _asset_class
    from shared.symbol_hygiene import normalize_symbol as _normalize_symbol
except ImportError:  # pragma: no cover - repo root is the script dir in GHA
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from shared.symbol_hygiene import asset_class as _asset_class
    from shared.symbol_hygiene import normalize_symbol as _normalize_symbol

from multi_source_fetcher import (
    fetch_latest_price_multi,
    fetch_symbol_data_multi,
    fetch_binance_price,
    fetch_bybit_price,
    fetch_kucoin_klines,
    fetch_kraken_ohlc,
    fetch_coincap_history,
    _yf_to_binance,
    _yf_to_bybit,
    _yf_to_kucoin,
    _yf_to_okx,
    _YF_TO_KRAKEN,
    _http_json,
    print_fetch_summary,
)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('forward_tracking.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class SignalStatus(Enum):
    OPEN = "open"
    TP_HIT = "tp_hit"
    SL_HIT = "sl_hit"
    EXPIRED = "expired"
    MANUAL_CLOSE = "manual_close"


@dataclass
class ActiveSignal:
    id: str
    symbol: str
    direction: str  # 'LONG' or 'SHORT'
    entry_price: float
    tp_price: float
    sl_price: float
    risk_reward: float
    created_at: datetime
    system: str
    quality_score: float
    status: SignalStatus = SignalStatus.OPEN
    resolved_at: Optional[datetime] = None
    exit_price: Optional[float] = None
    pnl_pct: Optional[float] = None
    max_profit_pct: Optional[float] = None
    max_loss_pct: Optional[float] = None
    signal_ts: Optional[datetime] = None
    
    def to_dict(self):
        data = asdict(self)
        data['status'] = self.status.value
        data['created_at'] = self.created_at.isoformat() if self.created_at else None
        data['resolved_at'] = self.resolved_at.isoformat() if self.resolved_at else None
        data['signal_ts'] = self.signal_ts.isoformat() if self.signal_ts else None
        return data


class ForwardTradeExecutor:
    """
    Fixed forward trade executor with proper resolution tracking.
    """
    
    def __init__(self, 
                 discord_webhook: Optional[str] = None,
                 db_path: str = "forward_tracking.db",
                 check_interval_minutes: int = 60,
                 signal_expiry_hours: int = 72):
        
        self.discord_webhook = discord_webhook
        self.db_path = db_path
        self.check_interval = check_interval_minutes
        # The expiry window, shared by the 72h expiry check and the stale-source
        # rejection at import. One number, so the two can never disagree.
        self.signal_expiry_hours = signal_expiry_hours
        
        self._init_database()
        
    def _init_database(self):
        """Initialize SQLite database for signal tracking."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS signals (
                id TEXT PRIMARY KEY,
                symbol TEXT NOT NULL,
                direction TEXT NOT NULL,
                entry_price REAL NOT NULL,
                tp_price REAL NOT NULL,
                sl_price REAL NOT NULL,
                risk_reward REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                system TEXT,
                quality_score REAL,
                status TEXT DEFAULT 'open',
                resolved_at TIMESTAMP,
                exit_price REAL,
                pnl_pct REAL,
                max_profit_pct REAL,
                max_loss_pct REAL,
                resolution_notes TEXT,
                signal_ts TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_status ON signals(status)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_symbol ON signals(symbol)
        ''')
        
        # Ensure signal_ts column exists (for migrations)
        try:
            cursor.execute("ALTER TABLE signals ADD COLUMN signal_ts TIMESTAMP")
        except sqlite3.OperationalError:
            # column likely already exists
            pass
        
        conn.commit()
        conn.close()
        logger.info("Database initialized")
        
    @staticmethod
    def _symbol_to_yf(symbol: str) -> str:
        """Convert an internal symbol to the Yahoo ticker that actually carries it.

        Delegates to shared.symbol_hygiene so every price path agrees:
          * complete tickers (`ZW=F`, `EURUSD=X`, `^GDAXI`) are returned as-is —
            the old code appended `-USD` to them, which is what produced
            `Quote not found for symbol: ZW=F-USD`;
          * equity tickers quoted as pairs (`SNDL-USD`) route back to the equity
            (`SNDL`) instead of being priced as a crypto pair;
          * returns "" for a delisted/unsupported symbol so callers skip the
            fetch entirely.
        """
        ticker = _normalize_symbol(symbol)
        if ticker is None:
            logger.warning(
                f"[symbol-hygiene] {symbol} is delisted/unsupported — no price source exists"
            )
            return ""
        if _asset_class(symbol) != "crypto":
            logger.info(
                f"[symbol-hygiene] {symbol} is {_asset_class(symbol)}, not crypto — "
                f"quoting {ticker} instead of a pair"
            )
        return ticker

    def fetch_current_price(self, symbol: str) -> Optional[float]:
        """Fetch current price using 7-exchange failover (no ccxt, no geo-block)."""
        yf_sym = self._symbol_to_yf(symbol)
        if not yf_sym:
            return None
        price = fetch_latest_price_multi(yf_sym)
        if price and price > 0:
            logger.info(f"Price for {symbol}: {price:.2f}")
            return price
        logger.error(f"All sources failed for {symbol} (yf: {yf_sym})")
        return None

    def calculate_atr(self, symbol: str, timeframe: str = '1h', periods: int = 14) -> Optional[float]:
        """Calculate ATR using 7-exchange failover OHLCV data."""
        yf_sym = self._symbol_to_yf(symbol)
        if not yf_sym:
            return None
        try:
            df = fetch_symbol_data_multi(yf_sym, period="1mo")
            if df is None or len(df) < periods:
                logger.warning(f"Insufficient OHLCV data for {symbol} ATR")
                return None

            # Calculate True Range
            df['tr1'] = df['High'] - df['Low']
            df['tr2'] = abs(df['High'] - df['Close'].shift())
            df['tr3'] = abs(df['Low'] - df['Close'].shift())
            df['tr'] = df[['tr1', 'tr2', 'tr3']].max(axis=1)

            atr = df['tr'].rolling(window=periods).mean().iloc[-1]
            if pd.isna(atr):
                return None
            logger.info(f"ATR for {symbol}: {atr:.4f}")
            return float(atr)
        except Exception as e:
            logger.warning(f"ATR calculation failed for {symbol}: {e}")
            return None
    
    def recalculate_tp_sl(self, 
                         entry_price: float, 
                         direction: str, 
                         symbol: str,
                         rr_target: float = 2.5) -> Tuple[float, float]:
        """
        Recalculate TP/SL using 3x ATR (FIXED from 2x).
        
        Args:
            entry_price: Entry price
            direction: 'LONG' or 'SHORT'
            symbol: Trading pair
            rr_target: Risk/Reward ratio target (default 2.5:1)
            
        Returns:
            (tp_price, sl_price)
        """
        atr = self.calculate_atr(symbol)
        
        if atr is None:
            logger.warning(f"Could not calculate ATR for {symbol}, using percentage fallback")
            # Fallback: 3% for SL, 7.5% for TP (2.5 RR)
            if direction == 'LONG':
                sl_price = entry_price * 0.97
                tp_price = entry_price * 1.075
            else:
                sl_price = entry_price * 1.03
                tp_price = entry_price * 0.925
            return tp_price, sl_price
        
        # Use 3x ATR for SL (FIXED: was 2x)
        atr_multiplier_sl = 3.0
        # Use 7.5x ATR for TP to achieve 2.5:1 RR
        atr_multiplier_tp = atr_multiplier_sl * rr_target
        
        if direction == 'LONG':
            sl_price = entry_price - (atr * atr_multiplier_sl)
            tp_price = entry_price + (atr * atr_multiplier_tp)
        else:  # SHORT
            sl_price = entry_price + (atr * atr_multiplier_sl)
            tp_price = entry_price - (atr * atr_multiplier_tp)
        
        logger.info(f"{symbol} {direction}: Entry={entry_price:.2f}, "
                   f"SL={sl_price:.2f} (3xATR), TP={tp_price:.2f} (7.5xATR)")
        
        return tp_price, sl_price
    
    def add_signal(self, signal: ActiveSignal) -> bool:
        """Add a new signal to tracking."""
        try:
            # Recalculate TP/SL with fixed ATR multiplier
            tp_price, sl_price = self.recalculate_tp_sl(
                signal.entry_price,
                signal.direction,
                signal.symbol
            )
            
            signal.tp_price = tp_price
            signal.sl_price = sl_price
            
            # Save to database
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT OR REPLACE INTO signals 
                (id, symbol, direction, entry_price, tp_price, sl_price, 
                 risk_reward, created_at, system, quality_score, status, signal_ts)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                signal.id, signal.symbol, signal.direction, signal.entry_price,
                signal.tp_price, signal.sl_price, signal.risk_reward,
                signal.created_at, signal.system, signal.quality_score,
                signal.status.value,
                signal.signal_ts.isoformat() if signal.signal_ts else None
            ))
            
            conn.commit()
            conn.close()
            
            logger.info(f"Added signal {signal.id} for {signal.symbol}")
            
            # Send Discord notification
            self._notify_discord(
                f"🆕 New Signal: {signal.symbol} {signal.direction}\n"
                f"Entry: {signal.entry_price:.2f}\n"
                f"TP: {signal.tp_price:.2f} | SL: {signal.sl_price:.2f}\n"
                f"R:R = {abs(signal.tp_price - signal.entry_price) / abs(signal.entry_price - signal.sl_price):.2f}:1\n"
                f"Quality Score: {signal.quality_score:.1f}",
                color=0x00ff00 if signal.direction == 'LONG' else 0xff0000
            )
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to add signal: {e}")
            return False
    
    @staticmethod
    def _utcnow() -> datetime:
        """Naive UTC now, the same clock `signal_ts` is stored on.

        `created_at` stays on the local clock (it is the import clock and the
        expiry key, unchanged). `signal_ts` is UTC because it is read from the
        producers' ISO timestamps, so the observation it is compared against has
        to be on the same clock.
        """
        return datetime.now(timezone.utc).replace(tzinfo=None)
    
    @staticmethod
    def _observation_minute(dt: datetime) -> datetime:
        """The minute bucket a moment belongs to.

        A quote taken in the same minute as the signal may still be a price from
        before the signal existed (last close, stale cache), so a breach counts
        only when the observation lands in a LATER minute than the signal.
        """
        return dt.replace(second=0, microsecond=0)
    
    def check_signal_resolution(self, signal: ActiveSignal,
                               observed_at: Optional[datetime] = None) -> SignalStatus:
        """
        Check if a signal has hit TP or SL.
        
        A breach only counts when the observation is STRICTLY AFTER the signal's
        own generation time (`signal_ts`). Without that floor a signal can be
        resolved by a quote that predates it - which is exactly how a signal
        "hits" its own take-profit within seconds of being imported.
        
        Returns:
            Updated SignalStatus
        """
        if observed_at is None:
            # The observation is stamped before the quote is fetched, so the floor
            # below is conservative: a quote fetched later in the same minute as
            # the signal still does not resolve it. UTC, because `signal_ts` is
            # read from the producers' ISO timestamps and is UTC.
            observed_at = ForwardTradeExecutor._utcnow()
        
        # Resolve floor: no known generation time, or an observation that is not
        # strictly after it, cannot resolve the signal.
        if signal.signal_ts is None:
            logger.warning(
                f"Signal {signal.id} has no known signal timestamp - not resolvable, "
                f"leaving it open"
            )
            return signal.status
        
        signal_minute = self._observation_minute(signal.signal_ts)
        observation_minute = self._observation_minute(observed_at)
        
        if observation_minute <= signal_minute:
            logger.info(
                f"Signal {signal.id} observation {observed_at.isoformat()} is not strictly "
                f"after its signal timestamp {signal.signal_ts.isoformat()} - not resolvable"
            )
            return signal.status
        
        current_price = self.fetch_current_price(signal.symbol)
        
        if current_price is None:
            logger.error(f"Could not fetch price for {signal.symbol}")
            return signal.status
        
        # Track max profit/loss
        if signal.direction == 'LONG':
            pnl_pct = (current_price - signal.entry_price) / signal.entry_price * 100
        else:
            pnl_pct = (signal.entry_price - current_price) / signal.entry_price * 100
        
        if signal.max_profit_pct is None or pnl_pct > signal.max_profit_pct:
            signal.max_profit_pct = pnl_pct
        if signal.max_loss_pct is None or pnl_pct < signal.max_loss_pct:
            signal.max_loss_pct = pnl_pct
        
        # Check TP hit
        if signal.direction == 'LONG':
            if current_price >= signal.tp_price:
                return SignalStatus.TP_HIT
            elif current_price <= signal.sl_price:
                return SignalStatus.SL_HIT
        else:  # SHORT
            if current_price <= signal.tp_price:
                return SignalStatus.TP_HIT
            elif current_price >= signal.sl_price:
                return SignalStatus.SL_HIT
        
        return SignalStatus.OPEN
    
    def update_signal(self, signal: ActiveSignal):
        """Update signal in database with current status."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            UPDATE signals 
            SET status = ?, max_profit_pct = ?, max_loss_pct = ?
            WHERE id = ?
        ''', (signal.status.value, signal.max_profit_pct, signal.max_loss_pct, signal.id))
        
        conn.commit()
        conn.close()
    
    def resolve_signal(self, 
                      signal: ActiveSignal, 
                      status: SignalStatus,
                      exit_price: float):
        """Mark a signal as resolved."""
        signal.status = status
        signal.resolved_at = datetime.now()
        signal.exit_price = exit_price
        
        # Calculate P&L
        if signal.direction == 'LONG':
            signal.pnl_pct = (exit_price - signal.entry_price) / signal.entry_price * 100
        else:
            signal.pnl_pct = (signal.entry_price - exit_price) / signal.entry_price * 100
        
        # Update database
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            UPDATE signals 
            SET status = ?, resolved_at = ?, exit_price = ?, pnl_pct = ?,
                max_profit_pct = ?, max_loss_pct = ?
            WHERE id = ?
        ''', (
            status.value, signal.resolved_at, exit_price, signal.pnl_pct,
            signal.max_profit_pct, signal.max_loss_pct, signal.id
        ))
        
        conn.commit()
        conn.close()
        
        # Discord notification
        emoji = "✅" if status == SignalStatus.TP_HIT else "❌"
        color = 0x00ff00 if status == SignalStatus.TP_HIT else 0xff0000
        
        self._notify_discord(
            f"{emoji} Signal Resolved: {signal.symbol} {signal.direction}\n"
            f"Result: {status.value.upper()}\n"
            f"Entry: {signal.entry_price:.2f} → Exit: {exit_price:.2f}\n"
            f"P&L: {signal.pnl_pct:+.2f}%\n"
            f"Max Favorable: {signal.max_profit_pct:+.2f}%\n"
            f"Max Adverse: {signal.max_loss_pct:+.2f}%",
            color=color
        )
        
        logger.info(f"Resolved signal {signal.id}: {status.value} at {exit_price:.2f}")
    
    def check_expiration(self, signal: ActiveSignal, max_age_hours: int = 72) -> bool:
        """Check if signal should expire due to age."""
        age = datetime.now() - signal.created_at
        return age > timedelta(hours=max_age_hours)
    
    def scan_all_signals(self):
        """Main loop: Check all open signals for resolution."""
        logger.info("Starting signal resolution scan...")
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT id, symbol, direction, entry_price, tp_price, sl_price,
                   risk_reward, created_at, system, quality_score, status, signal_ts
            FROM signals WHERE status = 'open'
        ''')
        
        rows = cursor.fetchall()
        conn.close()
        
        logger.info(f"Found {len(rows)} open signals to check")
        
        resolved_count = 0
        expired_count = 0
        
        for row in rows:
            signal = ActiveSignal(
                id=row[0],
                symbol=row[1],
                direction=row[2],
                entry_price=row[3],
                tp_price=row[4],
                sl_price=row[5],
                risk_reward=row[6],
                created_at=datetime.fromisoformat(row[7]),
                system=row[8],
                quality_score=row[9],
                status=SignalStatus(row[10]),
                signal_ts=datetime.fromisoformat(row[11]) if row[11] else None
            )
            
            # Check for expiration first. Expiry stays keyed on `created_at`
            # (the import clock) so no signal changes its lifecycle this pass.
            if self.check_expiration(signal):
                current_price = self.fetch_current_price(signal.symbol)
                if current_price:
                    self.resolve_signal(
                        signal, 
                        SignalStatus.EXPIRED, 
                        current_price
                    )
                    expired_count += 1
                continue
            
            # Check for TP/SL hit. The resolve floor lives in
            # check_signal_resolution: a signal with no known generation time,
            # or an observation that is not strictly after it, stays open.
            new_status = self.check_signal_resolution(signal)
            
            if new_status != SignalStatus.OPEN:
                exit_price = signal.tp_price if new_status == SignalStatus.TP_HIT else signal.sl_price
                self.resolve_signal(signal, new_status, exit_price)
                resolved_count += 1
            else:
                # Update max profit/loss tracking
                self.update_signal(signal)
        
        logger.info(f"Scan complete: {resolved_count} resolved, {expired_count} expired")
        print_fetch_summary()

        # Generate summary stats
        self._generate_stats()
    
    def _generate_stats(self):
        """Generate and log performance statistics."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Overall stats
        cursor.execute('''
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN status = 'tp_hit' THEN 1 ELSE 0 END) as wins,
                SUM(CASE WHEN status = 'sl_hit' THEN 1 ELSE 0 END) as losses,
                SUM(CASE WHEN status = 'expired' THEN 1 ELSE 0 END) as expired,
                AVG(CASE WHEN status IN ('tp_hit', 'sl_hit') THEN pnl_pct END) as avg_pnl
            FROM signals
        ''')
        
        row = cursor.fetchone()
        total, wins, losses, expired, avg_pnl = row
        
        if total and wins is not None:
            resolved = wins + losses
            if resolved > 0:
                win_rate = wins / resolved * 100
                logger.info(f"=== FORWARD TESTING STATS ===")
                logger.info(f"Total Signals: {total}")
                logger.info(f"Resolved: {resolved} (W:{wins} L:{losses})")
                logger.info(f"Expired: {expired}")
                logger.info(f"Win Rate: {win_rate:.1f}%")
                logger.info(f"Avg P&L: {avg_pnl:.2f}%")
                logger.info(f"=============================")
                
                # Alert on low resolution rate
                if resolved / total < 0.1:
                    self._notify_discord(
                        f"⚠️ WARNING: Low resolution rate!\n"
                        f"Only {resolved}/{total} signals resolved ({resolved/total*100:.1f}%)\n"
                        f"Check TP/SL levels - may be too wide/tight",
                        color=0xffa500
                    )
        
        conn.close()
    
    def _notify_discord(self, message: str, color: int = 0x00ff00):
        """Send notification to Discord webhook."""
        if not self.discord_webhook:
            return
        
        try:
            payload = {
                "embeds": [{
                    "description": message,
                    "color": color,
                    "timestamp": datetime.utcnow().isoformat()
                }]
            }
            
            response = requests.post(
                self.discord_webhook,
                json=payload,
                timeout=10
            )
            
            if response.status_code != 204:
                logger.warning(f"Discord notification failed: {response.status_code}")
                
        except Exception as e:
            logger.error(f"Discord notification error: {e}")
    
    def run_continuous(self):
        """Run continuous monitoring loop."""
        logger.info(f"Starting continuous monitoring (interval: {self.check_interval} minutes)")
        
        while True:
            try:
                self.scan_all_signals()
            except Exception as e:
                logger.error(f"Error in scan loop: {e}")
            
            logger.info(f"Sleeping for {self.check_interval} minutes...")
            time.sleep(self.check_interval * 60)
    
    @staticmethod
    def _normalize_symbol(symbol: str) -> str:
        """Normalize symbol to BTCUSDT format for internal tracking."""
        s = symbol.upper().replace('/', '')
        if s.endswith('-USD'):
            return s.replace('-USD', '') + 'USDT'
        if not s.endswith('USDT') and not s.endswith('USD'):
            return s + 'USDT'
        return s

    @staticmethod
    def _coerce_timestamp(val) -> Optional[datetime]:
        """Parse an ISO 8601 timestamp to a naive UTC datetime, or None."""
        if not isinstance(val, str) or not val.strip():
            return None
        text = val.strip()
        try:
            # ISO 8601 with Zulu suffix is the shape the producers emit.
            if text.endswith('Z'):
                text = text[:-1] + '+00:00'
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
        return parsed

    @staticmethod
    def _parse_timestamp(pick: dict) -> Optional[datetime]:
        """Extract the signal's own generation time from a pick.

        The producers spell it four different ways and one of them (genome) carries
        a stale value, so the value is read but never trusted blindly - the importer
        rejects a source whose newest timestamp is older than the expiry window.

        Returns a naive UTC datetime, matching `created_at` (the import clock).
        Never falls back to the import time: a missing timestamp means the signal
        has no known generation time and must not be resolved on a later quote.
        """
        for key in ('timestamp', 'created_at', 'entry_time', 'entryDate'):
            parsed = ForwardTradeExecutor._coerce_timestamp(pick.get(key))
            if parsed is not None:
                return parsed
        return None

    @staticmethod
    def _parse_file_timestamp(data) -> Optional[datetime]:
        """The producer's own file-level generation time.

        Some producer files (genome/active_picks.json) carry no timestamp on the
        picks at all; their only clock is the file header. Used as the fallback
        for picks that have no pick-level timestamp, so those signals are still
        stamped with the producer's clock - never the import clock.

        Order: metadata.generated_at, top-level generated_at, top-level timestamp.
        Returns a naive UTC datetime, or None when none is present.
        """
        if not isinstance(data, dict):
            return None
        metadata = data.get('metadata')
        candidates = []
        if isinstance(metadata, dict):
            candidates.append(metadata.get('generated_at'))
        candidates.append(data.get('generated_at'))
        candidates.append(data.get('timestamp'))
        for val in candidates:
            parsed = ForwardTradeExecutor._coerce_timestamp(val)
            if parsed is not None:
                return parsed
        return None

    @staticmethod
    def _normalize_pick(pick: dict, system: str,
                         fallback_ts: Optional[datetime] = None) -> Optional[dict]:
        """Normalize a pick from any system format to a common structure.

        Supports:
          - Genome: {symbol, direction, entry_price, take_profit, stop_loss}
          - Alpha Engine: {symbol, direction, entry_price, take_profit, stop_loss}
          - KIMI: {symbol, signal, entryPrice, targetPrice, stopPrice}

        `fallback_ts` is the producer file's own generation time, used only when
        the pick carries none. It is never the import clock.
        """
        try:
            # Determine direction
            direction = (
                pick.get('direction')
                or ('LONG' if pick.get('signal', '').upper() in ('BUY', 'LONG') else
                    'SHORT' if pick.get('signal', '').upper() in ('SELL', 'SHORT') else None)
            )
            if not direction:
                return None

            # Entry price
            entry = float(
                pick.get('entry_price')
                or pick.get('entryPrice')
                or 0
            )
            if entry <= 0:
                return None

            # TP / SL
            tp = float(
                pick.get('take_profit')
                or pick.get('targetPrice')
                or pick.get('grossTargetPrice')
                or 0
            )
            sl = float(
                pick.get('stop_loss')
                or pick.get('stopPrice')
                or 0
            )

            signal_ts = ForwardTradeExecutor._parse_timestamp(pick)
            if signal_ts is None:
                signal_ts = fallback_ts

            return {
                'id': pick.get('id', f"{system}_{datetime.now().timestamp()}"),
                'symbol': pick.get('symbol', ''),
                'direction': direction.upper(),
                'entry_price': entry,
                'take_profit': tp,
                'stop_loss': sl,
                'risk_reward': float(pick.get('risk_reward') or pick.get('riskReward') or 2.0),
                'quality_score': float(
                    pick.get('quality_score')
                    or pick.get('confidence', 0.7) * 100
                ),
                'signal_ts': signal_ts,
            }
        except (ValueError, TypeError, KeyError):
            return None

    def import_from_json(self, json_path: str, system: str = "unknown"):
        """Import signals from JSON file.

        Handles multiple formats:
          - Genome:       {"picks": [...]}
          - Alpha Engine: [...] (bare list)
          - KIMI:         {"activePicks": [...]}
          - Battleground mutations: {"active_picks": [...]}
            (ml_battleground/battleground_mutations.py writes this key; without it
             genome/data/battleground_mutation_picks.json imported 0 picks and the
             log said "No picks found". Issue #2630.)
        """
        try:
            with open(json_path, 'r') as f:
                data = json.load(f)

            # Extract picks list from any format
            if isinstance(data, list):
                picks = data
            elif isinstance(data, dict):
                picks = (
                    data.get('picks')
                    or data.get('activePicks')
                    or data.get('signals')
                    # 2026-12-24 (#2630): snake_case variant. Producer is
                    # ml_battleground/battleground_mutations.py L967.
                    or data.get('active_picks')
                    or []
                )
            else:
                picks = []

            if not picks:
                logger.warning(f"No picks found in {json_path}")
                return

            # File-level generation time, used for picks that carry no timestamp of
            # their own (genome/active_picks.json has only metadata.generated_at).
            file_ts = self._parse_file_timestamp(data)

            # A source whose newest signal timestamp is older than the expiry window
            # is a stale producer, not a set of live signals. Importing it would either
            # resolve those signals against quotes that predate them or expire them on
            # arrival, so the whole source is rejected loudly and nothing is inserted.
            # A pick with no timestamp of its own is judged on the file-level value,
            # the same value it will be stamped with.
            expiry_cutoff = self._utcnow() - timedelta(hours=self.signal_expiry_hours)
            newest_ts = None
            for pick in picks:
                ts = self._parse_timestamp(pick)
                if ts is None:
                    ts = file_ts
                if ts is not None and (newest_ts is None or ts > newest_ts):
                    newest_ts = ts
            if newest_ts is not None and newest_ts < expiry_cutoff:
                logger.warning(
                    f"STALE SOURCE: {json_path} newest signal timestamp {newest_ts.isoformat()} "
                    f"is older than the {self.signal_expiry_hours}h expiry window "
                    f"(cutoff {expiry_cutoff.isoformat()}) - rejecting the whole source, "
                    f"no signals imported"
                )
                return

            imported = 0
            for pick in picks:
                norm = self._normalize_pick(pick, system, fallback_ts=file_ts)
                if norm is None:
                    continue

                # Same rule per pick: a signal generated before the expiry window is
                # not a live signal. Never import it as resolvable.
                if norm['signal_ts'] is not None and norm['signal_ts'] < expiry_cutoff:
                    logger.warning(
                        f"STALE SIGNAL: {json_path} pick {norm['id']} generated at "
                        f"{norm['signal_ts'].isoformat()} is older than the "
                        f"{self.signal_expiry_hours}h expiry window - not imported"
                    )
                    continue

                symbol = self._normalize_symbol(norm['symbol'])
                signal = ActiveSignal(
                    id=norm['id'],
                    symbol=symbol,
                    direction=norm['direction'],
                    entry_price=norm['entry_price'],
                    tp_price=norm['take_profit'],
                    sl_price=norm['stop_loss'],
                    risk_reward=norm['risk_reward'],
                    created_at=datetime.now(),
                    system=system,
                    quality_score=norm['quality_score'],
                    signal_ts=norm['signal_ts'],
                )

                if self.add_signal(signal):
                    imported += 1

            logger.info(f"Imported {imported} signals from {json_path}")

        except Exception as e:
            logger.error(f"Failed to import from {json_path}: {e}")


def main():
    """CLI entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Forward Trade Executor v2')
    parser.add_argument('--discord-webhook', help='Discord webhook URL for alerts')
    parser.add_argument('--db-path', default='forward_tracking.db', help='Database path')
    parser.add_argument('--interval', type=int, default=60, help='Check interval in minutes')
    parser.add_argument('--import-json', help='Import signals from JSON file')
    parser.add_argument('--system', default='genome', help='System name for imports')
    parser.add_argument('--run-once', action='store_true', help='Run once and exit')
    
    args = parser.parse_args()
    
    executor = ForwardTradeExecutor(
        discord_webhook=args.discord_webhook,
        db_path=args.db_path,
        check_interval_minutes=args.interval
    )
    
    if args.import_json:
        executor.import_from_json(args.import_json, args.system)
        # If only importing, exit (don't fall into continuous loop)
        if not args.run_once:
            return

    if args.run_once:
        executor.scan_all_signals()
    else:
        executor.run_continuous()


if __name__ == "__main__":
    main()
