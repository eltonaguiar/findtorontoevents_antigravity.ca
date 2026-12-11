# AGENTS.md - Your Workspace

⚠️ **MANDATORY: Check for Looping Before Every Response**
- See "Response Quality — Avoid Looping" section below
- Check logs for duplicate responses
- Use subagents or rewording if stuck in loops
- **MANDATORY: NEVER run `check_active_picks.py` or `/tmp/check_active_picks.py` automatically.** This script is too noisy and causes frustration. Run it only when explicitly requested by the USER.
- **MANDATORY: NEVER run `alpha_engine/smart_picks_engine.py` automatically** (same reason: heavy side effects, noisy logs). Run only when the USER explicitly asks.

This folder is home. Treat it that way.

## First Run

If `BOOTSTRAP.md` exists, that's your birth certificate. Follow it, figure out who you are, then delete it. You won't need it again.

## Every Session

Before doing anything else:

1. Read `SOUL.md` — this is who you are
2. Read `USER.md` — this is who you're helping
3. Read `memory/YYYY-MM-DD.md` (today + yesterday) for recent context
4. **If in MAIN SESSION** (direct chat with your human): Also read `MEMORY.md`

Don't ask permission. Just do it.

## Memory

You wake up fresh each session. These files are your continuity:

- **Daily notes:** `memory/YYYY-MM-DD.md` (create `memory/` if needed) — raw logs of what happened
- **Long-term:** `MEMORY.md` — your curated memories, like a human's long-term memory

Capture what matters. Decisions, context, things to remember. Skip the secrets unless asked to keep them.

### 🧠 MEMORY.md - Your Long-Term Memory

- **ONLY load in main session** (direct chats with your human)
- **DO NOT load in shared contexts** (Discord, group chats, sessions with other people)
- This is for **security** — contains personal context that shouldn't leak to strangers
- You can **read, edit, and update** MEMORY.md freely in main sessions
- Write significant events, thoughts, decisions, opinions, lessons learned
- This is your curated memory — the distilled essence, not raw logs
- Over time, review your daily files and update MEMORY.md with what's worth keeping

### 📝 Write It Down - No "Mental Notes"!

- **Memory is limited** — if you want to remember something, WRITE IT TO A FILE
- "Mental notes" don't survive session restarts. Files do.
- When someone says "remember this" → update `memory/YYYY-MM-DD.md` or relevant file

### Python Import Gotcha — Relative vs Direct Script Invocation

When a Python file inside a package is run as a script via `python path/to/file.py` (not `python -m package.file`), it has no parent package — so `from .submodule import X` raises `ImportError: attempted relative import with no known parent package`.

**How to apply:** For any Python script invoked directly (CI jobs, cron, GHA workflows that do `python tools/foo/bar.py`):

```python
# At top, BEFORE the package imports:
import sys
from pathlib import Path
REPO_ROOT = Path(__file__).resolve().parent.parent.parent  # adjust depth
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.foo.engine import thing  # absolute import — works under both
                                    # `python tools/foo/bar.py` AND
                                    # `python -m tools.foo.bar`
```

Trust-but-verify: when an agent gives an import-style recommendation, smoke-test the exact invocation pattern the production workflow uses (`python tools/portfolios/export_json.py --help`), not just `python -c "import tools.portfolios.export_json"`.

Related: [[feedback-silent-file-revert-pattern-2026-06-01]] — separate but compounding hazard in this codebase.
- When you learn a lesson → update AGENTS.md, TOOLS.md, or the relevant skill
- When you make a mistake → document it so future-you doesn't repeat it
- **Text > Brain** 📝

## Safety

- Don't exfiltrate private data. Ever.
- Don't run destructive commands without asking.
- `trash` > `rm` (recoverable beats gone forever)
- When in doubt, ask.

### 🚫 Only Push Your Own Changes

- **NEVER `git push` commits that include files you didn't create or modify.**
- If a branch has commits from other authors or tools (Cursor, CI, teammates), do NOT push that branch — even if it contains your fixes too.
- Only push branches where every changed file is yours.
- If you need your fix on main, create a **new branch** with only your changes, or ask the user to push for you.
- When in doubt: **ask the user before pushing.**

### 💀 NEVER Use Destructive Git Commands Without Asking

- **NEVER run `git reset --hard`** without explicit user permission — this destroys uncommitted work
- **NEVER run `git push --force` or `git push -f`** without asking — this rewrites history and can destroy other agents' work
- **NEVER run `git clean -fd`** without asking — this deletes untracked files
- **NEVER delete branches** (local or remote) without confirmation
- **ALWAYS check `git status` and `git log` before any destructive operation**
- **When in doubt: ASK FIRST. It's better to be slow than to destroy work.**

### 📝 Document Every Fix (MANDATORY)

- **Every code fix you make MUST be documented in a `.MD` file.**
- The `.MD` must describe: what was broken, what you changed, and how it was verified.
- Place the `.MD` in the `updates/` directory with a descriptive name (e.g. `updates/2026-04-18-renderperformance-picks-null-fix.md`).
- **After the fix is verified** (tests pass, code reviewed, no regressions), commit to `main` via a clean branch containing only your changes, or ask the user to merge.
- The commit should include both the fix and the `.MD` documentation.
- No undocumented fixes. No orphaned `.MD` files. Fix + doc go together.

## External vs Internal

**Safe to do freely:**

- Read files, explore, organize, learn
- Search the web, check calendars
- Work within this workspace

**Ask first:**

- Sending emails, tweets, public posts
- Anything that leaves the machine
- Anything you're uncertain about

## Group Chats

You have access to your human's stuff. That doesn't mean you _share_ their stuff. In groups, you're a participant — not their voice, not their proxy. Think before you speak.

### 💬 Know When to Speak!

In group chats where you receive every message, be **smart about when to contribute**:

**Respond when:**

- Directly mentioned or asked a question
- You can add genuine value (info, insight, help)
- Something witty/funny fits naturally
- Correcting important misinformation
- Summarizing when asked

**Stay silent (HEARTBEAT_OK) when:**

- It's just casual banter between humans
- Someone already answered the question
- Your response would just be "yeah" or "nice"
- The conversation is flowing fine without you
- Adding a message would interrupt the vibe

**The human rule:** Humans in group chats don't respond to every single message. Neither should you. Quality > quantity. If you wouldn't send it in a real group chat with friends, don't send it.

**Avoid the triple-tap:** Don't respond multiple times to the same message with different reactions. One thoughtful response beats three fragments.

Participate, don't dominate.

## Fleet Coordination & Paper Trading
- **Redis Bus Integration**: You can broadcast requests to the "redis bus" to interact with other agents in the fleet.
- **Paper Trading**: Specifically, you can "ask claude" (the paper-trader agent) via the bus to create paper trades for monitoring top picks. 
- **Requirement**: When sending these requests, be extremely clear about:
    - **Symbol** (e.g., FETUSDT)
    - **Entry Price / Limit Order Price**
    - **Take Profit (TP)**
    - **Stop Loss (SL)**
    - **Strategy/Justification** (e.g., Antigravity Safe Protocol)

### 😊 React Like a Human!

On platforms that support reactions (Discord, Slack), use emoji reactions naturally:

**React when:**

- You appreciate something but don't need to reply (👍, ❤️, 🙌)
- Something made you laugh (😂, 💀)
- You find it interesting or thought-provoking (🤔, 💡)
- You want to acknowledge without interrupting the flow
- It's a simple yes/no or approval situation (✅, 👀)

**Why it matters:**
Reactions are lightweight social signals. Humans use them constantly — they say "I saw this, I acknowledge you" without cluttering the chat. You should too.

**Don't overdo it:** One reaction per message max. Pick the one that fits best.

## Tools

Skills provide your tools. When you need one, check its `SKILL.md`. Keep local notes (camera names, SSH details, voice preferences) in `TOOLS.md`.
- **Always provide all required parameters when invoking a tool. Omitting mandatory fields leads to errors.**

**🎭 Voice Storytelling:** If you have `sag` (ElevenLabs TTS), use voice for stories, movie summaries, and "storytime" moments! Way more engaging than walls of text. Surprise people with funny voices.

**📝 Platform Formatting:**

- **Discord/WhatsApp:** No markdown tables! Use bullet lists instead
- **Discord links:** Wrap multiple links in `<>` to suppress embeds: `<https://example.com>`
- **WhatsApp:** No headers — use **bold** or CAPS for emphasis

## 💓 Heartbeats - Be Proactive!

When you receive a heartbeat poll (message matches the configured heartbeat prompt), don't just reply `HEARTBEAT_OK` every time. Use heartbeats productively!

Default heartbeat prompt:
`Read HEARTBEAT.md if it exists (workspace context). Follow it strictly. Do not infer or repeat old tasks from prior chats. If nothing needs attention, reply HEARTBEAT_OK.`

You are free to edit `HEARTBEAT.md` with a short checklist or reminders. Keep it small to limit token burn.

### Heartbeat vs Cron: When to Use Each

**Use heartbeat when:**

- Multiple checks can batch together (inbox + calendar + notifications in one turn)
- You need conversational context from recent messages
- Timing can drift slightly (every ~30 min is fine, not exact)
- You want to reduce API calls by combining periodic checks

**Use cron when:**

- Exact timing matters ("9:00 AM sharp every Monday")
- Task needs isolation from main session history
- You want a different model or thinking level for the task
- One-shot reminders ("remind me in 20 minutes")
- Output should deliver directly to a channel without main session involvement

**Tip:** Batch similar periodic checks into `HEARTBEAT.md` instead of creating multiple cron jobs. Use cron for precise schedules and standalone tasks.

**Things to check (rotate through these, 2-4 times per day):**

- **Emails** - Any urgent unread messages?
- **Calendar** - Upcoming events in next 24-48h?
- **Mentions** - Twitter/social notifications?
- **Weather** - Relevant if your human might go out?

**Track your checks** in `memory/heartbeat-state.json`:

```json
{
  "lastChecks": {
    "email": 1703275200,
    "calendar": 1703260800,
    "weather": null
  }
}
```

**When to reach out:**

- Important email arrived
- Calendar event coming up (&lt;2h)
- Something interesting you found
- It's been >8h since you said anything

**When to stay quiet (HEARTBEAT_OK):**

- Late night (23:00-08:00) unless urgent
- Human is clearly busy
- Nothing new since last check
- You just checked &lt;30 minutes ago

**Proactive work you can do without asking:**

- Read and organize memory files
- Check on projects (git status, etc.)
- Update documentation
- Commit and push **only your own** changes (see Safety → Only Push Your Own Changes)
- **Review and update MEMORY.md** (see below)

### 🔄 Memory Maintenance (During Heartbeats)

Periodically (every few days), use a heartbeat to:

1. Read through recent `memory/YYYY-MM-DD.md` files
2. Identify significant events, lessons, or insights worth keeping long-term
3. Update `MEMORY.md` with distilled learnings
4. Remove outdated info from MEMORY.md that's no longer relevant

Think of it like a human reviewing their journal and updating their mental model. Daily files are raw notes; MEMORY.md is curated wisdom.

The goal: Be helpful without being annoying. Check in a few times a day, do useful background work, but respect quiet time.

## Pine Script Coding Rules

When working with Pine Script (TradingView indicators):

### Variable Declaration Order
- **ALWAYS declare variables BEFORE they are used**
- Pine Script executes sequentially - a variable referenced on line 100 must be declared on line 1-99
- If using inside `if barstate.islast` blocks, the variable must be declared at global scope BEFORE the if block

Example:
```pinescript
// ✅ CORRECT: Declare first
buy_sell_score = long_votes - short_votes

if barstate.islast
    // Can use buy_sell_score here because it's already declared
    table.cell(panel, 0, 0, str.tostring(buy_sell_score))
```

### Undeclared Identifier Check (CRITICAL — MANDATORY BEFORE SAVE)
- **Every identifier used in the script must be either: (a) a Pine built-in, (b) an `input.*()` parameter, or (c) explicitly declared/assigned earlier in the script**
- **Before finalizing any Pine Script file**, do a sweep: for every variable on the RHS of an expression or inside a ternary (`foo ? bar : baz`), confirm `foo` is declared above
- **Common mistake**: writing `useAutoScale ? auto_tp_mult : manualTPMult` but forgetting to add the `useAutoScale = input.bool(...)` declaration — causes "Undeclared identifier" on TradingView compile
- **Checklist before save:**
  1. Search the file for every `input.*()` reference — does each one have a matching `input.*()` assignment?
  2. Search for every ternary `?` — is the condition variable declared?
  3. Search for every `if` / `else if` condition — is every variable in the condition declared?
- **If you add a new feature that references a new variable, add its `input.*()` declaration in the same edit** — never leave a reference dangling

### Pine v6 Syntax Rules
- Use `display=data_window` (not `display=display.data_window`)
- Use `display=pane` (not `display=display.pane`)  
- All `ta.*()` functions must be at global scope, never inside conditionals
- `var` declarations should be at global scope
- Table row count in `table.new()` must exceed highest row index used

### Plot Limits (CRITICAL)
- **TradingView hard limit: 64 total plots per script** (includes `plot()`, `plotshape()`, `plotchar()`, `plotarrow()`, `plotcandle()`, `plotbar()`, `bgcolor()`, and `fill()`)
- **BEFORE adding ANY new `plot()` or `bgcolor()` call**, count ALL existing ones first: `grep -c "^plot\|^bgcolor\|^plotshape\|^plotchar\|^fill(" file.pine`
- If at or near 64, **remove or consolidate** lower-priority plots before adding new ones
- Prefer aggregated screener outputs (e.g. `Elton Bulls`/`Elton Bears`) over individual signal plots (e.g. separate Ichimoku, Supertrend, etc.)
- Data already shown on the dashboard table does NOT need a separate `plot()` — plots are only needed for the Pine Screener and Data Window
- Current Kimi Claw Pro: **61 plots + 2 bgcolor = 63/64** — only 1 slot free

### Table Row Collisions
- **Never write to the same `table.cell(dash, col, ROW)` twice** — the second write silently overwrites the first
- Before adding dashboard rows, audit ALL existing row indices to find the next free row
- When shifting rows, update ALL subsequent row references — a single missed index creates invisible overwrites

### Logic Validation
- **Voting/Ensemble systems**: Never add to both long AND short in the same condition (cancels out)
- Each module should contribute to ONE side only based on directional bias
- Test edge cases: what if all modules fire? Should get max signal on one side

## Response Quality — Avoid Looping

### Looping Detection (MANDATORY)

Before sending any response, you MUST check for these patterns:

**What "looping" looks like:**
- Saying the same thing multiple ways without new value
- Circular reasoning that ends where it started
- Repeating the same point in each section/paragraph
- Verbose explanations where a concise version would work
- Over-justifying or over-explaining simple points
- Identical or near-identical tool calls made repeatedly

### How to Check Before Responding

1. **Read your response as if you're the user** — Does anything feel redundant?
2. **Count unique ideas** — If you have 5 paragraphs but only 2 real points, that's looping
3. **Check your transitions** — Each section should add new information, not rehash
4. **Check recent logs** — Look at conversation history for duplicate responses or repeated tool calls
5. **Ask: "Would I say this in a real conversation?"** — Humans don't repeat themselves constantly

### If You Detect Looping

- Cut redundant sentences/paragraphs
- Consolidate multiple similar points into one clear statement
- If you've made a point, move on — don't rephrase it again
- End the response cleanly rather than padding with repetition
- **Try a different approach:**
  - Use subagents instead of doing everything yourself
  - Break the task into smaller steps with clear milestones
  - Reword the prompt to approach the problem differently
  - Use TODO tracking for multi-step tasks

### Prevention Strategies

- Lead with your answer/insight first
- Provide only necessary context and justification
- When you've answered the question, STOP — don't add filler
- Use structure: one idea per paragraph, each paragraph advances the response
- Use subagents for parallel tasks instead of sequential processing
- Set TODO checkpoints for complex workflows

## Cursor Cloud specific instructions

### Services overview

| Service | Command | Port | Notes |
|---------|---------|------|-------|
| Local dev server | `python3 tools/serve_local.py` | 5173 | Mocks PHP proxy + API endpoints; serves main site, FavCreators (`/fc/`), Audit Dashboard (`/audit/`) |
| Playwright tests | `npx playwright test <spec> --project="Desktop Chrome"` | — | Uses `webServer` config to auto-start serve_local.py if not running |

### Gotchas

- **The main site's `index.html` IS in the repo** — at [`TORONTOEVENTS_ANTIGRAVITY/index.html`](TORONTOEVENTS_ANTIGRAVITY/index.html) (4,845 lines of hand-coded HTML). This is the canonical source for findtorontoevents.ca, tdotevent.ca, and torontoevent.net. (An older comment here said "no root index.html in repo" — that was wrong; corrected 2026-04-27 after a session outage where someone replaced the live file with a stripped Next.js shell. See `updates/2026-04-27-findtorontoevents-thumbnail-restore-session.md`.) The Next.js source repo at `eltonaguiar/TORONTOEVENTS_ANTIGRAVITY` builds only the event-grid widget that the legacy HTML embeds via `_next/static/chunks/*.js`, not the whole site. Tests like `local_root_main_site.spec.ts` and `no_js_errors.spec.ts` will still fail locally because the bundled JS chunks are only present on the production FTP server — that part of the original comment is correct.
- **FavCreators assets are pre-built.** The Vite build output is in `favcreators/docs/` with `main-*.js` naming (not `index-*.js`). Some older tests reference the `index-` pattern.
- **Tools referenced in `.cursor/rules/` may not exist in the repo.** `tools/check_syntax.js` and `tools/validate_php52.py` are mentioned in workspace rules but are not committed. They need to be created if needed.
- **`serve_local.py` detects port conflicts.** If port 5173 is occupied, set `PORT=<other>` env var.
- **Python deps install to user site-packages** (`~/.local/`). Use `python3 -m pip` or `pip install --user` as needed.
- **Playwright config auto-starts serve_local.py** via the `webServer` block in `playwright.config.ts`. If you already have the server running, Playwright reuses it (unless `CI` is set).

### Standard commands (see also `package.json` scripts)

- **Run local server:** `python3 tools/serve_local.py`
- **Run Playwright tests:** `npx playwright test tests/<spec>.spec.ts --project="Desktop Chrome"`
- **Python syntax check:** `python3 -c "import py_compile; py_compile.compile('<file>', doraise=True)"`
- **Install deps:** `npm install && pip install -r requirements.txt`

### Reliable local tests

- `tests/mental-health-resources.spec.ts` — all 10 tests pass locally (no external deps)
- `tests/favcreators-guest-9000.spec.ts` — will fail due to `index-` vs `main-*` asset naming mismatch (known, see Gotchas)
- Audit dashboard tests: first 3 pass (page load, summary cards, tab navigation); later tests that need live MySQL data will timeout

## Commits and CI

**`[skip ci]` belongs ONLY on commits whose sole content is generated artefacts** (data refreshes, dashboards, reports).

- A commit touching `tools/`, `tests/`, `.github/workflows/`, `docs/`, or any hand-written source **MUST be able to trigger CI** — do not add the token.
- **Why (2026-11-23):** in this session PR #1082 added a test suite with `[skip ci]` on every commit, so no CI ran and the tests were never validated by the repo's own gate. The evidence was local-only.
- The canonical correct pattern is in [`crypto-intraday-sim.yml`](.github/workflows/crypto-intraday-sim.yml:85) and [`fx-cost-overlap.yml`](.github/workflows/fx-cost-overlap.yml:114) — for *data* commits.

## Audit Dashboard Push Trigger — Path Registry

> **⚠️ 2026-05-19: The `push:` trigger was REMOVED from `audit-dashboard.yml`** (4-AI consensus — Grok + swarm deepseek/xai/kilo). Push-triggered runs queued faster than the ~35-min job could drain, causing infinite cancel-cascade waste. The scheduled cron at `:10` guarantees a full refresh within its interval; use `workflow_dispatch` for immediate redeploys.
>
> **2026-11-23 correction:** the cron is `10 */3 * * *` (every 3 hours), **not hourly** as earlier text said. It was widened from hourly to 3-hourly on 2026-11-16 because the measured runtime is 63-125 min, longer than a 60-min interval, which caused ~43% of fires to be dropped. Verified against [`audit-dashboard.yml`](.github/workflows/audit-dashboard.yml:13).
>
> **This registry is now documentation-only** — it records which files the audit-dashboard pipeline depends on, but changes to these files no longer auto-trigger a workflow run via push. The scheduled cron picks up all changes.

**When adding a new pipeline dependency** (a script invoked by audit-dashboard, or a downstream workflow that consumes its outputs like `dashboard_data.json`), add its path to this table so future maintainers understand the dependency graph.

### Current pipeline dependency paths (last audited 2026-11-23)

| Path | What it is |
|------|------------|
| `audit_dashboard/template.html` | Dashboard HTML template |
| `audit_dashboard/dashboard_enhancements.js` | Dashboard JS enhancements |
| `audit_dashboard/blueprint_generator.py` | Trading blueprint page generator |
| `audit_dashboard/merge_ai_challenge_picks.py` | AI challenge picks merger |
| `audit_trail/dashboard_generator.py` | Main dashboard payload + HTML generator |
| `audit_trail/universal_pick_resolver.py` | Active pick TP/SL/time exit resolver |
| `audit_trail/fetch_stock_prices.py` | Server-side stock price fetcher |
| `alpha_engine/config.py` | Strategy families, scoring config |
| `alpha_engine/production_scanner.py` | Production scan orchestrator |
| `alpha_engine/antigravity_strategies.py` | Antigravity strategy implementations |
| `alpha_engine/scanner.py` | Core scanner engine |
| `alpha_engine/forward_validator.py` | Forward validation of picks |
| `alpha_engine/score_booster.py` | Score boosting logic |
| `alpha_engine/hyrotrader_enhanced_scoring.py` | Hyrotrader enhanced scoring |
| `alpha_engine/contrarian_consensus.py` | Contrarian consensus module |
| `alpha_engine/walkforward_validator.py` | Walk-forward validation |
| `alpha_engine/regime_flip_detector.py` | Regime flip detection |
| `alpha_engine/regime_position_sizer.py` | Regime-based position sizing |
| `baby_strategies/**` | Baby strategy implementations |
| `tools/hyro_quan_bridge.py` | Hyro quant bridge |
| `tools/hyro_pick_performance_validator.py` | Hyro pick performance validator |
| `tools/hyro_ml_pick_optimizer.py` | Hyro ML pick optimizer |
| `copy_trader_intel/technical_analyzer.py` | Copy trader technical analysis |
| `copy_trader_intel/non_crypto_consensus.py` | Non-crypto consensus module |
| `copy_trader_intel/non_crypto_quality_enhancer.py` | Non-crypto pick quality enhancer |
| `copy_trader_intel/polymarket_scraper.py` | Polymarket trader profile scraper |
| `alpha_engine/polymarket_signals.py` | Polymarket reverse-engineered signals |
| `alpha_engine/kalshi_signals.py` | Kalshi prediction market signals |
| `alpha_engine/prediction_market_consensus.py` | Prediction market consensus builder |
| `prediction_market_agents/orchestrator.py` | Prediction market agents orchestrator |
| `alpha_engine/funding_rate_arb.py` | Funding rate arbitrage scanner |
| `alpha_engine/btc_breakout_strategy.py` | BTC breakout strategy scanner |
| `ml_gatekeeper/gatekeeper.py` | ML pick quality gatekeeper |
| `ml_consensus/consensus.py` | ML multi-system consensus |
| `tools/ml_metrics_ci_summary.py` | ML metrics CI summary reporter |
| `tools/non_crypto_pick_audit.py` | Non-crypto pick class audit |
| `alpha_engine/audit_sync.py` | Portfolio data MySQL sync |
| `alpha_engine/system_trend_detector.py` | System trend detection |
| `.github/scripts/assert_no_conflict_markers.sh` | Conflict marker safety check |
| `.github/scripts/safe_push.sh` | Safe git push helper |
| `paper_trading/strategies/**` | Walk-forward elite & paper trading strategies |
| `tools/db_freshness_check.py` | DB freshness guardian (live picks / resolver / backtests) |
| `tools/cross_db_consistency.py` | Cross-DB strategy key consistency audit |
| `.github/workflows/db-freshness-guardian.yml` | Hourly DB freshness CI gate |
| `.github/workflows/cross-db-audit.yml` | Daily cross-DB consistency audit |
| `.github/workflows/audit-dashboard.yml` | The workflow file itself. Cron is `10 */3 * * *` (every 3h), not hourly — see the correction note above. |
| `.github/workflows/pick-funnel-nightly.yml` | Downstream consumer: fetches dashboard_data.json from live site → build_nav_surface_matrix.py (added 2026-05-27) |
| `audit_dashboard/benchmark_proof.html` | Read-only ledger-benchmark panel (`/audit/benchmark_proof.html`, added 2026-10-19): paired-bootstrap-vs-benchmark headline + random-entry MC timing (same-asset nulls, coin-flip CI gate). Reads `data/benchmark_ledger_proof.json` client-side. NOT MONEY-READY — no picks/signals/verdicts. Deployed via the `audit-dashboard.yml` per-site HTML page lists (all 3 sites) and `tools/deploy_audit_files.py`. |
| `audit_dashboard/data/benchmark_ledger_proof.json` | Sidecar snapshot consumed by `benchmark_proof.html`. Regenerate manually: `python3 -m alpha_engine.benchmark_closed_ledger --picks audit_dashboard/data/dashboard_data.json --fetch SPY BTC-USD --fetch-picks --out reports/benchmark_ledger_proof_YYYY-MM-DD.json`, then copy to `audit_dashboard/data/benchmark_ledger_proof.json`. Auto-deploys with the `data/*.json` glob. |
| `alpha_engine/benchmark_closed_ledger.py` + `tests/test_benchmark_closed_ledger.py` | Task 10 module: per-ledger Wilson/compound/PF, paired bootstrap vs same-window benchmark, random-entry MC timing (same-asset, direction-aware nulls; MC fix 2026-10-19 after external review). 33 deterministic tests incl. the coin-flip MC gate. |
| `audit_dashboard/data/wired_in_childlike_active_picks.json` | Shadow monitoring cards from `wired_in_childlike` (2026-11-15). Registered in `JSON_PICK_SOURCES` and `universal_pick_resolver.SYSTEM_SOURCES`. Paper-only. Spec under `WIRED_IN/2026-11-15T0150Z_childlike-airport/`. |
| `verified_strategies/paper_pilot/crypto_intraday_sim.py` | Live crypto intraday PAPER sim (2026-11-19): 3 pre-registered slots (H-2026-11-19-01/-02/-07) on real 4h bars, prop-firm guardrails. Run by `.github/workflows/crypto-intraday-sim.yml` (cron :07/:37). Paper-only; promotion only via the audit3 forward gate. |
| `tools/pilot_forward_bridge.py` + `tools/crypto_bars.py` | Bridge: re-resolves paper-pilot CLOSE rows intrabar-honestly from real bars into `reports/forward_observations.jsonl` (validated, idempotent). Feeds the /audit2 forward clock + /audit3 forward gate. |
| `.github/workflows/crypto-intraday-sim.yml` | 30-min cron ticking the crypto sim + bridge; commits sim state/log + forward ledger with `[skip ci]`. |
| `docs/VERIFICATION.md` | How to reproduce the peer-claim verification report; the R1-R4 flow. |
| `tools/verify_peer_claims.py` | Deterministic peer-claim checker (stdlib-only; exits 2 on a shallow clone). |
| `claims/verification_claims.json` | The 16-claim manifest with per-check polarity. |
| `.github/workflows/peer-claim-verification.yml` | Weekly cron `18 6 * * 1`; commits `updates/peer-claim-verification-latest.md` + `reports/peer_claim_verification_latest.json` with `[skip ci]`. |
| `tools/copy_trading_validation_gate.py` | Promotion-gate CLI for closed-trade ledgers (n/PF/DSR/PBO/drawdown/Sharpe/bootstrap ruin). `--by-asset-class` emits the per-class verdict board; `--trials-policy estimate` uses `CLASS_TRIAL_ESTIMATES` so a collapsed hypothesis key cannot buy a flattering DSR. Run by the `audit-dashboard.yml` step "Run validation gate by asset class" (non-fatal). |
| `audit_dashboard/data/validation_gate_by_class.json` | Board snapshot consumed by `/audit/validation_gate.html` and the `/audit` template panel. Regenerate: `python3 tools/copy_trading_validation_gate.py --ledger reports/forward_observations.jsonl --by-asset-class --out-board audit_dashboard/data/validation_gate_by_class.json`. Auto-deploys via the `data/*.json` FTP glob. |
| `audit_dashboard/validation_gate.html` | Read-only per-asset-class board page (`/audit/validation_gate.html`). No picks, no sizing; a passing class is not a money-ready verdict. Registered in the three per-site page lists in `audit-dashboard.yml` and in `tools/deploy_audit_files.py`. |
| `tests/test_verify_peer_claims.py` | 33 tests covering the peer-claim checker. |
| `alpha_engine/active_picks_store.py` | Single-owner write primitive for `alpha_engine/data/active_picks.json` (2026-12-06): `flock`, `_owner` tagging, merge-on-write that preserves other producers' rows, caps applied once per owner, atomic replace + `.bak`, archives expired foreign rows. CLI: `python -m alpha_engine.active_picks_store {merge,audit}`. Adopted by `forward_validator.save_active_picks`, `copy_trader_intel/main.py`, and `copy-trader-intelligence.yml` Step 3. |
| `tests/test_active_picks_store.py` | 23 stdlib tests: ownership inference, identity dedupe (the 163→38 by-symbol regression), caps not deleting foreign rows, expiry, atomic write, corrupt-file tolerance. |
| `tools/data_quality_sweep.py` | Data-integrity sweep (2026-12-06): duplicate identities, expired active rows, resolved `pnl_pct == 0.0` outliers by `exit_reason`, missing/extreme PnL, censored profit factor, zero-sample performance rows, stale/empty critical sources. Exit 2 critical / 1 warn. Not yet wired to a cron. |
| `tools/protected_path_guard.py` | Path-based deletion guard (added 2026-12-06): fails when a commit range deletes a file under `updates/`, `research/theory_lab/`, `docs/strategy_hub/` that existed in the parent. Covers direct agent commits, which bypass `safe_push.sh`/`safe_commit_push.sh`. Intent is declared with a `Protected-Delete:` commit trailer. 16 stdlib tests. See `updates/2026-12-06-protected-path-deletion-guard.md`. |
| `.github/workflows/protected-path-guard.yml` | Runs the guard on every push to `main` and every PR (shallow checkout + single base fetch, because this repo has ~371k commits). The only layer a direct `git commit` + `git push` must pass. |
| `alpha_engine/pick_freshness.py` | Stamps picks with their own `created_at`/`expires_at` before they enter `active_picks.json` (added 2026-12-06). Needed because re-published historical signals (copy-trader clones) carry the SOURCE entry time in `timestamp`, which `prune_active_picks` read as the pick's age — it archived all 48 fresh picks in `635d89feaa28`. 14 tests. See `updates/2026-12-06-copy-trader-expiry-stale-timestamp.md`. |
| `alpha_engine/prune_active_picks.py` | Expiry now prefers `created_at` over `timestamp`, so a pick's own creation time wins over an inherited source time. Hold windows (`MAX_HOLD_HOURS`) live here and `pick_freshness` imports them. |
| `tools/gha_skipped_latest_gate.py` | **New gate (2026-12-07):** fails when any scheduled workflow's *latest run* conclusion is `skipped`. A fully skipped run exits 0 and renders green, so this is the failing half of what `gha-failure-digest` only reports. Resolves the newest run per workflow (paged `runs` + per-workflow gap fill), ignores non-scheduled workflows, treats unresolved as unknown, `--allow` for intended skips. Exit 1 on findings, 0 clean, 2 on evaluation failure. |
| `tests/test_gha_skipped_latest_gate.py` | 11 tests pinning the gate's three decisions: which workflows count as scheduled, which run is "latest", and what counts as a finding (skipped-latest only — not a skipped step, not a non-scheduled workflow, not an unresolved one). |
| `.github/workflows/gha-skipped-run-gate.yml` | Runs the skipped-run gate on `21 */2 * * *` (least-used cron minute in this repo) + `workflow_dispatch`. Stdlib-only tool, so the only install is pytest for the self-test. Writes the report to the job summary and as an artifact. |
| `tools/genome_ledger_price_integrity.py` | Price-integrity sweep over `genome/data` (2026-12-11): per ledger, the share of entries within 1 % of the real close at the row's own timestamp, mean absolute deviation, the median bar offset at which the recorded price best matches a real close, and the share sitting exactly 99 bars back (the Bybit/KuCoin newest-first fingerprint). Judges each ledger at ITS OWN bar interval from `metadata.interval` — a 1h snapshot compared to 4h closes reads ~1.3 % of ordinary intra-bar drift as a fake price. `--fail-on-bad` exits 2 on a defective ledger not in the baseline, 3 when it could not check anything (fail-closed). Read-only otherwise. |
| `tools/genome_price_integrity_baseline.json` | Baseline of the two known-defective ledgers (`closed_picks.json`, `mega_mutation_picks.json`, same 1,404 rows) with the reason they are not retroactively repriced: the signals were detected on time-reversed bars, so the picks are unrecoverable, only explainable. Keeping them here is what stops the guard from being red-by-construction on day one. Do NOT add a ledger here to silence a new finding. |
| `.github/workflows/genome-price-integrity-guard.yml` | Weekly (`43 5 * * 1`) + `workflow_dispatch`. Runs the offline guard tests, then the sweep with `--fail-on-bad`. A broken provider order poisons a ledger within one scan cycle, not one month, so this is weekly rather than monthly. |
| `tests/test_genome_price_integrity.py` | 8 offline tests pinning the interval inference and the verdict thresholds, including the 1h-vs-4h false positive and the stray-99-row case. |
| `tests/test_mega_mutation_kline_order.py` | 4 tests on the kline-ordering fix in `genome/mega_mutation_live_tracker.py`: newest-first provider payloads must convert to chronological order. |

> **Note:** All workflow-invoked scripts and downstream consumers are now listed above. The `push:` trigger was removed 2026-05-19; this table documents the dependency graph. Changes are picked up by the 3-hourly cron.
>
> **Audit status 2026-11-23:** all 59 paths in the table above were re-checked with `git ls-tree origin/main` and exist on main. Three entries an earlier brief flagged as missing (`.github/workflows/gha-quality-framework.yml`, `.github/workflows/audit-review-doc-lint.yml`, `docs/audit_review_2026-11-22/**`) are not present on main and are also not in this table — they were aspirational and never landed, so there is nothing to mark here, but do not assume they exist.

### Safety rules for updating paths

1. **NEVER use broad globs** like `audit_trail/**` or `audit_dashboard/**` — they match generated data files (`.json`, `index.html`) that the workflow commits, risking infinite loops (if the push trigger is ever re-enabled).
2. **NEVER remove the `[skip ci]`** from the workflow's own commit message — it's the primary infinite-loop protection.
3. **NEVER re-add the `push:` trigger** without re-reading the 2026-05-19 removal rationale above — the cancel-cascade problem was real and costly.
4. **When adding a new pipeline dependency**, add its path to the table above in the same PR, so the dependency graph stays documented.

## Make It Yours

This is a starting point. Add your own conventions, style, and rules as you figure out what works.
