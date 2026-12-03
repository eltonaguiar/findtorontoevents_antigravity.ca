# Commit packs (human-gated) — Strategy Hub + Theory Lab

**Do not commit on `fix/resolver-terminal-tags-persist`.** That branch is ~19.5k commits behind `origin/main` and the worktree has many unrelated workflow edits.

Cut from `origin/main`:

```bash
git fetch origin
git switch -c chore/strategy-hub-v1 origin/main   # pack A
# or
git switch -c chore/theory-lab-paper-desk origin/main  # pack B
```

## Pack A — hub exercise only (recommended first)

- `docs/strategy_hub/**` (PROTOCOL, schema, submissions/, strategies.html, strategies_hub.json, COMMIT_PACK.md)
- `tools/strategy_hub.py`
- `tools/serve_strategy_hub.sh`
- `tools/serve_strategy_hub.py`

## Pack B — Theory Lab paper desk (optional second PR)

- `theory_lab/**`
- `tools/theory_lab*.py`
- `tools/theory_lab_sync_hub_submission.py`
- `tools/open_market_theory_scan.py`
- `tools/run_open_market_scan_cron.sh`
- `tools/render_open_market_live_html.py`
- `updates/theory-lab.html`
- `updates/open-market-live-book.html`
- `updates/hourly-best-paper-portfolio.html`
- `updates/2026-12-03-theory-lab*.md`
- `updates/2026-12-03-open-market-live-book-cron.md`

## Never include

- Other agents' unrelated `.github/workflows/*` modifications already dirty in this worktree
- Secrets / `.env`
- Writing into `docs/strategy_hub/submissions/buffy.json` or `hermes.json` from this desk

Until committed: hub remains LAN-only at http://192.168.2.52:8099/
