# Remove committed credentials from public workflow files

**Date:** 2026-12-08
**Files:** `.github/workflows/torontoevent-deploy-live-monitor.yml`, `.github/workflows/db-password-leak-guard.yml`

## What was broken

This repository is public, so every literal in a workflow file is a published
credential. Two workflow files carried live secrets:

| File | Line(s) | Secret |
|---|---|---|
| `torontoevent-deploy-live-monitor.yml` | 65, 162 | FreeCrypto API key (literal, twice) |
| `torontoevent-deploy-live-monitor.yml` | 67, 164 | Finnhub API key (literal, twice) |
| `db-password-leak-guard.yml` | 3 (comment), 59 | nine legacy DB passwords `<service>1234560`, incl. the stocks password |

The deploy workflow wrote those literals straight into `db_config.php` and
FTP-published it to the public web root of `torontoevent.net` and `findtorontoevents.ca`,
so the same values are also served from the live sites.

Worse, `db-password-leak-guard.yml` exists specifically to stop new hardcoded DB
passwords from entering the repo — and it was publishing the list it guards, and
echoing matched lines to the run log (line 70).

## What changed

**`torontoevent-deploy-live-monitor.yml`**

* Both keys now come from `secrets.FREECRYPTO_API_KEY` / `secrets.FINNHUB_API_KEY`
  and are substituted into the generated PHP as `'{freecrypto_key}'` / `'{finnhub_key}'`.
* A missing secret writes a blank value and emits `::warning::`, instead of embedding a
  credential. This matches the committed `live-monitor/api/db_config.php`, which already
  reads `_lm_cred('FREECRYPTO_API_KEY', '')` with an empty default — a blank key has
  always meant "source disabled", so nothing new breaks.

**`db-password-leak-guard.yml`**

* The password list is built at run time from `secrets.DB_PASSWORDS_JSON` (the same map
  the writers read) via `python3 -c`, escaped into an alternation.
* If the secret is unavailable (fork PR, or not set) the guard falls back to
  `[A-Za-z_][A-Za-z0-9_]*1234560`, which catches the whole family by its shared weak
  suffix without republishing each credential.
* Matched lines are redacted before being echoed to the log.
* The header comment no longer names a password.

## Verification

```
python -c "import yaml; [yaml.safe_load(open(f)) for f in (...)]"     # both parse
bash -n <extracted guard run block>                                   # syntax OK
python check_heredocs.py                                              # 3 embedded python blocks compile
Select-String -Path .github/workflows/*.yml -Pattern "qb8ddikg|cvstlkhr|stocks1234560"   # 0 hits
```

Only the generic weak-suffix pattern remains, which is not a credential.

## Owner action required — rotation

Removing the literals stops *further* disclosure; it does not un-publish what already
leaked (public git history, and the live `db_config.php`). Both keys and all nine DB
passwords must be treated as compromised:

1. Rotate the FreeCrypto and Finnhub API keys; add `FREECRYPTO_API_KEY` to repository
   secrets (the Finnhub secret already exists — 7 workflows use it).
2. Rotate the nine legacy DB passwords and update `DB_PASSWORDS_JSON` + the MySQL users.
3. Purge the generated `db_config.php` from the live web roots and redeploy so the old
   values stop being served.
4. Optional: scrub the values from git history (`git filter-repo`) once rotation is done —
   history rewriting is not done here because it rewrites the whole repo.

---

## Follow-up: why the leak survived 199 days — the scanner was blind to it

A peer (hermes, 21:50Z) confirmed the leak on `origin/main` and found the mechanism:
`.gitleaks.toml` excluded the **entire workflow tree** from secret scanning:

```toml
  # Workflow YAML files contain shell commands (git add, echo, etc.) that
  # trigger false-positive generic-api-key detections on command syntax
  '''.github/workflows/.*\.yml''',
```

So the daily M-043 gitleaks job could never see any workflow file, and the keys sat
there since the 2026-05-23 history reset.

### What the false positives actually were (measured, gitleaks 8.30.1)

Scanning `.github/workflows` with the exclusion removed produced 44 findings:

| Class | Count | What it is |
|---|---|---|
| `${{ secrets.X || 'fallback' }}` | 40 | fallbacks are a DB **name** (`ejaguiar1_stocks`), a DB **user**, and an FTP **host** — not credentials |
| the two leaked API keys | 4 | real (scrubbed in this PR) |
| `key=cryptoscan2026` in a URL | 2 | public endpoint magic string, no privilege |

The existing allowlist regex matched only the **bare** `${{ secrets.X }}` form, so every
*defaulted* reference fired. The allowlist also matches the captured **secret**, not the
line, which is why the template expression itself was invisible to it.

### Fix

`.gitleaks.toml` is restructured into scoped `[[allowlists]]` blocks:

1. **GitHub Actions secret expressions** — `regexTarget = "line"`, matching
   `${{ secrets.X }}` *and* `${{ secrets.X || 'fallback' }}`. Scoped to this one
   pattern on purpose: applying line-targeting to the existing
   `PLACEHOLDER|DUMMY|FAKE|EXAMPLE` rule suppressed **98 unrelated findings** (fixture
   hashes in `ideas/bestiejob/prototypes/*.jsonl`) in a control run, so that rule keeps
   its original secret-targeted semantics.
2. **Repo-wide safe patterns** — unchanged behaviour, plus one exact-value entry for
   `cryptoscan2026` with a TODO to replace it with a rotated server-side token.
3. **Path allowlist** — identical to before **minus the workflow-tree exclusion**.

### Verification (measured, not asserted)

```
# config only, keys still in place: 369 findings = the previous 365 + the 4 real
# ones, 0 previously-reported findings lost
gitleaks detect --no-git --source . --config <new .gitleaks.toml>

# after this PR's scrub, the workflow tree is clean:
gitleaks detect --no-git --source .github/workflows --config .gitleaks.toml
-> no leaks found
```

The delta proves the change is scoped: nothing that was reported before disappears, and
the only additions are the real keys this PR removes.
