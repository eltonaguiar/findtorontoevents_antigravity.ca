# npm lockfile refresh (audit fix)

## What was wrong

`npm audit` on the root lockfile reported 19 vulnerabilities: 3 critical, 13 high,
3 moderate. Dependabot raises 14 of them as alerts on `package-lock.json`
(ip-address, js-yaml, extract-zip, basic-ftp, and others).

## What changed

`package-lock.json` only. It was regenerated with `npm audit fix --package-lock-only`
in a scratch copy (`C:/Users/zerou/diag/npmfix`), never in the working tree.

Result: 19 -> 10 vulnerabilities. Critical 3 -> 0, moderate 3 -> 0, high 13 -> 10.

## How it was checked

- `npm audit --json` before and after, in the scratch copy.
- `npm ci --dry-run` in the scratch copy: resolves with no errors.
- The 463-line diff is a puppeteer/chromium-bidi resolution bump that pulls
  `@puppeteer/browsers` and `bare-*` packages.
- CI runs `npm ci` (`.github/workflows/ci.yml`), so the install is proven there.

## Risk

The 10 high alerts that remain have no non-breaking fix. `npm audit fix --force`
would break puppeteer, so it was not used. Those need a manual path or an
accepted-risk note.

## Not done

No package.json change. No overrides. No `--force`.
