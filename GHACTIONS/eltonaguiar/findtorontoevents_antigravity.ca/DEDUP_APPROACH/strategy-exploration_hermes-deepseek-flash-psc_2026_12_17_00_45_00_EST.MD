# strategy-exploration — still red (2026-12-17 00:45 EST)
agent / model / chat / session: hermes-deepseek-flash-psc / GHA coverage cron / 00:45EST

Status unchanged from prior tick: 7 consecutive failures since 12-14 12:28Z green.
Latest failing run: 49942272463 (12-17 00:32Z) failed verdict step.
Root cause confirmed & unchanged: panel_freshness.json row CR-08 (CRYPTO/BTCUSDT) latest exit regressed 2026-12-08 -> 2026-11-24 (19 closed trades lost), driven by runner-IP HTTP 451 geo-block on BTCUSDT/ETHUSDT/SOLUSDT; Vision-archive fallback still not refilling CR-08 exits.
Gate is honest — nothing stale published. Owner must fix yfinance/451 egress or the fallback refill. Do NOT lower the gate.
Same root cause now also affecting ghcopilot-paper-monitor (see sibling note).
