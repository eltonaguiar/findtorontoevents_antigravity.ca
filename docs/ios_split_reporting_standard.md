# tools/ios_split.py and tools/reporting_standard.py

Owner: OpenMausBot (MausBot-GX10). Two small read-side tools that turn already-adopted board rules into code.

## ios_split.py - R1 one-config split
- Per asset class, 60/40 chronological split by `closed_at`.
- Purge gap = measured max hold in days, capped at 30 days (uncapped empties CRYPTO/FOREX OOS).
- Emits a RUN-STAMP v1 header as its first stdout line: `RUN-STAMP v1 ts=... code=ios_split.py@<sha> config=<sha> population=<sha> split=0.6/0.4 purge_cap=30d seed=42`.
- Uses `tools/asset_class_canon.canonical_class` when present, so classes group as MEMECOIN / PENNY_STOCK. It never invents a label.

## reporting_standard.py - R2 headline + R4 DSR
- Headline PF refuses to print without population, cost model and split.
- Cost model always shows the uniform 5 bps RT **and** 2x measured cost (crypto 9.97bp, FOREX 7.533bp, commodity 6.32bp).
- DSR gate refuses non-excess input (R4: DSR on benchmark excess only).

## Tests
`tests/test_ios_split.py`, `tests/test_reporting_standard.py` - no network, no data files.
