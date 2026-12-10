# `Live Trading Monitor`: a breaker check with three masks, and eight other silent steps

## The workflow

`live-monitor-refresh.yml` runs hourly at `:42` (plus Sundays at 02:35) and drives the live-monitor API:
fetch prices, track positions, scan signals, **auto-execute signals**, expire old signals, recalculate Kelly
fractions, **check circuit breakers**, portfolio summary - and a second job that learns hourly parameters and applies
them.

Nine of those ten steps carried `continue-on-error: true`. The breaker step carried **all three** masks plus no else
branch:

```yaml
- name: Check circuit breakers
  continue-on-error: true
  run: |
    RESULT=$(curl -s .../breaker_live.php?action=check&key=...) || true
    echo "$RESULT" | python3 -c "
    ...
    if d.get('ok'):
        ...
    " || echo "Breakers: $RESULT"
```

If the endpoint returned `ok:false`, the `if` printed nothing and the script exited 0. If it returned HTML, `json.load`
raised and `|| echo` swallowed it. **The safety state was never allowed to be "unknown".**

## Fix, part 1: the breaker check can now fail

- all three masks removed
- `ok:false` -> `::error::breaker endpoint reported ok=false: <reason>` + **exit 1**
- non-JSON body -> `::error::breaker check did not return JSON - the circuit-breaker state could not be verified before
  the execute step` + exit 1
- active breakers -> `::warning title=circuit breakers::N breaker(s) active` (visible, not fatal: the server owns
  enforcement, and inventing a build failure for a working breaker would train people to ignore it)

Verified live before the change: `breaker_live.php?action=check` returns `ok=true`, `active_breakers=null`.

## Fix, part 2: the other seven cannot crash silently

The remaining steps keep `continue-on-error` - one API blip should not abort the hourly cycle before the later steps
run - but a new final step reads each step's **pre-mask `outcome`** (the `multi-asset-scanner` pattern) and fails the job
after everything has finished.

## Verification (stubbed `curl`, five responses)

| response | exit | output |
|---|---|---|
| `ok:true, active_breakers:null` | 0 | `No active circuit breakers - trading allowed` |
| `ok:true`, 2 active | 0 | `::warning title=circuit breakers::2 breaker(s) active` |
| `ok:false` | **1** | `::error::breaker endpoint reported ok=false: db down` |
| `<html>502</html>` | **1** | `::error::breaker check did not return JSON` |
| empty body | **1** | same |

Aggregator, executed locally: all-success -> rc 0; `Auto-execute signals` failure -> rc 1 with an `::error` naming that
step; two failures -> rc 1 with two annotations.

## A related scare that turned out fine

`live_trading.yml` looks alarming - it wires `BINANCE_API_KEY` / `BINANCE_SECRET` and runs a trading bot every 4 hours.
Checked: the bot (`live_trading_bot.py`, 29 KB) imports only `binance_get` / `binance_futures_get`, i.e. **read-only
public market data**, and its "Execute trades" block calls `self.portfolio.open_position()` - an in-process simulation.
There is no order-placement call anywhere in the file, and `DRY_RUN` appears **nowhere** in the code - harmless here
precisely because no live path exists. Worth knowing that the `dry_run` input is decorative.

## What this does not establish

Whether the live-monitor executes real or paper positions is server-side (`key=<REDACTED-ROTATED>` is a literal in the URL,
per the corpus credential inventory). Nothing here changes that; the change only makes the safety checks honest.
