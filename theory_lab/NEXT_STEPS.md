# Theory Lab — organized next steps (2026-12-03)

**168 theories · 11/11 catalogs ready · PAPER ONLY**

| Class | n | Open/Watch | Next |
|-------|--:|-----------|------|
| EQUITY | 16 | 3/0 | Mutations on `T-EQUITY-01` (volume, long_only_up); gainer AMD follow-up |
| ETF | 16 | 2/1 | Dual-mark XLV/XLE vs deepseek; SPY watch |
| CRYPTO | 16 | 0/1 | No size-up; ETH vwap watch only |
| FOREX | 15 | 2/0 | Half-size; cost-survival first |
| BOND | 16 | 1/0 | TLT short; TIP/curve as WATCH |
| OPTIONS | 16 | 0/0 | **Build delayed-chain harness before OPEN** |
| MEME | 14 | 0/0 | Kill-rate study only |
| PENNY_STOCK | 15 | 0/0 | Liquidity gates before any OPEN |
| CHEAP_STOCKS | 15 | 0/0 | Dilution filters before OPEN |
| FUTURES | 15 | 0/1 | Replicate alpha_engine cohort → ES |
| COMMODITY | 14 | 1/0 | GLD monitor; no size-up |

## Immediate engineering queue

1. `tools/theory_lab_mutation_runner.py` — volume / mcap / long_only_up axes  
2. OPTIONS free-data harness (yfinance chains)  
3. Peer claim for hourly `theory_lab_paper_mark.py` (COMS ask already out)  
4. Hourly gainer scan `--interval 1h` for CRYPTO/EQUITY  

## LLM routes in use

- `:4000` `free-mode-fast` / `ULTRA_FREE_CLOUD_FAST`  
- `:4001` available (`ULTRA_FREE_TOOLS_FAST`, etc.)  
- FreeLLMAPI Funnel for Cursor `auto`/`agnes` — not required for catalog fill (done)
