## Fix: rsi5070 forward-snapshot step ran '-'/None as commands (2026-12-09)

### What was broken
Run 48254807528, step "Run rsi5070 forward tracker": log showed
`...sh: line 3: -: command not found` and `...sh: line 3: None: command not found`.
The `python -c "..."` block is wrapped in DOUBLE quotes; a comment inside it used
backticks: `# the `'-'`/`None` convention ...`. Bash performs command substitution on
backticks inside double-quoted strings, so it tried to execute `'-'` and `None` as
commands. The real python still ran, so the run concluded success (false-success noise).

### Change
Replaced the backticked tokens with plain quotes: `# the '-'/None convention ...`.
One-line, comment-only change; no logic touched.

### Verification
Re-run the workflow (or workflow_dispatch); the `line 3: -: command not found` lines should be gone.
