# GHA E2E vet ledger — 2026-12-04 (partial)

Tracking surface: [#1389](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/issues/1389).

## Shard status

| Shard | Status | Report |
|---|---|---|
| worldclass / drift / ML | done | `reports/gha_e2e_vet_worldclass_drift_ml_2026-12-04.md` |
| Winner Pattern | done + fix | `reports/gha_e2e_vet_winner_pattern_2026-12-04.md` → #1426 |
| FTP / aiofiles / meme | done + fixes | `reports/gha_e2e_vet_ftp_aiofiles_meme_2026-12-04.md` → #1416/#1417/#1419 |
| alpha + enhanced-ml soft-green | done + fix | `reports/gha_e2e_vet_alpha_ml_softgreen_2026-12-04.md` → #1420 |
| green-prior-red C | done (0 Fix PRs) | `reports/gha_e2e_vet_green_prior_red_C_2026-12-04.md` → #1431 |
| green-prior-red A / B | in flight or pending | — |
| census A–M / N–Z | **aborted** (intentional stop) | — |
| live-reds / cron / ops samples | in flight or pending | — |

## Open merge queue (clean re-lands)

| PR | Replaces | Topic |
|---|---|---|
| #1424 | #1404 | digest live-failure filter |
| #1427 | #1410 | crypto-intraday-sim safe_commit_push |
| #1428 | #1407 | ai-portfolios atexit + hard-fail |
| #1429 | #1405 | Index Creator empty-body |
| #1430 | #1422 | Rise of the Claw silent-mask |

## Operator actions (not code)

- Discord `MANAGE_MESSAGES` for clear-channel (#1411 merged)
- Rotate `FTP_*_TDOTEVENT` (Genome 530)

## Notes

- Prefer `gh run view --log` for digests (#1397); REST ZIP self-blinds.
- PARSED_ARTIFACT_COUNT pin 386→387 caused several CI reds; clean re-lands include the bump.
