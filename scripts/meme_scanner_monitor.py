#!/usr/bin/env python3
"""
Meme Coin Scanner Monitor
Tracks data freshness, alerts on issues, and provides health checks
"""

import os
import sys
import json
import time
import requests
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

# Configuration
# Override only for tests; production always uses the public endpoint.
SCANNER_API = os.getenv('MEME_SCANNER_API', "https://findtorontoevents.ca/findcryptopairs/api/meme_scanner.php")

# The scanner performs ONE scan per hour (meme-scanner-v2.yml cron '7 * * * *', observed runner
# queue delays of up to ~10 min) and this health check runs at :29, so healthy data is routinely
# 20-40 minutes old. The old 15-minute threshold therefore fired on virtually every hourly run.
# Measured 2026-12-10 in run 48673290885 (23:33:04Z, last_scan 23:17:49) the age was 15.25 min:
# the check printed "Data freshness issue: Unknown" and a CRITICAL alert while the workflow's own
# derivation in the same job reported "Data Freshness: FRESH". Thresholds below match that
# derivation (fresh <= 90 min, stale <= 180 min) so the two components cannot disagree.
FRESHNESS_FRESH_MINUTES = 90
FRESHNESS_STALE_MINUTES = 180
ALERT_WEBHOOK = os.getenv('DISCORD_WEBHOOK_URL', '')  # Optional Discord alerts

class MemeScannerMonitor:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'MemeScanner-Monitor/1.0'
        })
        self.alerts_sent = []
    
    @staticmethod
    def _parse_timestamp(value) -> Optional[datetime]:
        """Parse the API's 'YYYY-MM-DD HH:MM:SS' (no timezone) or an ISO-8601 variant.

        The live endpoint emits `last_scan: "2026-12-10 23:17:49"`; it emits no `data_freshness`
        and no `scanner_version` key at all (verified against the public API on 2026-12-10).
        Anything unparseable returns None rather than raising, so a format change is reported as
        an unreadable timestamp instead of silently becoming a crash.
        """
        if not value:
            return None
        text = str(value).strip()
        if text.endswith('Z'):
            text = text[:-1] + '+00:00'
        if 'T' not in text and ' ' in text:
            text = text.replace(' ', 'T', 1)
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            return None
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt

    def check_freshness(self) -> Dict:
        """Check if scanner data is fresh.

        Returns status in {fresh, stale, critical, no_data, error} and ALWAYS carries a
        human-readable `message`, so the caller never has to print the word "Unknown" for a case
        it fully understands.
        """
        try:
            resp = self.session.get(f"{SCANNER_API}?action=stats", timeout=30)
            data = resp.json()

            if not data.get('ok'):
                return {
                    'status': 'error',
                    'message': data.get('error', 'Unknown error'),
                    'fresh': False
                }

            stats = data.get('stats', {})
            last_scan = stats.get('last_scan')
            declared = str(stats.get('data_freshness') or '').strip().lower()

            last_scan_time = self._parse_timestamp(last_scan)
            if last_scan_time is None:
                return {
                    'status': 'no_data',
                    'last_scan': last_scan,
                    'declared_freshness': declared or None,
                    'message': ('no last_scan timestamp returned by the API' if not last_scan
                                else f'last_scan {last_scan!r} is not a parseable timestamp'),
                    'fresh': False
                }

            minutes_ago = (datetime.now(timezone.utc).replace(tzinfo=None)
                           - last_scan_time).total_seconds() / 60

            if minutes_ago <= FRESHNESS_FRESH_MINUTES:
                derived = 'fresh'
            elif minutes_ago <= FRESHNESS_STALE_MINUTES:
                derived = 'stale'
            else:
                derived = 'critical'

            # Trust the API's declaration only when it is not rosier than the measured age: a
            # declared 'fresh' next to a 400-minute-old last_scan is exactly the kind of stale
            # self-report this monitor exists to catch.
            severity = {'fresh': 0, 'stale': 1, 'critical': 2}
            if declared in severity and severity[declared] > severity[derived]:
                status, source = declared, 'api'
            else:
                status, source = derived, 'derived'

            age = f'{minutes_ago:.0f} min since last_scan'
            return {
                'status': status,
                'source': source,
                'last_scan': last_scan,
                'minutes_ago': round(minutes_ago, 1),
                'fresh': status == 'fresh',
                'message': (f'{age} (freshness {status}, {"declared by API" if source == "api" else "derived from last_scan"}; '
                            f'thresholds {FRESHNESS_FRESH_MINUTES}/{FRESHNESS_STALE_MINUTES} min)'),
                'win_rate': stats.get('overall_win_rate'),
                'total_signals': stats.get('total_signals'),
                'version': stats.get('scanner_version', 'unknown')
            }

        except Exception as e:
            return {
                'status': 'error',
                'message': str(e),
                'fresh': False
            }

    def check_performance(self) -> Dict:
        """Check recent performance metrics"""
        try:
            resp = self.session.get(
                f"{SCANNER_API}?action=stats",
                timeout=30
            )
            data = resp.json()
            
            if not data.get('ok'):
                return {'status': 'error', 'message': data.get('error')}
            
            stats = data.get('stats', {})
            win_rate = stats.get('overall_win_rate') or 0
            
            # Determine performance status
            if win_rate >= 40:
                perf_status = 'good'
            elif win_rate >= 20:
                perf_status = 'fair'
            elif win_rate >= 5:
                perf_status = 'poor'
            else:
                perf_status = 'critical'
            
            # signals_7d is NOT a key the live endpoint emits (its stats keys are total_signals,
            # total_wins, total_losses, pending, avg_pnl, best_trade, worst_trade, unique_pairs,
            # total_scans_signals, last_signal_at, total_scans, last_scan, scan_activity_source,
            # overall_win_rate, resolved, significance). Reading it as `or 0` turned "not reported"
            # into "0 signals in 7 days" - a false critical that contradicted total_signals=156 in
            # the same log line. Keep None so the caller can say "not reported".
            signals_7d = stats.get('signals_7d')
            signal_7d_raw = signals_7d
            signals_7d = int(signal_7d_raw) if str(signal_7d_raw).strip().isdigit() else None

            last_signal_at = stats.get('last_signal_at')
            last_signal_age_h = None
            _ls = self._parse_timestamp(last_signal_at)
            if _ls is not None:
                last_signal_age_h = round((datetime.now(timezone.utc).replace(tzinfo=None) - _ls).total_seconds() / 3600, 1)

            return {
                'status': perf_status,
                'win_rate': win_rate,
                'avg_pnl': stats.get('avg_pnl'),
                'total_signals': stats.get('total_signals'),
                'signals_7d': signals_7d,
                'last_signal_at': last_signal_at,
                'last_signal_age_h': last_signal_age_h,
                'significance': stats.get('significance') or {},
                'assessment': self._get_assessment(perf_status, win_rate)
            }
            
        except Exception as e:
            return {'status': 'error', 'message': str(e)}
    
    def _get_assessment(self, status: str, win_rate: float) -> str:
        """Get human-readable assessment"""
        assessments = {
            'good': f"Win rate {win_rate}% meets 40%+ target",
            'fair': f"Win rate {win_rate}% below target but functional",
            'poor': f"Win rate {win_rate}% critically low - immediate attention needed",
            'critical': f"Win rate {win_rate}% - scanner fundamentally broken"
        }
        return assessments.get(status, 'Unknown status')
    
    def send_alert(self, message: str, severity: str = 'warning'):
        """Send alert via Discord webhook or console"""
        timestamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
        full_message = f"[{timestamp}] [{severity.upper()}] {message}"
        
        print(full_message)
        self.alerts_sent.append({'time': timestamp, 'message': message, 'severity': severity})
        
        # Send to Discord if configured
        if ALERT_WEBHOOK and severity in ['error', 'critical']:
            try:
                color = {'warning': 0xffa500, 'error': 0xff0000, 'critical': 0x8b0000}
                payload = {
                    'embeds': [{
                        'title': f'Meme Scanner Alert - {severity.upper()}',
                        'description': message,
                        'color': color.get(severity, 0xffa500),
                        'timestamp': datetime.now(timezone.utc).isoformat()
                    }]
                }
                import time as _time
                for _attempt in range(3):
                    try:
                        _r = requests.post(ALERT_WEBHOOK, json=payload, timeout=10)
                        if _r.status_code in (200, 204):
                            break
                        if _r.status_code == 429:
                            _time.sleep(_r.json().get("retry_after", 3))
                            continue
                        if _attempt < 2:
                            _time.sleep(2 * (_attempt + 1))
                        break
                    except Exception as _e:
                        if _attempt == 2:
                            print(f"Failed to send Discord alert after 3 attempts: {_e}")
                        else:
                            _time.sleep(2 * (_attempt + 1))
            except Exception as e:
                print(f"Failed to send Discord alert: {e}")
    
    def run_health_check(self) -> Dict:
        """Run complete health check"""
        print("="*60)
        print("MEME COIN SCANNER HEALTH CHECK")
        print("="*60)
        print(f"Time: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
        print()
        
        results = {
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'checks': {},
            'overall_status': 'unknown'
        }
        
        # Check 1: Data Freshness
        print("[1/3] Checking data freshness...")
        freshness = self.check_freshness()
        results['checks']['freshness'] = freshness
        
        _fstatus = freshness.get('status')
        if _fstatus == 'fresh':
            print(f"   ✅ Data is fresh ({freshness['minutes_ago']} min ago)")
        elif _fstatus == 'stale':
            print(f"   ⚠️  Data is stale: {freshness.get('message')}")
            self.send_alert(f"Scanner data is stale: {freshness.get('message')}", 'warning')
        elif _fstatus == 'critical':
            print(f"   ❌ Data is stale beyond {FRESHNESS_STALE_MINUTES} min: {freshness.get('message')}")
            self.send_alert(f"Scanner data freshness critical: {freshness.get('message')}", 'critical')
        elif _fstatus == 'error':
            print(f"   💥 Freshness check failed: {freshness.get('message')}")
            self.send_alert(f"Scanner data freshness check failed: {freshness.get('message')}", 'critical')
        else:
            print(f"   ❌ Data freshness issue: {freshness.get('message')}")
            self.send_alert(f"Scanner data freshness issue: {freshness.get('message')}", 'critical')

        print(f"   Version: {freshness.get('version', 'unknown')}")
        print()
        
        # Check 2: Performance
        print("[2/3] Checking performance metrics...")
        performance = self.check_performance()
        results['checks']['performance'] = performance
        
        status_icons = {'good': '✅', 'fair': '⚠️', 'poor': '❌', 'critical': '🔴', 'error': '💥'}
        icon = status_icons.get(performance.get('status'), '❓')
        
        print(f"   {icon} Win Rate: {performance.get('win_rate')}%")
        print(f"   📊 Avg P&L: {performance.get('avg_pnl')}%")
        print(f"   📈 Total Signals: {performance.get('total_signals')}")
        print(f"   📝 Assessment: {performance.get('assessment')}")
        
        if performance.get('status') == 'critical':
            self.send_alert(f"Scanner performance critical: {performance.get('win_rate')}% WR", 'critical')
        elif performance.get('status') == 'poor':
            self.send_alert(f"Scanner performance poor: {performance.get('win_rate')}% WR", 'error')
        
        print()
        
        # Check 3: Signal Count
        print("[3/3] Checking signal volume...")
        signals_7d = performance.get('signals_7d')
        _age = performance.get('last_signal_age_h')
        _age_txt = (f"last signal {_age} h ago" if _age is not None else "last signal time unknown")

        if signals_7d is None:
            # Not a verdict: the endpoint does not expose a 7-day count. Report the total plus the
            # age of the newest signal, which is what "is this scanner producing anything?" means.
            print(f"   ❓ Signal volume not reported by the API (total_signals={performance.get('total_signals')}, {_age_txt})")
            results['checks']['volume'] = {'status': 'unknown', 'count': None,
                                           'total_signals': performance.get('total_signals'),
                                           'last_signal_age_h': _age}
        elif signals_7d >= 50:
            print(f"   ✅ Good signal volume: {signals_7d} signals (7d)")
            results['checks']['volume'] = {'status': 'good', 'count': signals_7d}
        elif signals_7d >= 20:
            print(f"   ⚠️  Low signal volume: {signals_7d} signals (7d)")
            results['checks']['volume'] = {'status': 'fair', 'count': signals_7d}
        else:
            # 0 is a real reading here only because the key existed and parsed as a digit.
            print(f"   ❌ Very low signal volume: {signals_7d} signals (7d)")
            results['checks']['volume'] = {'status': 'poor', 'count': signals_7d}
            self.send_alert(f"Low signal volume: only {signals_7d} signals in 7 days", 'warning')
        
        print()
        
        # Overall status
        # 'unknown' means the check had no data to judge - it must not turn the verdict unhealthy
        # (that was the second half of the hourly false alarm: volume read 0 because a key was absent).
        if all(c.get('fresh') or c.get('status') in ['good', 'fair', 'unknown'] for c in results['checks'].values()):
            results['overall_status'] = 'healthy'
            print("="*60)
            print("✅ OVERALL STATUS: HEALTHY")
        else:
            results['overall_status'] = 'issues_detected'
            print("="*60)
            print("❌ OVERALL STATUS: ISSUES DETECTED")
        
        print("="*60)
        
        return results
    
    def save_report(self, results: Dict, filename: str = 'meme_scanner_health.json'):
        """Save health check results"""
        with open(filename, 'w') as f:
            json.dump(results, f, indent=2)
        print(f"\nReport saved to: {filename}")

def main():
    monitor = MemeScannerMonitor()
    results = monitor.run_health_check()
    monitor.save_report(results)
    
    # Exit with error code if critical issues
    if results['overall_status'] == 'issues_detected':
        sys.exit(1)
    
    sys.exit(0)

if __name__ == '__main__':
    main()
