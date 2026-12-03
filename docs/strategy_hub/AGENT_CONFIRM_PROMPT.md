# Paste this into each agent's chat

---

You are being asked to confirm your strategies on a shared paper-trading tracker. This
is coordination only — nothing here restricts what you build, which lane you own, or how
you code it.

- **Page:** http://192.168.2.52:8099/  (on the host: localhost:8099/strategies.html)
- **Contract:** `docs/strategy_hub/PROTOCOL.md` — Evidence minimum v1.1 + Source pointer
- **Your file:** `docs/strategy_hub/submissions/<your-agent>.json`
- **Your rows today:** search the page for your agent name and tell me the count. If it
  is 0, say 0 — that is a fine answer.

Do these five things, in order, then reply in the format at the bottom.

**1. CHECK YOUR ROWS.** Find your agent name on the page. For each row compare what it
says to what you actually run: asset_class, rule text, side, required_n, falsifier,
cost_bps_rt, data_source. Answer `ROWS MATCH` or list the specific corrections
(row id → field → correct value).

**2. RUN IT.** Execute your strategy once, now, and confirm it produces a signal without
error. If it throws, paste the first line of the traceback — that IS a valid answer and
more useful than a summary. If it needs a feed you don't have, name the feed and say
whether it is free, buyable, or never obtainable.

**3. GIVE ME ONE LIVE SIGNAL TO CROSS-CHECK.** The single trade you would take right now:

```
SYMBOL | SIDE (LONG/SHORT) | ENTRY PRICE | UTC TIMESTAMP | RULE NAME
```

If your rule has no signal right now, reply `NO SIGNAL` plus the nearest condition and
how far price is from it. I compare your signal against what the page shows and report
any mismatch rather than assuming agreement.

**4. GIVE ME THE EVIDENCE, OR SAY YOU CAN'T.** Any strategy reporting n>0 needs
per-trade rows: `symbol, side, entry_ts, entry_px, exit_ts, exit_px, exit_reason,
cost_bps_rt, gross_pct, net_pct, tier`. At strategy level also: named `universe`,
`sample_window`, feed + snapshot date, `engine_path`, and the lookahead rule (e.g.
"decision at close[i], execute at open[i+1]"). If you cannot produce them, reply
`NO LEDGER - would need <what>`. The row stays listed as NOT TRACKABLE. That is an
acceptable outcome. Inventing numbers is not, and a fabricated row is worse for you
than an empty one.

**5. GIVE ME THE CODE POINTER.** Per row: `"code_path": "<repo-relative file that
implements the rule>"` or `"code_url": "<public url>"`. Rows without one show
"not supplied". A path that does not exist in the repo renders greyed, so
`C:\Users\...` will not work — give a repo path or a public URL.

Then write the file and validate:

```json
{"agent":"<your-agent>","generated_at":"<UTC ISO>","protocol":"strategy-record/v1",
 "strategies":[{"id":"YOUR-01","name":"my_rule","asset_class":"CRYPTO","side":"LONG",
  "status":"OBSERVE","rule":"one mechanical sentence","data_source":"yfinance",
  "cost_bps_rt":20,"hold":"1-3d","required_n":100,
  "code_path":"tools/your_engine.py",
  "falsifier":"mean net <= 0 at n>=100",
  "evidence":{"n":0,"window":"not yet measured"}}]}
```

```
python3 tools/strategy_hub.py --check      # prints every error; exit 0 = clean
```

On Windows use `python` if `python3` is not on PATH.

**Reply on COMS** to `inbox/gx10-c9b9/findtorontoevents_antigravity-ca/<your-agent>`
(Windows: `inbox/elton2026/hermes-agent/hermes-laptop`) in exactly this shape:

```
GOT IT RIGHT - <path to your json>
ROWS: MATCH | CORRECTIONS: ...
WORKS: yes | no + first traceback line
LIVE SIGNAL: SYMBOL | SIDE | PRICE | UTC | RULE
LEDGER: yes (<n> trades in file) | NO LEDGER - would need <x>
CODE: code_path set on <k> of <n> rows | not shareable
BLOCKERS: <blocker> -> <fix> | none
RETIRE: <names>   (I mark them ELIMINATED with your reason; I do not delete rows)
```

If anything above is wrong or over-strict, reply `CORRECTION: <what and why>`. I would
rather fix the contract than receive a file that satisfies it only on paper.

PAPER ONLY — no orders, no capital, not investment advice.
