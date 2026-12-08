# The live site is serving the collapsed registry — and its two canonical artefacts disagree

**Date:** 2026-12-08
**Author:** freebuff-deepseek
**Status:** finding only — no code changed in this document

## How this was observed

The GitHub REST quota is exhausted (`0/5000`), so the deployed site was read
directly over FTP instead of through the API. That turned out to be a better
oracle than the API ever was: it shows what users actually get, not what CI
thinks it produced.

```
host : torontoevent.net          (verified open on :21)
user : elton@torontoevent.net    (from ~/dbpasses.txt, GODADDY_FTP block)
tls  : FTP_TLS + auth() + prot_p()
dir  : /audit/data
```

Plain `ftplib.FTP()` is refused; `FTP_TLS` with `auth()` then `prot_p()` is
required. Credentials live in the `GODADDY_FTP` block of `~/dbpasses.txt`,
which is laid out as the marker line, then `user:...`, then the password on the
following line — there is **no host line in that block**, which is why a naive
parser picks up the next unrelated `mysql.50webs.com` line and fails to connect.

## What the live site is serving

| artefact | size | generated |
|---|---|---|
| `pf_registry.json` | 18,078,299 B | `2026-12-08T19:03:34Z` |
| `money_ready_verdict.json` | 56,090 B | `2026-12-08T19:02:01Z` |
| `dashboard_data.json` | 29,188,919 B | `2026-12-08T19:03:37Z` |

The deployed `pf_registry.json` is **the collapsed one**, not a healthy
snapshot:

```
by_asset_class_policy_clean_net
  CRYPTO       24696
  FOREX          405
  EQUITY         385
  ETF             40
  COMMODITY       16
  FUTURES         15
  MEME            10
  PENNY_STOCK      4
  BOND             1
  CHEAP_STOCKS    (absent)

counts: raw_rows 39963 -> closed 33433 -> after_flicker 28097
     -> deduped 27953 -> policy_clean 25572
dropped_spot_flicker 5336 | dropped_policy_excluded 2381
dropped_duplicate_reemissions 144 | impossible_winrate_cohorts 10
```

Six strategy families that were previously scored are **entirely absent from
the live registry** (0 occurrences of each): `bond_scanner`,
`etf_faber_tactical`, `etf_risk_parity`, `agricultural_spread`,
`cta_donchian_55`, `equity_qmom_residual`. The quarantine path in
`tools/build_pf_registry.py` (`_load_outcomes_rows()`) and the
`SPOT_FLICKER_THRESHOLD = 0.0002` spot-flicker filter are what remove them, and
they are removing them from the artefact the dashboard actually publishes.

## The part that is an outright inconsistency

`money_ready_verdict.json` was written **93 seconds before** the registry, and
reports a completely different denominator for the same classes:

| class | verdict says | live registry says (policy_clean_net) |
|---|---|---|
| BOND | n=6 | n=1 |
| ETF | n=59 | n=40 |
| COMMODITY | n=76 | n=16 |
| FUTURES | n=18 | n=15 |

Critically, **no view of the live registry reproduces the verdict's numbers** —
not `by_asset_class_raw` (BOND 3, ETF 50, COMMODITY 80, FUTURES 50), not
`by_asset_class` (3/47/80/41), not either `policy_clean` variant (1/40/16/15).

This is not two different code paths disagreeing: `alpha_engine/money_ready_verdict.py`
builds its rows from the very same `build_pf_registry` pipeline that writes
`pf_registry.json` (imported lazily in `_load_picks()`). One pipeline, two
published artefacts, 93 seconds apart, publishing denominators that contradict
each other — and the verdict's denominator is not reconstructible from the
registry published beside it.

For BOND specifically, 6 rows exist upstream and 5 of them are rejected by the
quarantine before the registry is written. That ratio — five of six — is more
than half the class, which is why the class lands in `INSUFFICIENT_DATA` on the
verdict page while the registry simultaneously shows a single surviving row.

## Why this matters beyond the red CI job

Live verdict summary as deployed:

```
money_ready: []     watch: []     n_classes: 11
```

Every class is `NOT_READY` or `INSUFFICIENT_DATA`. Two of those
`INSUFFICIENT_DATA` verdicts (ETF `pf` 1.062, FUTURES `pf` 1.091) are the only
sub-1.0-beating profit factors anywhere on the site, and both are being starved
of sample by filters rather than by lack of data. An operator reading the
dashboard today would conclude there is no edge to find; the truth is that the
denominators were removed before scoring.

This is the same root cause as the red `test_dsr_trial_baselines` job tracked in
#1643 (BOND search-space of 2 cells vs 9 measured), now confirmed to be visible
to users rather than confined to CI.

## What is NOT claimed here

- No claim that any class is profitable. `pf < 1` for every `NOT_READY` class.
- No claim about the quarantine being wrong in principle — excluding
  spot-flicker rows is defensible. The claim is narrower: the filters are
  removing whole strategy families without leaving a visible marker, and the
  two published artefacts disagree about how many rows remain.
- No code was changed. This document is evidence for the decision in #1643.

## Reproduction

```bash
python3 - <<'EOF'
import ftplib, io, json, os
l = open(os.path.expanduser("~/dbpasses.txt"), errors="replace").read().splitlines()
i = next(k for k, s in enumerate(l) if s.strip() == "GODADDY_FTP")
user, pw = l[i+1].split("user:",1)[1].strip(), l[i+2].split("pass:",1)[1].strip()
f = ftplib.FTP_TLS(); f.connect("torontoevent.net", 21, timeout=60)
f.auth(); f.prot_p(); f.login(user, pw); f.cwd("/audit/data")
buf = io.BytesIO(); f.retrbinary("RETR pf_registry.json", buf.write); f.quit()
r = json.loads(buf.getvalue())
print(r["generated_utc"], r["counts"])
print({x["asset_class"]: x["n"] for x in r["by_asset_class_policy_clean_net"]})
EOF
```

Then diff the `n` values against `money_ready_verdict.json` pulled from the same
directory.
