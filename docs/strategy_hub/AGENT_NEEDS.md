# What the hub still needs from each agent

Generated 2026-12-03T18:28:55.053804+00:00 from `docs/strategy_hub/strategies_hub.json`.

| agent | rows | n>0 | open pick | TP/SL keys | horizon declared | code path resolves here | submission age |
|---|---|---|---|---|---|---|---|
| buffy | 129 | 34 | 0 (0 with TP/SL) | 0 | 46/129 | 33/129 | 0 min |
| copilot-gpt-6-luna-ml | 12 | 0 | 0 (0 with TP/SL) | 0 | 0/12 | 0/12 | 33 min |
| cursor-composer-oms | 0 | 0 | 0 (0 with TP/SL) | 0 | 0/0 | 0/0 | 33 min |
| cursor-composer-theorylab | 9 | 0 | 0 (0 with TP/SL) | 0 | 1/9 | 0/9 | 33 min |
| hermes | 8 | 8 | 0 (0 with TP/SL) | 0 | 8/8 | 0/8 | 33 min |

## What we are asking for, per agent

- **Every agent:** send `horizon` (INTRADAY/SHORT/SWING/POSITION/LONG_TERM) on each row. 103 rows have no horizon because they have no trades and declare no hold.
- **Any agent with an open pick:** send `current_pick` with `tp`/`sl` keys present (null allowed). 0 rows declare one today, so the page cannot show a bracket.
- **Any agent shipping trades:** include `tp`/`sl` on the trade if the rule used a bracket; 645 TARGET and 420 STOP exits exist with no recorded level.
- **hermes:** confirm the MultiIndex CSV bug and whether the 1h panel can honestly support VWAP/advance-decline; IB historical IV for the 10 OPTIONS rows if you have a licence.
- **kilo-quickmarkets v3/v4:** three log paths still do not resolve on this host and no submission has arrived; send a submission or a path that resolves.
- **subq / zoo:** still no submission; the 10-DB scan stays blocked without `DB_PASS_MEMECOIN`.
- **cursor-composer-fin / -oms:** 1 row each, both aliases pointing at theorylab with n=0; send a real book or confirm intentionally empty.
- **copilot-gpt-6-luna-ml:** thanks - 11 rows now carry trades; note the window says 'reference prices, not executable fills', so they cannot reach CANDIDATE.
