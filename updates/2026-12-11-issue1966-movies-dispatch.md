# Issue #1966 — Fail loud when dispatching a disabled workflow (movies)

## Root cause

`refresh-top-movies.yml` ("Refresh Top Movies Data") is **active** (workflow id 282045563) and is NOT the disabled target.

Its job `refresh` contains a step **"Trigger MovieShows deploy"** that runs:

```yaml
gh workflow run deploy-movieshows-all.yml
```

That step had `continue-on-error: true`, so any failure was swallowed.

The actual disabled target is `deploy-movieshows-all.yml` ("Deploy MOVIESHOWS2 + MOVIESHOWS3 (All 3 Domains)"), which is **`disabled_manually`** (workflow id 283086398). Dispatching a `workflow_dispatch` against a disabled workflow returns **HTTP 422: Cannot trigger a 'workflow_dispatch' on a disabled workflow**. Because of `continue-on-error: true`, that 422 failed **silently** — the operator never knew the MovieShows deploy was never triggered.

The other MovieShows deploy targets (`deploy-movieshows2`, `deploy-movieshows3-hotfix`) are also `disabled_manually`, so there is no enabled target to repoint to. The dispatch call itself is therefore kept (it works if `deploy-movieshows-all` is ever re-enabled), but it can no longer fail silently.

## What changed

File: `.github/workflows/refresh-top-movies.yml`

Removed `continue-on-error: true` from the "Trigger MovieShows deploy" step and wrapped the `gh workflow run` call so a non-success (including the 422) is reported loud:

```yaml
      - name: Trigger MovieShows deploy
        if: steps.changes.outputs.changed == 'true'
        run: |
          if ! output=$(gh workflow run deploy-movieshows-all.yml 2>&1); then
            echo "::error::dispatch of deploy-movieshows-all.yml failed (target workflow may be disabled): $output"
            exit 1
          fi
          echo "$output"
        env:
          GH_TOKEN: ${{ github.token }}
```

Now a disabled-target dispatch produces a `::error::` annotation and a non-zero exit (red job run) instead of being masked.

## Verification

- Confirmed via `gh api` that `refresh-top-movies.yml` state = `active` and `deploy-movieshows-all.yml` state = `disabled_manually`.
- Confirmed no other tracked workflow/script dispatches `refresh-top-movies.yml` by name, id (282045563), or `/dispatches`.
- Only `.github/workflows/refresh-top-movies.yml` was edited; no secrets touched, no unrelated workflows changed.
- YAML is structurally unchanged apart from the one `run:` block (same indentation, same `if:`/`env:`).

## References

- Issue #1966 defect class 4 (in GHA audit 2026-12-09): "refresh-top-movies: HTTP 422: Cannot trigger a 'workflow_dispatch' on a disabled workflow (dispatch silently fails). Repoint/re-enable + fail loud."
- `.github/workflows/refresh-top-movies.yml`
- `.github/workflows/deploy-movieshows-all.yml`
