# What the yfinance-era FAILED records really are

Generated 2026-12-08T12:45:53+00:00 UTC · **263** records carry no `source` field, i.e. the verdict was issued before the keyed source was ever asked.

The stale set is not 'delisted names'. 0 are explained by a rename or an acquisition, 16 by a bankruptcy suffix, 5 are dotted class shares, 0 still appear as index members, and only 197 have no local explanation.

| bucket | records | what it means |
|---|---|---|
| `unexplained` | 197 | no local explanation - one keyed request decides |
| `long_dead` | 45 | left the index before 2000 |
| `bankrupt_or_liquidated` | 16 | vendor bankruptcy suffix; the series end is real |
| `class_share_form` | 5 | dotted class share; the vendor may index it under a dash |

## Largest blocks first

| ticker | member-months | bucket | membership | why |
|---|---|---|---|---|
| `JCP` | 215 | `unexplained` | 1996-01-02..2013-12-02 | no local signal; needs one keyed request (window 1996-01-02..2013-12-02) |
| `HNZ` | 209 | `unexplained` | 1996-01-02..2013-06-07 | no local signal; needs one keyed request (window 1996-01-02..2013-06-07) |
| `XL` | 204 | `unexplained` | 2001-09-04..2018-09-12 | no local signal; needs one keyed request (window 2001-09-04..2018-09-12) |
| `LLTC` | 203 | `unexplained` | 2000-04-03..2017-03-13 | no local signal; needs one keyed request (window 2000-04-03..2017-03-13) |
| `RRD` | 203 | `unexplained` | 1996-01-02..2012-12-12 | no local signal; needs one keyed request (window 1996-01-02..2012-12-12) |
| `MYL` | 199 | `unexplained` | 2004-04-23..2020-11-17 | no local signal; needs one keyed request (window 2004-04-23..2020-11-17) |
| `GR` | 198 | `unexplained` | 1996-01-02..2012-07-27 | no local signal; needs one keyed request (window 1996-01-02..2012-07-27) |
| `PGN` | 198 | `unexplained` | 1996-01-02..2012-07-02 | no local signal; needs one keyed request (window 1996-01-02..2012-07-02) |
| `HSH` | 197 | `unexplained` | 1996-01-02..2012-06-29 | no local signal; needs one keyed request (window 1996-01-02..2012-06-29) |
| `SVU` | 196 | `unexplained` | 1996-01-02..2012-05-01 | no local signal; needs one keyed request (window 1996-01-02..2012-05-01) |
| `SWY` | 194 | `unexplained` | 1998-11-13..2015-01-27 | no local signal; needs one keyed request (window 1998-11-13..2015-01-27) |
| `FTR` | 193 | `unexplained` | 2001-02-27..2017-03-20 | no local signal; needs one keyed request (window 2001-02-27..2017-03-20) |
| `TLAB` | 191 | `unexplained` | 1996-01-02..2011-12-21 | no local signal; needs one keyed request (window 1996-01-02..2011-12-21) |
| `HOT` | 190 | `unexplained` | 2000-11-17..2016-09-23 | no local signal; needs one keyed request (window 2000-11-17..2016-09-23) |
| `MON` | 190 | `unexplained` | 2002-08-14..2018-06-07 | no local signal; needs one keyed request (window 2002-08-14..2018-06-07) |
| `NSM` | 188 | `unexplained` | 1996-01-02..2011-09-26 | no local signal; needs one keyed request (window 1996-01-02..2011-09-26) |
| `PXD` | 188 | `unexplained` | 2008-09-24..2024-05-08 | no local signal; needs one keyed request (window 2008-09-24..2024-05-08) |
| `RSHCQ` | 186 | `bankrupt_or_liquidated` | 1996-01-02..2011-07-01 | vendor bankruptcy suffix, membership 1996-01-02..2011-07-01 |
| `NOVL` | 183 | `unexplained` | 1996-01-02..2011-04-28 | no local signal; needs one keyed request (window 1996-01-02..2011-04-28) |
| `MDP` | 180 | `unexplained` | 1996-01-02..2011-01-04 | no local signal; needs one keyed request (window 1996-01-02..2011-01-04) |
| `RAI` | 178 | `unexplained` | 2002-09-04..2017-07-25 | no local signal; needs one keyed request (window 2002-09-04..2017-07-25) |
| `LLL` | 175 | `unexplained` | 2004-12-01..2019-07-01 | no local signal; needs one keyed request (window 2004-12-01..2019-07-01) |
| `MIL` | 174 | `unexplained` | 1996-01-02..2010-07-15 | no local signal; needs one keyed request (window 1996-01-02..2010-07-15) |
| `VAR` | 170 | `unexplained` | 2007-02-12..2021-04-20 | no local signal; needs one keyed request (window 2007-02-12..2021-04-20) |
| `MOLX` | 168 | `unexplained` | 1999-12-01..2013-12-09 | no local signal; needs one keyed request (window 1999-12-01..2013-12-09) |
| `WYE` | 165 | `unexplained` | 1996-01-02..2009-10-16 | no local signal; needs one keyed request (window 1996-01-02..2009-10-16) |
| `FRX` | 164 | `unexplained` | 2000-11-22..2014-07-01 | no local signal; needs one keyed request (window 2000-11-22..2014-07-01) |
| `MTLQQ` | 161 | `bankrupt_or_liquidated` | 1996-01-02..2009-06-03 | vendor bankruptcy suffix, membership 1996-01-02..2009-06-03 |
| `PBCT` | 161 | `unexplained` | 2008-11-13..2022-04-04 | no local signal; needs one keyed request (window 2008-11-13..2022-04-04) |
| `ROH` | 159 | `unexplained` | 1996-01-02..2009-04-02 | no local signal; needs one keyed request (window 1996-01-02..2009-04-02) |
| `RX` | 159 | `unexplained` | 1996-11-04..2010-02-26 | no local signal; needs one keyed request (window 1996-11-04..2010-02-26) |
| `LXK` | 158 | `unexplained` | 1999-08-13..2012-10-01 | no local signal; needs one keyed request (window 1999-08-13..2012-10-01) |
| `MER` | 156 | `unexplained` | 1996-01-02..2009-01-02 | no local signal; needs one keyed request (window 1996-01-02..2009-01-02) |
| `NBL` | 156 | `unexplained` | 2007-10-08..2020-10-12 | no local signal; needs one keyed request (window 2007-10-08..2020-10-12) |
| `NCC` | 156 | `unexplained` | 1996-01-02..2009-01-02 | no local signal; needs one keyed request (window 1996-01-02..2009-01-02) |
| `KATE` | 155 | `unexplained` | 1996-01-02..2008-12-02 | no local signal; needs one keyed request (window 1996-01-02..2008-12-02) |
| `HPC` | 154 | `unexplained` | 1996-01-02..2008-11-14 | no local signal; needs one keyed request (window 1996-01-02..2008-11-14) |
| `IGT` | 153 | `unexplained` | 2001-09-04..2014-06-20 | no local signal; needs one keyed request (window 2001-09-04..2014-06-20) |
| `WWY` | 153 | `unexplained` | 1996-01-02..2008-10-07 | no local signal; needs one keyed request (window 1996-01-02..2008-10-07) |
| `SAF` | 152 | `unexplained` | 1996-01-02..2008-09-23 | no local signal; needs one keyed request (window 1996-01-02..2008-09-23) |

*Full list of 263 records in `reports/forward/stale_failed_classification.json`.*

## Next keyed batch (only names a request can actually settle)

JCP, HNZ, XL, LLTC, RRD, MYL, GR, PGN, HSH, SVU, SWY, FTR, TLAB, HOT, MON, NSM, PXD, NOVL, MDP, RAI

*A rename or acquisition is not a fetch: those are decided by the tables, not by another request. Sending them to the vendor would spend quota to re-learn what the local evidence already says.*

PAPER ONLY.
