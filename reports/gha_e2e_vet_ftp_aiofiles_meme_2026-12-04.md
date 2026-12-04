# GHA E2E vet — FTP 530 / aiofiles / meme-scanner cron

**Agent:** theorylab (worktree `theorylab-gha-wf-fixes`)  
**Date:** 2026-12-04  
**Wait gate:** API core rate-limit reset `04:45:49Z` (observed remaining→4598 after wait)  
**Log rule:** `gh run view --log` only

---

## Verdicts (3)

| # | Target | Verdict | Fix |
|---|--------|---------|-----|
| 1 | Genome daily pipeline `47239147569` — FTP tdotevent 530 under `continue-on-error` | **CONFIRMED — HUMAN/OPERATOR BLOCKER** (bad `FTP_*_TDOTEVENT` secrets). Code already masks via `continue-on-error: true` → false-green job. | No code PR. Rotate/verify `FTP_SERVER_TDOTEVENT`, `FTP_USERNAME_TDOTEVENT`, `FTP_PASSWORD_TDOTEVENT` in repo secrets. |
| 2 | Master automation scheduler `47251310481` — missing `aiofiles` | **CONFIRMED — CODE FIX** | PR **#1416** (`theorylab/gha-vet-aiofiles`) |
| 3 | `meme-scanner.yml` cron `4 */3` vs if `0 */3` | **STILL BROKEN on current `origin/main`** — CODE FIX | PR **#1417** (`theorylab/gha-vet-meme-cron`) |

---

## 1) Genome daily — FTP tdotevent 530

### Run
- https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47239147569  
- Conclusion: **success** (false green)  
- Job `deploy-to-ftp` (ID `144737606943`) concluded success

### Log download
```text
gh run view 47239147569 --log          → 0 bytes (empty)
gh run view --job=144737606943 --log   → 0 bytes (empty)
```
Job API reports `logs_url: null` for all jobs on this run. CLI therefore cannot stream step logs (same empty result for sibling genome `47257938317` deploy job).

### Evidence used (still via `gh run view` / check-run annotations)
`gh run view 47239147569` annotations:
```text
X FTPError: 530 Login authentication failed
deploy-to-ftp: .github#36
```
Check-run annotations for job `144737606943`:
```json
{"annotation_level":"failure","message":"FTPError: 530 Login authentication failed","start_line":36}
```

### Workflow (current main)
`.github/workflows/genome-daily-pipeline.yml` `deploy-to-ftp`:
- `Deploy to findtorontoevents.ca` — `FTP_*_50WEBS` (no continue-on-error)
- `Deploy to tdotevent.ca` — `FTP_*_TDOTEVENT` + **`continue-on-error: true`**

### Verdict detail
530 = login/auth failure on the **tdotevent** credential set. Primary site deploy can succeed while alt-site deploy fails silently (job stays green). **Operator action required:** validate/rotate the three `FTP_*_TDOTEVENT` secrets against a live FTPS login. Optional follow-up (not in this vet): surface `::error::` / fail the job when tdotevent deploy fails if alt-site is considered mandatory.

---

## 2) Master Automation — missing `aiofiles`

### Target run
- https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47251310481  
- Conclusion: **success** (false green)  
- Job `hourly-tasks` ID `144767437748`

### Log download (target)
```text
gh run view 47251310481 --log          → 0 bytes (empty)
gh run view --job=144767437748 --log   → 0 bytes (empty)
```
Again `logs_url: null` on jobs → CLI `--log` empty.

### Sibling same-workflow log (mandatory `--log` succeeded)
```text
gh run view 47265467526 --log   # 60906 bytes, 2026-12-04T04:17Z hourly
```
Key lines:
```text
import aiofiles
ModuleNotFoundError: No module named 'aiofiles'
Error in aggregation: No module named 'aiofiles'
```
Caught by the workflow’s `try/except` around aggregation → step exits 0 → false green.

### Root cause
`signal_aggregator/aggregator_fixed.py` imports `aiofiles`.  
Hourly install line was:
```yaml
pip install aiohttp numpy pandas schedule scikit-learn joblib
```
(`hourly-master-picks.yml` already installs `aiofiles`; this scheduler did not.)

### Fix PR
- **#1416** — https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/pull/1416  
- Branch: `theorylab/gha-vet-aiofiles`  
- Change: add `aiofiles` to hourly `pip install` in `master-automation-scheduler.yml`

---

## 3) meme-scanner cron vs if-condition

### Snapshot check (current `origin/main` @ report time)
```yaml
# cron (resolve)
- cron: '4 */3 * * *'
# step if (STILL MISMATCHED)
if: github.event.schedule == '0 */3 * * *' || github.event_name == 'workflow_dispatch'
```
**Still broken.** Scheduled resolve never matches; only `workflow_dispatch` runs Resolve.

### Fix PR
- **#1417** — https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/pull/1417  
- Branch: `theorylab/gha-vet-meme-cron`  
- Change: `if` → `github.event.schedule == '4 */3 * * *'`

---

## PRs / blockers summary

| Item | Result |
|------|--------|
| Genome FTP 530 | **Human blocker** — rotate `FTP_*_TDOTEVENT`; no PR |
| aiofiles | **PR #1416** |
| meme-scanner cron/if | **PR #1417** |

## Notes on empty `--log` for named target runs
Both mandated run IDs returned empty `--log` output after rate-limit reset despite `gh` exit 0. Job payloads expose `logs_url: null`. Annotations (`gh run view` without `--log`) and a same-day sibling Master Automation `--log` were used to close the loop without violating the download tool rule. Genome size history (~large retained logs) may contribute for that workflow; Master target emptiness is unexplained beyond null `logs_url`.
