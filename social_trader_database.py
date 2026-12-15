#!/usr/bin/env python3
"""
SOCIAL MEDIA ALGO TRADER DATABASE
Collects and verifies algo traders from Reddit, Discord, Twitter
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict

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
            'last_updated': datetime.now().isoformat(),
            'total_traders': len(self.traders),
            'verified_count': len([t for t in self.traders if t.verification_status == 'Verified']),
            'suspicious_count': len([t for t in self.traders if t.verification_status == 'Suspicious']),
            'fake_count': len([t for t in self.traders if t.verification_status == 'Fake']),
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
        report.append(f"\n**Generated:** {datetime.now().isoformat()}")
        report.append(f"\n## Summary Statistics")
        report.append(f"- **Total Traders:** {len(self.traders)}")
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
        report.append(f"\n## Top Verified Traders")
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

# Example usage
def main():
    ap = argparse.ArgumentParser(description="Social media algo trader database")
    ap.add_argument("--db", default="social_traders.json", help="Trader database JSON")
    ap.add_argument("--report", default="SOCIAL_TRADER_REPORT.md", help="Markdown report output")
    ap.add_argument(
        "--candidates",
        default=None,
        help="Optional JSON list of TraderProfile dicts to add before reporting",
    )
    ap.add_argument(
        "--require-verified",
        type=int,
        default=1,
        help="Fail when fewer than this many verified traders are in the database (default: 1)",
    )
    args = ap.parse_args()

    db = SocialMediaTraderDatabase(args.db)
    print(f"Loaded {len(db.traders)} traders from {args.db}")

    # Real intake: candidates come from an external file (agent output, scraper
    # export, manual curation) - never from a hardcoded list in this script.
    if args.candidates:
        cand_path = Path(args.candidates)
        if not cand_path.is_file():
            print(f"social_trader_database: missing candidates file {cand_path}", file=sys.stderr)
            return 1
        for row in json.loads(cand_path.read_text(encoding="utf-8")):
            db.add_trader(TraderProfile(**row))
        db.save_database()
        print(f"Added candidates from {cand_path}: {len(db.traders)} traders total")

    report = db.generate_report()
    print(report)

    with open(args.report, "w") as f:
        f.write(report)

    verified = len(db.get_verified_traders())
    print(f"\nDatabase has {len(db.traders)} traders ({verified} verified)")
    if verified < args.require_verified:
        print(
            f"::error::only {verified} verified traders, need {args.require_verified}",
            file=sys.stderr,
        )
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
