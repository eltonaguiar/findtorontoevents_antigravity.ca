# Accepted risk: npm alerts with no fixed version

Date: 2026-12-12
Owner: repo maintainer
Review date: 2027-03-12

## What the risk is

The root `package-lock.json` still reports 10 high npm alerts after
`npm audit fix --package-lock-only` cut the count from 19 to 10 (PR #2203).

Two of them are `extract-zip` (GHSA-7pqw-9j4j-h8q3, GHSA-jmr9-qjv8-65gv).
`extract-zip` has no patched release at any version. It arrives transitively
through `puppeteer`, which this repo uses to render pages for screenshots.

The other eight are transitive packages with no non-breaking upgrade:
`js-yaml`, `basic-ftp`, `ip-address`, `opentelemetry-api`, `esbuild` and others.

## Why it cannot be fixed now

`npm audit fix --force` is the only remaining automatic path. It would replace
`puppeteer` with a version that breaks the screenshot pipeline. We chose a
broken build over a broken install.

## Who is exposed

The repo is public, so anyone who installs the dev dependencies pulls them in.
Exposure is limited to a machine that runs `puppeteer` against archives or pages
from an untrusted source. The trading and audit pipelines do not call
`extract-zip` at all; only the screenshot tooling does.

## Existing mitigations

- `puppeteer` is pinned, so the dependency tree cannot drift on its own.
- No workflow passes untrusted archives to `extract-zip`.
- CI installs with `npm ci`, so a lockfile change cannot slip in silently.

## What forces a real fix

- A patched `extract-zip` is published.
- A `puppeteer` release drops `extract-zip` or the affected package.
- Any workflow starts processing untrusted archives through the screenshot path.
- Any of these alerts becomes critical.

## How this was checked

`npm audit --json` before and after the lockfile refresh, in a scratch copy at
`C:/Users/zerou/diag/npmfix`. `npm ci --dry-run` resolves with no errors.
