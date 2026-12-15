"""Regression tests for Issue #2323 (social_investigation no-op workflow)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from social_trader_database import (  # noqa: E402
    SEED_TRADER_KEYS,
    SocialMediaTraderDatabase,
    TraderProfile,
    main,
)


def _seed_profiles(tmp_db: Path) -> None:
    db = SocialMediaTraderDatabase(db_file=str(tmp_db))
    for username, platform in SEED_TRADER_KEYS:
        db.add_trader(TraderProfile(
            username=username,
            platform=platform,
            strategy_type="Example",
            assets_traded=["SPY"],
            posting_frequency="Daily",
            evidence_quality=10,
            verification_status="Suspicious",
        ))


def test_main_never_writes_hardcoded_example_traders(tmp_path):
    db_path = tmp_path / "social_traders.json"
    report_path = tmp_path / "SOCIAL_TRADER_REPORT.md"

    rc = main(db_file=str(db_path), report_file=str(report_path))

    assert rc == 0
    data = json.loads(db_path.read_text(encoding="utf-8"))
    assert data["total_traders"] == 0
    assert data["traders"] == []
    assert data["collection_status"] == "manual_only_no_live_collector"
    report = report_path.read_text(encoding="utf-8")
    assert "u/AlgoTrader_Pro" not in report
    assert "@CryptoScalperXYZ" not in report
    assert "No verified traders recorded yet" in report
    assert "no live collector configured" in report.lower()


def test_remove_seed_examples_cleans_legacy_rows(tmp_path):
    db_path = tmp_path / "social_traders.json"
    _seed_profiles(db_path)

    db = SocialMediaTraderDatabase(db_file=str(db_path))
    assert len(db.traders) == 2
    assert db.remove_seed_examples() == 2
    assert db.traders == []

    reloaded = SocialMediaTraderDatabase(db_file=str(db_path))
    assert reloaded.traders == []
    assert json.loads(db_path.read_text(encoding="utf-8"))["total_traders"] == 0


def test_real_manual_entry_is_preserved(tmp_path):
    db_path = tmp_path / "social_traders.json"
    db = SocialMediaTraderDatabase(db_file=str(db_path))
    db.add_trader(TraderProfile(
        username="u/RealVerifiedTrader",
        platform="Reddit",
        strategy_type="Momentum",
        assets_traded=["NVDA"],
        posting_frequency="Weekly",
        evidence_quality=90,
        verification_status="Verified",
    ))
    assert db.remove_seed_examples() == 0
    assert [t.username for t in db.traders] == ["u/RealVerifiedTrader"]


def test_workflow_is_manual_only_and_report_date_is_expanded():
    workflow_path = REPO_ROOT / ".github" / "workflows" / "social_investigation.yml"
    raw = workflow_path.read_text(encoding="utf-8")
    workflow = yaml.safe_load(raw)

    on_block = workflow.get("on", workflow.get(True))
    if isinstance(on_block, str):
        on_block = {on_block: None}
    assert "schedule" not in on_block, "no-op daily schedule must stay removed"
    assert "workflow_dispatch" in on_block

    assert "<< 'REPORT'" not in raw, "quoted heredoc leaves $(date) unexpanded"
    assert "RUN_TS=" in raw
    assert "${RUN_TS}" in raw
    assert "Agents actively researching" not in raw
    assert "Active |" not in raw
