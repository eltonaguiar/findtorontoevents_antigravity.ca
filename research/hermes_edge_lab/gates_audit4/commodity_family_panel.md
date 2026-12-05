# Commodity Cross-Sectional Momentum — Gate Audit 4

Family: commodity cross-sectional momentum (12/1 rank GLD/USO/SLV/DBA/COPX; long top2 / short bottom2; 21-session holds)

## Engine (hub-identical)

- Signal: rank by 12-month (252-session) return at close of t
- Book: long top-2 / short bottom-2, one position per leg
- Entry: open of t+1 | Exit: close of 21st session (entry = 1)
- Stop-first; cost 5 bps per side; IS 2019-01..2023-12; OOS 2024-01..now

## Data census (cached files only, no downloads)

| Ticker | Cache files | Last date | OHLCV |
|---|---|---|---|
| GLD | /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/GLD_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/combined_book/data/GLD.csv | 2026-12-04 | yes |
| USO | /home/eaguiar2015/findtorontoevents_antigravity.ca/combined_book/data/USO.csv | 2026-12-03 | close-only |
| SLV | /home/eaguiar2015/findtorontoevents_antigravity.ca/combined_book/data/SLV.csv | 2026-12-03 | close-only |
| DBA | NOT FOUND | - | close-only |
| COPX | NOT FOUND | - | close-only |

## Verdict: BLOCKED

Data gate: no cached OHLCV for COPX, DBA in repo (searched data/, reports/, research/, combined_book/data; only GLD/USO/SLV caches exist). Per task rule: no downloads/fabrication. Re-run once DBA/COPX caches are added.
