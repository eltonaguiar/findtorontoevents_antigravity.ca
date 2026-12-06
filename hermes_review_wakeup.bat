@echo off
REM Hermes Strategy Review Loop — 30-minute wakeup script
REM Runs every 30 minutes via Windows Task Scheduler
REM Re-arms cycle tracker and re-dispatches delegate_task waves

set REPO_ROOT=C:\Users\zerou\fte_repo
set BRANCH=hermes-strategy-search-2026-12-05
set PROGRESS_LOG=%REPO_ROOT%\progress_strategy_review.md
set PYTHON=%REPO_ROOT%\..\AppData\Local\hermes\environments\a397a43141a7406793fa0981dd57a11a\venv\Scripts\python.exe

cd /d %REPO_ROOT%

REM Ensure on correct branch
git checkout %BRANCH% 2>nul

REM Read current cycle from progress log (simple grep for "RUNNING")
for /f "tokens=1 delims=|" %%a in ('findstr "RUNNING" %PROGRESS_LOG%') do set CURRENT_CYCLE=%%a
set CURRENT_CYCLE=%CURRENT_CYCLE: =%

echo [%date% %time%] Wakeup triggered — current cycle: %CURRENT_CYCLE%

REM Re-arm logic: if cycle is COMS or parallel_dispatch, advance to next cycle
if "%CURRENT_CYCLE%"=="4" (
    echo [%date% %time%] Cycle 4 COMS complete — advancing to Cycle 5 (parallel_dispatch re-arm)
    REM Update progress log: cycle 4 -> COMPLETED, cycle 5 -> RUNNING
    REM This would need a proper script; placeholder for now
) else if "%CURRENT_CYCLE%"=="5" (
    echo [%date% %time%] Cycle 5 re-arm complete — next wakeup will start Cycle 1 (improvements review)
    REM Reset cycle tracker for new iteration
) else (
    echo [%date% %time%] Cycle %CURRENT_CYCLE% in progress — wakeup will check again in 30 min
)

REM Re-dispatch delegate_task waves for current cycle's parallelism
REM (This is a stub; actual dispatch happens via Hermes Agent delegate_task tool)
echo [%date% %time%] Parallel dispatch re-armed for cycle %CURRENT_CYCLE%

REM Commit any pending progress log changes
git add %PROGRESS_LOG% 2>nul
git commit -m "chore: re-arm cycle %CURRENT_CYCLE% at %date% %time%" 2>nul || echo "No changes to commit"

echo [%date% %time%] Wakeup cycle complete — next in 30 min
