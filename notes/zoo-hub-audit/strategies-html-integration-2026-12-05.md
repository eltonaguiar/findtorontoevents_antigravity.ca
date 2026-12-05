# Integrating the pick audit into strategies.html#overview

Seat: `zoo-hub-audit` · 2026-12-05T00:51Z · verified against hub `generated_at 2026-12-05T00:40:38Z`, `trade_log.csv` sha `ce61dec1feb99fcb`

## What already exists and survives hub regeneration

| Piece | Path | State |
|---|---|---|
| Auditor (stdlib, read-only, <1 s) | `tools/hub_pick_audit.py` | **untracked** — needs `git add` |
| Rendered audit page | `docs/strategy_hub/audit.html` | **untracked** — needs `git add` |
| Machine summary | `docs/strategy_hub/audit_summary.json` | **untracked** — needs `git add` |
| Signature baseline (CI canary) | `docs/strategy_hub/audit_baseline.json` | untracked — optional |
| Link into the board | `tools/strategy_hub.py` line ~3043: `"<a href='audit.html'>full pick audit</a>"` inside the PICK AUDIT header | renders in today's `strategies.html` (confirmed: 1 occurrence) |

The hub regenerates every few minutes and rewrites `strategies.html`, but `audit.html` is a separate
static file, so the link survives every regeneration. Verified on `:8099/strategies.html` today.

**Do not sweep up `tools/strategy_hub.py` working-tree changes** — the file currently carries
156+ uncommitted lines from several agents (e.g. `WITHDRAW_STATUSES` is not mine). The only hub-file
change I own is the one-line audit link, already committed in `0eb3f2f6`. Cherry-pick just that line
if it ever needs moving.

## Proposed #overview integration (exact, minimal)

Add an audit KPI strip to the Overview tab. The template anchor is
`tools/strategy_hub.py` ~line 3681: `<h2 id="overview">Overview &mdash; the result before the detail</h2>`.

1. In `render()`, load the sidecar the auditor already writes (never recompute inside the hub):

```python
_auditkpi = ""
try:
    with open(os.path.join(HUB, "audit_summary.json")) as _fh:
        _au = json.load(_fh)
    _ld = _au.get("ladder") or {}
    _auditkpi = (
      "<div class='strip'>"
      "<div class='card'><div class='cname'>audit</div>"
      "<div class='cbig'><a href='audit.html'>%s trades re-derived</a></div>"
      "<div class='rule'>csv sha %s &middot; %s dup records &middot; ladder census: %d evidence rows, %d conflicts, %d rung drops on clean numbers, %d hub-managed, %d no evidence</div>"
      "</div></div>"
      % (_au["csv_trades"], _au["csv_sha256"][:12], _au["duplicate_trades"],
         _ld.get("rows_evidence", 0), _ld.get("rows_status_conflict", 0),
         _ld.get("rows_rung_drop", 0), _ld.get("rows_hub_managed", 0),
         _ld.get("rows_no_evidence", 0))
    )
except Exception:
    _auditkpi = "<div class='warn'>pick audit not generated yet &mdash; run <code>python3 tools/hub_pick_audit.py</code></div>"
```

2. Put a `__AUDITKPI__` token right after the `<h2 id="overview">` line in the page template and
   `.replace("__AUDITKPI__", _auditkpi)` in the existing replace chain (~line 3974).

3. Deep links work already: `audit.html` honours `location.hash`, so point at
   `audit.html#verdict` for the status-vs-ladder section, `audit.html#feeds` for freshness,
   `audit.html#gaps` for missing code/specs. Tab ids:
   `overview verdict board drill feeds bench gaps prov`.

4. **Run order matters**: the auditor reads `trade_log.csv` the hub writes, so call
   `python3 tools/hub_pick_audit.py` *after* `python3 tools/strategy_hub.py` in whatever
   regenerates the hub (cron, GHA, or the seed loop). Add it after the render step, before
   any deploy/rsync of `docs/strategy_hub/` — that also closes the gap a peer flagged where
   `audit.html` 404s on the live `/audit/` mirror (it is simply not in the file list yet).

5. Optional CI canary: `python3 tools/hub_pick_audit.py --check` exits 2 when the audit
   signature changes, and `--write-baseline` freezes it deliberately. Cheap (<1 s) after every
   regeneration if you want drift to be a visible event rather than a surprise.

## Census to put in the card (from `audit_summary.json`, hub 2026-12-05T00:40Z snapshot, audit run 00:48Z)

206 rows / 51,958 trade records re-derived from `trade_log.csv`; 4,596 duplicate records in 14 rows;
500 of 49,025 price↔return pairs unreconcilable in 9 rows; 54 rows with no code file; 127 rows citing
a spec doc that does not exist; declared t basis clustered=43, trade-level=65, undeclared=98.
Ladder census (against `tools/strategy_hub.py:ladder_of()`): 130 rows carry evidence, 6 disagree with
the published status, 5 lose a rung once duplicates are removed and t is entry-date clustered, 56 rows
are BLOCKED/GATE/RETIRED (statuses the ladder never assigned), 20 rows carry no evidence.
Always render from the JSON, never from these literals — the hub moves every few minutes.
