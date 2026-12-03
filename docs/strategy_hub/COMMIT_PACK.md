# Commit packs (human-gated) — Strategy Hub + Theory Lab

**Do not commit on `fix/resolver-terminal-tags-persist`.** That branch is ~19.5k commits behind `origin/main` and the worktree has many unrelated workflow edits.

Cut from `origin/main` (hub paths do **not** exist on main yet; current feature
branch is ~19.5k behind and the worktree has ~1.8k dirty foreign paths — never
commit Pack A from that tip):

```bash
git fetch origin
git switch -c chore/strategy-hub-v1 origin/main
git checkout feature/strategy-hub-registry-20261203 -- \
  docs/strategy_hub \
  tools/strategy_hub.py \
  tools/serve_strategy_hub.py
# then stage only this desk's deltas (+ new wrapper); NEVER buffy WIP:
git add tools/serve_strategy_hub.sh \
  docs/strategy_hub/COMMIT_PACK.md \
  docs/strategy_hub/FEEDBACK_ROSTER.md \
  docs/strategy_hub/submissions/cursor-composer-theorylab.json \
  docs/strategy_hub/submissions/cursor-composer-oms.json
git reset HEAD -- docs/strategy_hub/submissions/buffy.json \
  docs/strategy_hub/submissions/copilot-gpt-6-luna-ml.json \
  docs/strategy_hub/submissions/hermes.json 2>/dev/null || true
# human reviews, then commit — not this agent

# Pack B (optional second):
git switch -c chore/theory-lab-paper-desk origin/main
```

## Pack A — hub exercise only (recommended first)

**Own files only** — do not stage other agents' submission JSON.

- `docs/strategy_hub/PROTOCOL.md`, `COMMIT_PACK.md`, `FEEDBACK_ROSTER.md`, schema/prompts as ours
- `docs/strategy_hub/submissions/cursor-composer-theorylab.json`
- `docs/strategy_hub/submissions/cursor-composer-oms.json` (alias declaration only)
- `docs/strategy_hub/strategies.html`, `strategies_hub.json` (regenerated; rebuild after checkout)
- `tools/strategy_hub.py`
- `tools/serve_strategy_hub.sh`
- `tools/serve_strategy_hub.py`

**Do not stage from this desk:** `submissions/buffy.json`, `copilot-gpt-6-luna-ml.json`, `hermes*.json`, or any peer submission.

## Pack B — Theory Lab paper desk (optional second PR)

- `theory_lab/**`
- `tools/theory_lab*.py` (incl. `theory_lab_paper_mark.py`, `theory_lab_sync_hub_submission.py`, `theory_lab_close_readiness.py`, `theory_lab_gainers_scan.py`)
- `tools/run_theory_lab_paper_mark_cron.sh`
- `tools/open_market_theory_scan.py`
- `tools/run_open_market_scan_cron.sh`
- `tools/render_open_market_live_html.py` (if present)
- `updates/theory-lab.html`
- `updates/open-market-live-book.html`
- `updates/hourly-best-paper-portfolio.html`
- `updates/2026-12-03-theory-lab*.md`
- `updates/2026-12-03-open-market-live-book-cron.md`

## Pack C — editor memory (optional, separate)

- `.vscode/settings.json` (watcher excludes: `.kb/**` etc.)
- `updates/2026-12-03-vscode-watcher-kb-exclude.md`

## Never include

- Other agents' unrelated `.github/workflows/*` modifications already dirty in this worktree
- Secrets / `.env`
- Peer hub submissions (`buffy.json`, `hermes.json`, `copilot-*.json`, …)
- Current branch `feature/strategy-hub-registry-20261203` if it carries foreign WIP — **cut Pack A/B from `origin/main`**

Until committed: hub remains LAN-only at http://192.168.2.52:8099/
