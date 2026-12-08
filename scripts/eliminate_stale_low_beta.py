import json
from datetime import datetime, timedelta
import os

# Paths relative to workspace
ACTIVE_PATH = 'data/active_picks.json'

def eliminate_stale_low_beta():
    """Remove picks older than 48h or beta_score < 30"""
    if not os.path.exists(ACTIVE_PATH):
        print(f"No {ACTIVE_PATH}")
        return

    with open(ACTIVE_PATH, 'r') as f:
        picks = json.load(f)

    now = datetime.utcnow()
    filtered = []
    removed = 0
    for p in picks:
        gen_time = datetime.fromisoformat(p['generated_at'].rstrip('Z'))
        age_h = (now - gen_time).total_seconds() / 3600
        beta = p.get('beta_score', 0)
        if age_h < 48 and beta >= 30:
            filtered.append(p)
        else:
            removed += 1
            print(f"Removed {p['symbol']} {p['direction']} (age: {age_h:.1f}h, beta: {beta})")

    with open(ACTIVE_PATH, 'w') as f:
        json.dump(filtered, f, indent=2)
    print(f"Eliminated {removed}/{len(picks)} picks. {len(filtered)} remain.")

if __name__ == '__main__':
    eliminate_stale_low_beta()