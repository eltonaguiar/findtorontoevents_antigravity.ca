#!/usr/bin/env python3
"""
SOCIAL MEDIA ALGO TRADER DATABASE
Collects and verifies algo traders from Reddit, Discord, Twitter
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict

# Legacy hardcoded "example" traders that main() used to insert on every run.
# They were never collected from any platform and must not be re-created.
SEED_TRADER_KEYS = frozenset({
    ("u/AlgoTrader_Pro", "Reddit"),
    ("@CryptoScalperXYZ", "Twitter"),
})

@dataclass
class TraderProfile:
    """Profile of a social media algo trader"""
    username: str
    platform: str  # Reddit, Discord, Twitter, YouTube
    strategy_type: str
    assets_traded: List[str]
    posting_frequency: str  # Daily, Weekly, Monthly
    evidence_quality: int  # 0-100
    verification_status: str  # Verified, Suspicious, Fake
    claimed_returns: Optional[float] = None
    claimed_win_rate: Optional[float] = None
    broker_screenshots: bool = False
    video_proof: bool = False
    third_party_verified: bool = False
    red_flags: List[str] = None
    community_reputation: str = ""  # Positive, Mixed, Negative
    notes: str = ""
    
    def to_dict(self) -> Dict:
        return asdict(self)

class SocialMediaTraderDatabase:
    """Database of verified social media traders"""
    
    def __init__(self, db_file: str = "social_traders.json"):
        self.db_file = db_file
        self.traders: List[TraderProfile] = []
        self.load_database()
    
    def load_database(self):
        """Load existing database"""
        try:
            with open(self.db_file, 'r') as f:
                data = json.load(f)
                self.traders = [TraderProfile(**t) for t in data.get('traders', [])]
        except FileNotFoundError:
            self.traders = []
    
    def save_database(self):
        """Save database to file"""
        data = {
            'last_updated': datetime.now(timezone.utc).isoformat(),
            'total_traders': len(self.traders),
            'verified_count': len([t for t in self.traders if t.verification_status == 'Verified']),
            'suspicious_count': len([t for t in self.traders if t.verification_status == 'Suspicious']),
            'fake_count': len([t for t in self.traders if t.verification_status == 'Fake']),
            # No live scraper/collector exists; entries are added manually only.
            'collection_status': 'manual_only_no_live_collector',
            'traders': [t.to_dict() for t in self.traders]
        }
        
        with open(self.db_file, 'w') as f:
            json.dump(data, f, indent=2)
    
    def add_trader(self, trader: TraderProfile):
        """Add a trader to the database"""
        # Check if already exists
        existing = [t for t in self.traders if t.username == trader.username and t.platform == trader.platform]
        
        if existing:
            # Update existing
            idx = self.traders.index(existing[0])
            self.traders[idx] = trader
        else:
            # Add new
            self.traders.append(trader)
        
        self.save_database()
    
    def remove_seed_examples(self) -> int:
        """Drop the legacy hardcoded example traders from the loaded database.

        Returns the number of entries removed. Saves the database when
        anything changed so the committed JSON no longer presents fake
        examples as collected research.
        """
        before = len(self.traders)
        self.traders = [
            t for t in self.traders
            if (t.username, t.platform) not in SEED_TRADER_KEYS
        ]
        removed = before - len(self.traders)
        if removed:
            self.save_database()
        return removed

    def get_verified_traders(self) -> List[TraderProfile]:
        """Get all verified traders"""
        return [t for t in self.traders if t.verification_status == 'Verified']
    
    def get_by_platform(self, platform: str) -> List[TraderProfile]:
        """Get traders by platform"""
        return [t for t in self.traders if t.platform == platform]
    
    def get_by_strategy(self, strategy_type: str) -> List[TraderProfile]:
        """Get traders by strategy type"""
        return [t for t in self.traders if strategy_type.lower() in t.strategy_type.lower()]
    
    def generate_report(self) -> str:
        """Generate summary report"""
        verified = self.get_verified_traders()
        
        report = []
        report.append("# Social Media Algo Trader Database Report")
        report.append(f"\n**Generated:** {datetime.now(timezone.utc).isoformat()}")
        report.append("\n## Summary Statistics")
        report.append(f"- **Total Traders:** {len(self.traders)}")
        if not self.traders:
            report.append("- **Collection status:** no live collector configured; 0 entries collected (manual-only database)")
        report.append(f"- **Verified:** {len([t for t in self.traders if t.verification_status == 'Verified'])}")
        report.append(f"- **Suspicious:** {len([t for t in self.traders if t.verification_status == 'Suspicious'])}")
        report.append(f"- **Fake:** {len([t for t in self.traders if t.verification_status == 'Fake'])}")
        
        # By platform
        report.append(f"\n## By Platform")
        platforms = set(t.platform for t in self.traders)
        for platform in platforms:
            count = len(self.get_by_platform(platform))
            verified_count = len([t for t in self.get_by_platform(platform) if t.verification_status == 'Verified'])
            report.append(f"- **{platform}:** {count} traders ({verified_count} verified)")
        
        # Top verified traders
        report.append("\n## Top Verified Traders")
        if not verified:
            report.append("\n_No verified traders recorded yet._")
        for i, trader in enumerate(verified[:10], 1):
            report.append(f"\n### {i}. {trader.username} ({trader.platform})")
            report.append(f"- **Strategy:** {trader.strategy_type}")
            report.append(f"- **Assets:** {', '.join(trader.assets_traded)}")
            report.append(f"- **Evidence Score:** {trader.evidence_quality}/100")
            if trader.claimed_returns:
                report.append(f"- **Claimed Returns:** {trader.claimed_returns:.1%}")
            if trader.claimed_win_rate:
                report.append(f"- **Claimed Win Rate:** {trader.claimed_win_rate:.1%}")
            report.append(f"- **Proof:** {'✅' if trader.broker_screenshots else '❌'} Screenshots | {'✅' if trader.video_proof else '❌'} Video | {'✅' if trader.third_party_verified else '❌'} 3rd Party")
            if trader.notes:
                report.append(f"- **Notes:** {trader.notes}")
        
        return "\n".join(report)

def main(db_file: str = "social_traders.json",
         report_file: str = "SOCIAL_TRADER_REPORT.md") -> int:
    """Clean legacy seed rows and write an honest report.

    There is no live collector in this repo. This run collects nothing and
    never fabricates traders; entries are added manually via add_trader().
    """
    db = SocialMediaTraderDatabase(db_file=db_file)
    removed = db.remove_seed_examples()
    if removed:
        print(f"Removed {removed} hardcoded example trader(s) from {db_file}")
    if removed or not Path(db_file).exists():
        db.save_database()

    report = db.generate_report()
    print(report)
    with open(report_file, "w", encoding="utf-8") as f:
        f.write(report)

    if not db.traders:
        print("\nNo live social-media collector is configured; 0 traders collected. "
              "This run added no data.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
