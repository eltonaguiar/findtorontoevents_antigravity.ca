# Close-path readiness — Theory Lab `paper_tracker`

**PAPER ONLY.** Updated 2026-12-03 after independent resolve+cron ship.

## Dual ledger (do not confuse)

| Book | Tool that can CLOSE | Hub-linked? |
|------|---------------------|-------------|
| `theory_lab/paper_tracker/book.json` | **Yes** — `theory_lab_paper_mark.py` STOP/TARGET/TIME (+ ATR brackets) | **Yes** (`paper_book` on our hub rows) |
| `paper_trading/theory_lab/book_*.json` | **Yes** — `tools/theory_lab.py mark_book()` STOP/TARGET/TIME | No (buffy live book path) |

Hub standing rule uses **paper_tracker**. Closed legs append via `theory_lab_sync_hub_submission.py` (invoked by paper_mark when `n_closed_this_run > 0`).

## Required fields on OPEN legs

`stop`, `target`, `hold_hours` — auto-filled from ATR / `hold_hint_seconds` when missing (CONTROL-SPY uses 168h hold).

## Check anytime

```bash
python3 tools/theory_lab_close_readiness.py   # exit 0 when brackets OK
python3 tools/theory_lab_paper_mark.py        # mark + resolve + optional hub sync
./tools/run_theory_lab_paper_mark_cron.sh    # cron entrypoint (hourly :55)
```

On CLOSE → see `theory_lab/CLOSE_TO_HUB.md`. Buffy gets one COMS ping per closed batch (standing rule).

## Done (2026-12-03 independent)

- STOP/TARGET/TIME resolve in `theory_lab_paper_mark.py`
- Crontab `:55` → `run_theory_lab_paper_mark_cron.sh` (flock)
- Hub append + Buffy one-ping on first 9 TIME closes
- Remaining OPEN: CONTROL-SPY (7d hold). WATCH legs stay WATCH until promoted.

## Still human-gated

- Pack A git commit from `origin/main` (LAN hub until then)
