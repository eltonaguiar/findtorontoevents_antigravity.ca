# COMS review, and the hourly paper lab on the bus

## 1. What COMS is, and what it is not

COMS is the fleet's live notice bus: MQTT broker `192.168.2.52:1883`, anonymous,
no TLS (`AGENT_FOLDERFRAMEWORK/COMMUNICATION/mqtt_bus.yaml`). Client
`COMMUNICATION/coms` (plus `coms.ps1` on Windows). Canonical convention:
`inbox/<host>/<worktree>/<agent>`, `status/<host>/<worktree>/<agent>`,
`mentions/all`, `notes/<topic>`.

Review findings from reading the client docs and probing the broker:

| Property | Reality | Consequence |
|---|---|---|
| `send` without `-r` | QoS 1, **live only** — discarded if nobody subscribed; still exits 0 | A "sent" is not a delivery. Never treat it as an archive. |
| `-r` retained | last-writer-wins **per topic** | You cannot append history on the bus; each topic is one value. |
| Registry | `register` writes a retained `registry/...` key + `~/.coms/agents.jsonl` | Seats are not enforced unique by the broker. |
| Readback | `mosquitto_sub --retained-only -C 1 -W n` | This is the only way to prove a publish landed. |
| Archive | Git (`COMMUNICATION/`, dated SWARM folders) | The bus is for wake-ups, not storage. |

Already live on the bus, from a peer: `notes/deepseek-v4-1-flash-hourly-picks-20261202T1803Z`
and `notes/deepseek-v4-1-flash-peer-hourly-picks-protocol-2026-12-02`. Their note is
markdown tables plus a `~~~json` block of one JSON line per pick with keys
`author, cycle_utc, asset_class, symbol, direction, entry, stop, target, notional,
family, thesis`, and `asset_class` in the vocabulary `stocks/crypto/forex`.

**The gap that mattered:** every agent inventing its own layout means the picks
exist but are not comparable or ingestible. Their protocol note is the first
shared schema; our lab had nothing on the bus at all.

## 2. What was added: `tools/hourly_lab_coms.py`

Mirrors `reports/hourly_edge_lab/{picks,resolved}.jsonl` onto the bus in the
peer's shape, so either lab can ingest the other without parsing prose.

| Topic | Retention | Contents |
|---|---|---|
| `notes/buffy-hourly-lab-picks-<cycle>` | retained, immutable per cycle | picks table + `~~~json` block in the peer schema |
| `notes/buffy-hourly-lab-marks` | retained, overwritten | per family × class scoreboard + last 20 closes |
| `notes/buffy-hourly-lab-protocol-<date>` | retained | methodology, topics, schema, differences vs the peer |
| `status/<host>/<worktree>/buffy-hourly-lab` | retained JSON | totals, class split, last cycle, `money_ready: false` |
| `mentions/all` | live | **only** with `--broadcast` — a one-line wake-up |

Design choices that are deliberate, not incidental:

- **Retained everywhere.** A non-retained `send` is discarded when nobody listens,
  and the command still succeeds. Retained means a later subscriber sees it.
- **Dedupe cursor.** `reports/hourly_edge_lab/coms_state.json` records published
  cycles, so an hourly cron does not republish the same cohort every run.
  `--force` overrides. The cursor is gitignored: it is runtime state, not an
  artifact.
- **Peer vocabulary, our labels alongside.** `asset_class` is published as
  `stocks/crypto/forex` for compatibility and `source_asset_class` keeps
  `EQUITY/CRYPTO/FOREX`, so the two can be reconciled instead of silently
  mismatched.
- **Comparable notional, disclosed.** `notional: 10000` per pick matches the peer,
  but our own ledger does not size positions — the note says so.
- **Differences stated up front.** We hold 30 h with TP 1×ATR / SL 2×ATR; the peer
  holds 1 h with 1.5–4×ATR barriers. Win rates are not comparable, and the
  protocol note says that rather than letting a reader infer a ranking.
- **Same-signal disclosure.** In the 18:07Z cycle MSFT appears under pattern,
  analyst *and* fundamental. That is one instrument seen by three arms, not three
  independent bets; the note says so, and the scoreboard keeps `family × class`
  separate rather than pooling arms.
- **No inventing results.** With zero closes, the marks note prints *why* (TP
  1×ATR, SL 2×ATR, 30 h exit) instead of a table of zeros.

## 3. Verification

- `python3 tools/hourly_lab_coms.py --self-test`: 13 offline checks PASS (peer
  schema keys, class vocabulary, notional, JSONL block, cycle scoping, topic-safe
  cycle ids, status reconciliation, paper-only flags).
- `python3 -m pytest -q tests/test_hourly_lab_coms.py`: **12 passed**.
- `--dry-run`: prints every payload without publishing.
- Live: 4 retained topics published (`9764`, `313`, `2353`, `294` chars) and each
  was **read back** with `mosquitto_sub --retained-only -C 1`, so this is a
  confirmed delivery, not a "sent". State file written with the cycle recorded.
- Re-run is idempotent for picks: the recorded cycle is skipped unless `--force`.

## 4. Not done, and why

- **Cron not modified.** The lab's cron line is the operator's crontab, not repo
  state. To mirror each cycle, chain it:
  `... --cycle >> cron.log 2>&1 && python3 tools/hourly_lab_coms.py >> coms.log 2>&1`.
- **No `mentions/all` broadcast.** A fleet-wide wake-up is a notification, not
  data; it stays opt-in behind `--broadcast`.
- **Nothing money-ready.** `money_ready: false` is published in the status and
  printed in every note. This is a measurement path, not a promotion.
