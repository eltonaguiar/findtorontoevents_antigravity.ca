# Port review: findtorontoevents.ca → findtorontoevents_antigravity.ca

This directory documents a systematic evaluation of the production website repo
`eltonaguiar/findtorontoevents.ca` (source) for components that are genuinely
useful and **not already present** in this flagship monorepo (target).

## Outcome

**Nothing qualified for porting.** Every production-grade candidate component in
the source repo has a functioning equivalent already present in this monorepo
(some byte-identical). Per the task rules, only this provenance/evaluation doc
is landed. See `EVALUATION.md` for per-candidate verdicts and evidence.

## Method

1. Shallow-cloned both repos at HEAD (`--depth 1`).
2. Inventoried the source repo: 43 GitHub Actions workflows, `scripts/`
   quant library, per-asset-class PHP apps (`findstocks`, `findmutualfunds`,
   `findforex2`, `findcryptopairs`, `findstocks_global`, `findstocks2_global`),
   `favcreators/` accountability PHP app, and static site code.
3. Grepped the target for equivalents per candidate (keywords: mutualfund,
   goal, followup, accountability, notification, email, sms, portfolio,
   forward_test, scraper, navigation).
4. Compared actual files where overlap was suspected (`diff -q`).

## Scope notes

- Static site assets (HTML/JS/images/`_next` bundles, blog pages, SQL dumps,
  screenshots) are deployment artifacts of the website itself and are out of
  scope for this quant/events monorepo.
- Server-side PHP endpoints that are referenced by workflows but are **not
  committed to either repo's source tree** (e.g. `/fc/api/send_event_notifications.php`)
  cannot be ported as code; only their trigger workflows exist in the source
  repo, and the corresponding capability is already covered in the target.
