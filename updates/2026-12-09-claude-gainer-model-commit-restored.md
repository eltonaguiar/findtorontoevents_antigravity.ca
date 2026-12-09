# Fix: claude-gainer model commit was silently ignored - 2026-12-09

## What was broken

`claude-gainer-tracker` run **48300841128** failed in the guard step:

```
##[error]Scanner was a NO-OP (reason=no_models); no predictions were produced
##[error]Process completed with exit code 1.
```

The scanner guards on `claude_gainer_ml/models/*.joblib`. `origin/main` has only
`improvement_log.json` and `training_meta.json` in that directory - no model files.

Root cause chain:

1. `.gitignore:387` contains `claude_gainer_ml/models/*.joblib`.
2. The commit step did
   `git add ... claude_rf.joblib claude_xgb.joblib claude_scaler.joblib 2>/dev/null || true`.
   Git refuses to add ignored paths, and both the message and the exit code were discarded.
3. So the weekly retrain wrote models that were never committed.
4. The next scan found no models, recorded `scanner_ran=false reason=no_models`, and the
   guard correctly failed the run.

This is the same class as `updates/2026-11-25-gitignore-sweep-model-commit-fix.md`: that fix
removed this ignore rule, but a later gitignore sweep added it back.

## What changed

- `.gitignore`: after the `*.joblib` rule, re-track the three files this pipeline commits
  (`claude_rf`, `claude_xgb`, `claude_scaler`). Other model dirs stay ignored.
- `.github/workflows/claude-gainer-tracker.yml`: replace the masked one-liner with an
  explicit loop that force-adds each model only if it exists. A future ignore cannot be
  silent again.

## How to verify

Next weekly retrain (or a manual `retrain` dispatch) must show the models committed, and the
following scan must report `scanner_ran=true` with predictions. Until that run exists this is
a proposed fix, not a verified one.
