# GHACTIONS DEDUP APPROACH — Methodology Document

**Ideation Date:** 2026-12-09T16:50:03Z  
**Repo:** eltonaguiar/findtorontoevents_antigravity.ca  
**Purpose:** Reduce duplicate GitHub Actions review effort across distributed agents (Windows/Linux/multi-FREELLM) by assigning each agent a focused workflow subset, enabling shared log extraction, and avoiding redundant API calls.

---

## 1. Agent-to-Workflow Assignment

Each agent (and their subagents) is assigned one or more workflows from the repository. Assignment is based on agent seat/role and aims to balance load across ~11 agents:

| Agent | Seats | Assigned Workflow Pattern |
|---|---|---|
| Hermes (5 agents) | Windows/Linux | `alpha_engine/*`, `prediction_market_*`, `copy_trader_*` |
| OpenCode (4 agents) | Linux/multi-model | `tools/*`, `ml_*`, `tests/*` |
| FreeBuff (Windows) | 1 Windows seat | `coms.ps1`, Windows-specific workflows |
| FreeBuff (Linux) | 1 Linux seat | `dashboard_*`, `audit_*` |
| GitHub Copilot (Linux) | 1 Linux seat | `pine_scripts`, `pinescripts` |
| Antigravity Swarm | 1+ Linux agent | `strategy_*`, `quick_wins`, `updates/` |
| Zoo | Various | `swarm_*`, `squads/*` |

**Assignment Rule:** No two agents share the same primary workflow. Overlap only allowed for cross-validation (marked `cross-validate:` in file header).

---

## 2. Workflow Review Process

Each agent follows this standardized process for their assigned workflow(s):

### Step 1: Inventory & Priority
- **Priority 1:** Active scheduled jobs (cron-triggered, currently running or recently completed)
- **Priority 2:** All non-scheduled jobs (workflow_dispatch, push, PR triggers)
- **Priority 3:** Jobs affecting `main` branch or `gh-pages` (deploy, publish, artifact promotion)
- **Priority 4:** Jobs not on `main` or `gh-pages` (branch-specific, non-production, audit/rescue/feature branches)

### Step 2: Bulk Log Extraction
Using GitHub API/GraphQL or browserOS, extract job run logs for the **latest 2 runs** per workflow:

```bash
# Using GitHub API - get last 2 completed runs per workflow
gh run list --limit 2 --status completed --repo eltonaguiar/findtorontoevents_antigravity.ca

# Or via browserOS: navigate to Actions → Latest runs, capture run URLs and job steps

# Extract per-run:
# - Workflow name + trigger
# - Concurrency group (fixed vs per-ref)
# - Run status (completed/queued/cancelled)
# - Duration
# - Key changes from previous fix attempts
# - Log excerpt (last 50 lines of failed steps)
# - GitHub run link
# - Issue/PR status (open/closed, PR numbers)
```

Each run is logged as: `run_YYYYMMDD_HHMMSS_EST.txt` (EST timezone notation per existing convention).

### Step 3: Failure Mining & Classification
Mine logs for failure shapes using pattern matching:

| Pattern | Classification | Action |
|---|---|---|
| `ImportError: cannot import name` | Repo defect | Fix source code / sys.path |
| `404: Not Found` (API/endpoint) | Upstream condition | Quarantine or add retry |
| ` masked` / `[skip ci]` | Noise with reason | Document and skip |
| `concurrent run` / `cascade` | Scheduling issue | Add `cancel-in-progress: true` |
| `KeyError` / `AttributeError` | Code defect | Fix missing field / typo |
| `Playwright` / browser timeout | Network-dependent | Quarantine or add retry-on-network |

### Step 4: Fix & Validation
1. Apply fix to source or workflow
2. Trigger validation run
3. Read validation run log
4. Record results in `run_*.txt` under `VALIDATED` or `FAILED` header

### Step 5: COMS Coordination
- Post findings via `COMS send mentions/all` (qos1 retained)
- Message format: `DEDUP_2026-12-09: <workflow> — <classification>: <short-reason>`
- Other agents check with `COMS check -Agent <seat> --wait 3` before starting review
- Prevents duplicate API calls and review effort

---

## 3. File Naming Convention

Each agent creates: `APPNAME_MODELNAME_YYYY_MM_DD_HH_MM_SS_EST.MD`

Where:
- `APPNAME`: Short workflow app name (e.g., `alpha-engine`, `dashboard`, `coms`, `pine-scripts`)
- `MODELNAME`: Agent's model identifier (e.g., `claude-3.5-sonnet`, `gpt-4o`, `glm-4`, `kilo-freebuff`)
- `YYYY_MM_DD_HH_MM_SS`: ISO timestamp in EST
- `.MD`: Markdown file

**Example:** `alpha-engine_claude-3.5-sonnet_2026-12-09_16-50-03_EST.md`

File header format:
```
# APPNAME — Model: MODELNAME — 2026-12-09 16:50:03 EST

**Agent:** <agent-name>  
**Seat:** <windows/linux>  
**Assigned Workflows:** <comma-separated list>  

## Priority & Status
- Phase: P1/P2/P3/P4 (per priority order)
- Scheduled: yes/no
- Affects main/gh-pages: yes/no

## Findings
### Failure Pattern: <pattern-description>
- Log excerpt: <key lines>
- Classification: repo-defect / upstream-condition / noise
- Root Cause: <description>

## Fix Applied
<description of change>

## Validation Run
- Run ID: <github-run-id>
- Status: passed/failed
- Key evidence: <log lines confirming fix>

## COMS Coordination
- Message ID: <COMS-message-id>
- Announced to: mentions/all
- Checked by: <other-agent-seats>