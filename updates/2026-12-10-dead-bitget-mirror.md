# open-api.bitget.com is NXDOMAIN - same pattern as the OKX mirror

**Date:** 2026-12-10 - follow-up to #1949 / the host sweep in #1950

## Evidence

```
api.bitget.com            -> 104.18.14.166
capi.bitget.com           -> 104.18.23.63
open-api.bitget.com       -> DEAD (gaierror)
```

`copy_trader_intel/bitget_scraper.py` listed it third in `BITGET_API_MIRRORS`, so every primary and
secondary failure paid a DNS + connect attempt against a host that cannot answer.

## Change

Removed `open-api.bitget.com` from the failover list, with the reason and date inline, and corrected the
module docstring that advertised "3+ mirrors". `py_compile` clean.

## Not changed

`data.cftc.gov` shows up in `tools/cot_fetcher_socrata.py` only inside a docstring (where to request a
token); the fetcher's actual requests go to `publicreporting.cftc.gov`, which resolves. No code path
depends on the dead host.
