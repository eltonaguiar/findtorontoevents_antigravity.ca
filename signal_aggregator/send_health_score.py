#!/usr/bin/env python3
"""
Send Master-Picks Health Score to Discord

<<<<<<< HEAD
This script sends the current health score of master-picks to the 
=======
This script sends the current health score of master-picks to the
>>>>>>> origin/main
#master-picks Discord channel.

Usage:
    python send_health_score.py

Environment Variables:
    DISCORD_MASTER_PICKS: Webhook URL for #master-picks channel
<<<<<<< HEAD
"""

import os
import sys
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main():
    """Send health score to Discord."""
    # Check for webhook
    webhook_url = os.getenv('DISCORD_MASTER_PICKS')
    if not webhook_url:
        logger.warning("DISCORD_MASTER_PICKS not set; skipping health score send")
        return 0
    
    # Import and send
    try:
        from signal_aggregator.picks_router import PicksRouter
        
        router = PicksRouter()
        success = router.send_master_picks_health_score()
        
        if success:
            logger.info("Health score sent successfully")
            return 0
        else:
            logger.warning("Health score send returned false; treating as non-fatal")
            return 0
            
    except Exception as e:
        logger.warning(f"Health score send error (non-fatal): {e}")
        return 0
=======

Exit codes:
    0 - health score posted to Discord (verified HTTP 2xx, not merely "no
        exception raised")
    1 - anything else: webhook not configured, embed could not be built,
        Discord rejected the post, or the network failed.  The workflow must
        go red in that case.  Before 2026-12-09 every failure was logged as a
        warning and the script exited 0, so the job stayed green while nothing
        ever reached Discord.
"""

import logging
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
logger = logging.getLogger(__name__)


def main() -> int:
    """Send health score to Discord and return a process exit code."""
    webhook_url = os.getenv('DISCORD_MASTER_PICKS')
    if not webhook_url:
        logger.error(
            "DISCORD_MASTER_PICKS is not set; cannot send master-picks health score"
        )
        return 1

    try:
        from signal_aggregator.picks_router import PicksRouter

        router = PicksRouter()
        success = router.send_master_picks_health_score()
    except Exception:
        # Includes the case where the health-score embed itself cannot be
        # built (e.g. a None pick field).  Log the full stack so the failing
        # comparison is visible in the Actions log instead of a one-line warning.
        logger.exception("Health score send failed")
        return 1

    if not success:
        logger.error("Health score was not sent; see the error above")
        return 1

    logger.info("Health score sent successfully")
    return 0
>>>>>>> origin/main


if __name__ == '__main__':
    sys.exit(main())
