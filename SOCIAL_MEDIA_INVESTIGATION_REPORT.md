# Social Media Algo Trader Investigation Report

## Investigation Status: 2026-12-15 15:51 UTC

> **Manual research report.** No automated collector is configured for
> this workflow. Run it with workflow_dispatch after adding a real,
> verified trader to `social_traders.json`.

### Collection Status

| Platform | Status | Where to look |
|----------|--------|---------------|
| Reddit | Manual only — no collector | r/algotrading, r/quant, r/daytrading |
| Discord | Manual only — no collector | QuantConnect, Alpaca, TradingView |
| Twitter/X | Manual only — no collector | #algotrading, #tradingbot |
| YouTube | Manual only — no collector | Scalping strategies, live trading |

### Verification Process

1. **Find traders** posting results
2. **Check evidence** quality (screenshots, videos)
3. **Verify authenticity** (detect fakes, Photoshop)
4. **Cross-reference** market data
5. **Reverse engineer** strategy rules
6. **Backtest** with realistic costs
7. **Validate** robustness

### Red Flags We Watch For

- Only posting wins, never losses
- No broker screenshots
- Selling courses/signals
- Unrealistic returns (>100% monthly)
- Vague strategy descriptions
- "DM for signals"
- Affiliate links only

### Green Flags We Look For

- Broker screenshots with timestamps
- Video walkthroughs
- Third-party verification (Kinfo, TraderSync)
- Transparent about losses
- Specific entry/exit rules
- Risk management explained
- 6+ months of history

### Database Status

`social_traders.json` holds only manually added entries. Check it for
current verified traders; 0 entries means nothing has been collected.
