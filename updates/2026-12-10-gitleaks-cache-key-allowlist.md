# Gitleaks flagged an actions/cache key, and `#gitleaks:allow` did not help

**Date:** 2026-12-10

## What happened

PR #1962 adds a pip wheel cache and its only failing check is `Secret Scan (M-043)`:

```
RuleID:  generic-api-key       Entropy: 3.703465
File:    .github/workflows/walk-forward-backtest.yml
Line:    50
```

Line 50 is `key: pip-walk-forward-py311-v1` — an `actions/cache` key, not a credential.
The `generic-api-key` rule matches the `key: <high-entropy value>` shape.

## My first recommendation was wrong

I suggested appending an inline `#gitleaks:allow` to that line. The owner applied it, and the
next run (48529663044) still failed on the same line. Under this setup — gitleaks **8.24.3**
scanning a commit range via `git log -p` — the inline comment does not suppress the finding.

Recording that plainly: the advice cost a round trip.

## What actually works

`.gitleaks.toml` already solves this class with a **scoped, whole-line** allowlist (it does so
for `${{ secrets.* }}` expressions, whose captured value is likewise not the secret). Adding the
same shape for cache keys:

```toml
[[allowlists]]
description = "GitHub Actions pip wheel cache keys (actions/cache key:)"
regexTarget = "line"
regexes = [
  '''^\s*key:\s*pip-[\w.-]*$''',
]
```

Deliberately narrow: only a `key:` line whose value starts with `pip-`.

## Why not a path exclusion

The config's own header records that `.github/workflows/` used to be path-excluded, and that a
live FreeCrypto + Finnhub key pair sat there undetected for **199 days**. Re-broadening paths
would recreate that hole. A two-token pattern does not.

## Verification

TOML parses (`tomllib`), 5 allowlist entries, and the regex was exercised directly:

| line | matches |
|------|---------|
| `key: pip-walk-forward-py311-v1` | **yes** |
| `path: ~/.cache/pip` | no |
| `key: sk-live-abc123` (synthetic) | no |

The real test is the next `Secret Scan` run on a PR that carries the cache key; #1962's check
gets re-run after this merges, since `pull_request` workflows evaluate the merge ref (base main
+ PR head), so main's config applies without touching the contributor's branch.

## Second attempt, also wrong (recorded so it is not repeated)

Adding the allowlist with `regexTarget = "line"` and `^\s*key:\s*pip-[\w.-]*$` **also failed**
— the proof PR (run 48530985915) still reported `generic-api-key` on that line. The scanned unit
here comes from `git log -p`, so anchoring on the whole line is unreliable.

## What was shipped, finally

Target the **secret** (the default `RegexTarget`), which cannot depend on how the line is framed:

```toml
[[allowlists]]
description = "GitHub Actions pip wheel cache keys (captured value, not a credential)"
regexes = [
  '''^pip-[a-z0-9][a-z0-9.-]*$''',
]
```

## Third attempt — and the real discovery

A secret-target allowlist with an unanchored `pip-[a-z0-9][a-z0-9.-]*` also failed, and so did an
allowlist containing the **exact literal** `pip-walk-forward-py311-v1`:

| attempt | result |
|---------|--------|
| inline `#gitleaks:allow` on the line | FAILURE (run 48529663044) |
| `regexTarget = "line"`, `^\s*key:\s*pip-[\w.-]*$` | FAILURE (run 48530985915) |
| secret-target, unanchored `pip-[a-z0-9][a-z0-9.-]*` | FAILURE (run 48533337766) |
| secret-target, exact literal | FAILURE (run 48534272128) |

Entropy confirms the captured secret *is* exactly `pip-walk-forward-py311-v1` (Shannon 3.703465,
matching gitleaks' reported entropy to six decimals), so "the regex is wrong" is ruled out.

Conclusion: in this setup (gitleaks **8.24.3**, `[extend] useDefault = true`, scanning a commit
range via `git log -p`) the top-level `[[allowlists]]` entries do **not** suppress findings from
the extended default ruleset. That matters beyond this PR: the file's "Repo-wide safe patterns"
entries may be inert too, i.e. the repo may believe it has suppressions it does not have.

**Therefore this PR reverts the two entries I added (#1986, #1988).** They do not work, and dead
config that looks like protection is worse than no config. The open question is filed separately.

## Rule-level replacement for #1993 (2026-12-10)

The replacement config extends the default rules and attaches `[[rules.allowlists]]`
to `id = "generic-api-key"`. Each expression is anchored to one exact captured
non-secret: `pip-walk-forward-py311-v1`,
`pip-ml-battleground-torch-cpu-py312-v1`, or `cryptoscan2026`.
The first is the #1993 reproduction; the second has the existing #1759 scan
evidence; the third is the previously documented public query selector.

The former top-level placeholder, path, template-line, and cache-prefix
allowlists are not migrated. Activating those broad exemptions would widen the
scan's blind spots. New findings require individual triage, not a path bypass.
The default rule's detection regex and every other default rule remain inherited.

No local Gitleaks run was performed for this change, as requested. The PR's
Secret Scan is the runtime validation; until it completes successfully this
replacement is not claimed to be proven effective. The historical failed
attempts above are retained as evidence, not current configuration advice.

## Follow-up from PR #2028 diff scan (2026-12-10)

Run 48553170926 reported `generic-api-key` at this note's line 57. The captured value is an explicitly synthetic example, not a credential. Added an exact, anchored `regexTarget = "secret"` rule-level allowlist for that value; no detection regex or path exclusion was broadened.
