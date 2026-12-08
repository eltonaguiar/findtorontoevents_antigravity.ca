# The heaviest "delistings" were symbol collisions, not delistings

**Date:** 2026-12-08
**Scope:** `tools/index_constituents.py`, `data/index_constituents/tiingo_aliases.json` (new),
`tests/test_index_constituents.py`. Paper only — no live orders, no capital.

## What was broken

`reports/forward/keyed_fill_blocks.md` ranked the unpriced names by how many
member-months each one costs the PIT test. The top of that list read:

| rank | ticker | unpriced member-months |
|---|---|---|
| 1 | BK | 364 |
| 2 | MMC | 360 |
| 4 | K | 359 (priced) |
| 8 | CMA | 341 (priced) |
| 9 | GPS | 313 |
| 14 | TMK | 283 |

`BK`, `MMC` and `GPS` were in the manifest as `status: FAILED`, reason
`no bars served for this symbol`. In this pipeline a `FAILED` record reads as
*the vendor has no history for this company*, i.e. a delisting verdict. All four
companies above are still trading or were still trading as index members under a
successor line, so the verdict was wrong.

## Root cause

Tiingo resolves a bare ticker against a **global symbol namespace** and does not
disambiguate by exchange on the daily endpoint. A US ticker that was later
reassigned abroad silently resolves to the foreign listing:

| asked | what Tiingo resolved it to | exchange | bars in the membership window |
|---|---|---|---|
| `BK` | Canadian Banc Corp – Class A | TSX | none (that listing starts 2026-06-04) |
| `MMC` | MITRE MINING CORPORATION LTD | ASX | none |
| `GPS` | GPS ALLIANCE HOLDINGS LTD | ASX | none |
| `TMK` | TAMASKA OIL AND GAS LTD | ASX | none |

The API answers `200` with a CSV **header and no rows** (or a literal `[]`), which
`_tiingo_rows` correctly parses as "no rows" — the parse was never wrong. What was
missing is the knowledge that the *symbol it asked* is not the dataset's company.

## What changed

1. **`data/index_constituents/tiingo_aliases.json`** (new) names the vendor symbol
   for each colliding member, with the collision evidence and the verification
   window recorded per row: `BK → BNY`, `MMC → MRSH`, `GPS → GAP`, `TMK → GL`.
2. **`load_tiingo_aliases()`** reads the table; **`fetch_one_keyed()`** now asks the
   alias instead of the colliding symbol, records `mapped_to` and `alias: true` on
   success, and does not attempt the rename fallback when an alias already named the
   surviving line (the retry budget must not be spent re-asking the same URL).
3. **Alias is not a rename.** A rename says *the same listed line changed symbol on
   a date*, so it needs a cutoff. An alias says *the vendor files the same series
   under a different key*, so it needs no cutoff — only the membership-window clip
   every keyed fetch already applies. `GPS → GAP` is the case that makes this matter:
   the membership table labels the entity `GPS` through 2022-02-02, so a rename row
   dated 2016 would have discarded six eligible years that the `GAP` series covers
   (verified: rows in 1996-01, 2019-01 and through 2022-02-02).
4. **Two new tests**: `test_alias_is_asked_instead_of_the_colliding_symbol` (the
   colliding symbol is never requested, the alias is, series filed under the
   historical ticker) and `test_shipped_alias_table_is_well_formed` (no self-maps,
   no overlap with same-entity renames — two mechanisms citing one ticker means one
   of them has the wrong cutoff semantics).

### Deliberately NOT aliased

- **`RTN → RTX`**: `RTX` bars before 2020-04-03 belong to **United Technologies**,
  not Raytheon. Aliasing would import UTC's series as Raytheon's for two decades.
  The correct fix, if any, is a cutoff at the merger — not an alias.
- **`CA → CA`**: bare `CA` now resolves to an *Xtrackers California municipal bond
  ETF* starting 2023-12-14. CA Inc was acquired by Broadcom for cash; the ETF is a
  different instrument. The membership window ends 2018-11-06, so the clip already
  keeps the ETF out — but it is not a mapping.
- **`CBS`**: the vendor has no listing under the symbol. CBS Corporation is the legal
  predecessor of ViacomCBS (`PARA`), so the successor line exists, but `VIAB`/`VIA` →
  `PARA` rows already treat that conversion as same-entity and adding a third row is
  a judgment call, not a verification. Left unpriced and flagged.

## A second, separate mislabel: stale pre-keyed FAILED rows

`TWX`, `TGNA`, `STJ`, `TIF` carry `reason: no rows (likely delisted)` and **no
`source` field** — they were written by the old yfinance fetcher on 2026-12-07. Their
Tiingo metadata shows the right company with an exchange, and their series cover the
membership windows (e.g. `TWX` NYSE 1992-03-19 → 2018-06-15). These are **fetch
failures from a retired source**, not delistings. They stay in the ranked queue
(`status != OK`) and will be priced when quota allows; nothing in the code needed to
change for them.

## Verification

- `python3 -m pytest tests/test_index_constituents.py -q` → **17 passed**.
- Real fetches through the new path:

| ticker | via | rows | window |
|---|---|---|---|
| `BK` | `BNY` | 7,923 | 1994-11-28 → 2026-05-21 |
| `MMC` | `MRSH` | 7,835 | 1994-11-28 → 2026-01-14 |
| `GPS` | `GAP` | 6,845 | 1994-11-28 → 2022-02-02 |

- 1,037 member-months recovered from those three alone.
- `TMK`, `TWX`, `TGNA`, `STJ`, `TIF`, `CTXS` could not be fetched: the hourly
  allocation was exhausted (`STOP: keyed source out of hourly quota after 0/6`) and
  **no record was written**, so the manifest is unchanged rather than falsely
  re-verdicted.

## What this does and does not change

- It removes a false delisting verdict from the top of the coverage queue and makes
  the `FAILED` label mean what it says again.
- It does **not** change any coverage or verdict number in
  `reports/forward/keyed_fill_*.{json,md}` — those are regenerated from the manifest
  and are reported separately.
- The remaining `FAILED` population is still a mix of (a) real delistings the vendor
  confirms, (b) expired lines reachable only through a successor, and (c) stale
  source failures. (a) and (c) are now distinguishable by the presence of a `source`
  field, which is the check this document uses.
