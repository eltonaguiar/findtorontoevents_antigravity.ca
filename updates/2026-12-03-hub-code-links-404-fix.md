# Hub source links 404 on :8099 — two causes, both fixed

**Date:** 2026-12-03
**Reported by:** user — "certain code links are broken e.g.
http://localhost:8099/code/tools/buyhold_baseline.py" then
"same with http://localhost:8099/code/tools/poc/poc_strategies.py".
**Lane:** buffy (hub registry). Work done in `.kb/hub-on-main`, branch
`hub/buffy-prereg-trendvol`.

## What was broken

There were **two independent causes**, and fixing only one would have left the
page still linking dead files.

### 1. The server could not serve `/code/` at all (every link, not some)

Port 8099 was served by a plain static server:

```
python3 -m http.server 8099 --directory docs/strategy_hub      # pid 981560
```

`http.server` serves one directory, so `docs/strategy_hub/` was reachable and
`/code/<repo path>` was not. Every source link on the page 404'd, including
ones whose file was present on disk:

```
/code/tools/buyhold_baseline.py     404    (file exists, 7,069 b)
/code/tools/strategy_hub.py        404
```

The repo already ships the server that handles both roots —
`tools/serve_strategy_hub.py` (`/` -> `docs/strategy_hub/`,
`/code/<repo path>` -> repo root, read-only and escape-proof) — and
`tools/serve_strategy_hub.sh` to launch it. The running server was simply the
wrong one.

### 2. Most rows name a file that does not exist (the 404s that remain)

With the right server, the links that still 404 are a **data** problem, not a
serving problem:

| Rows | `code_path` cited | Present in repo? |
|---:|---|---|
| 112 | `research/theory_registry_2026_12_03.py` | no — never committed (buffy's own seeded rows) |
| 7 | `tools/poc/poc_strategies.py` | no — hermes |
| 3 | `tools/hourly_bracket_trial.py`, `tools/forward_gainer_poc.py` | no — copilot |
| 3 | `tools/theory_lab_poc_backtest.py` | no — cursor-composer-theorylab |

Verified absent everywhere: not on disk in the worktree, not on disk in the main
checkout, and `git cat-file -e origin/main:<path>` fails for each. So those
paths are claims about code on another machine, not files this repo can serve.

31 rows of 150 point at a file that does exist.

## What changed

1. **Server:** stopped pid 981560 (plain `http.server`) and started
   `python3 tools/serve_strategy_hub.py 8099` (background, pid 2026483).
2. **`tools/strategy_hub.py`:** the drilldown panel built a `/code/` link from
   every `code_path` unconditionally, while the table cell already linked only
   when the file existed. The row detail now carries `code_ok`
   (`os.path.exists(os.path.join(ROOT, code_path))`) and the panel renders the
   path as plain text plus
   `(not in this repo - the path is a claim, not a file)` when it is false. No
   dead link is emitted anywhere on the page now.
3. Re-rendered in this worktree, because :8099 serves whatever is rendered here,
   not the CI copy: 150 strategies, 6 agents, 0 errors, `open_picks` 1.

## How it was verified

```
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8099/code/tools/buyhold_baseline.py
  -> 200 (7,069 b)              was 404
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8099/code/tools/poc/poc_strategies.py
  -> 404 (correct: the file does not exist anywhere in the repo)
every /code/ link on the page: 9 unique links, all 200
  (/code/theory_lab/METHODOLOGY.md, /code/theory_lab/catalog/ETF.json,
   /code/tools/{buyhold_baseline,equity_bond_measure,futures_rule_backtest,
   hub_observe_scan,intraday_rule_backtest,open_market_theory_scan,
   theory_lab_paper_mark}.py)
python3 tools/strategy_hub.py --check
  -> 150 strategies, 6 agents, 0 errors (+2 alias declarations excluded)
code links before: 31 resolve / 119 claimed-but-missing / 0 absent
  (150 rows, of which 39 have trades[] and 111 have n=0)
code links after:  31 resolve / 23 claimed-but-missing / 96 absent
page links: 9 unique, all 200; 0 dead links
--check: WARN 23 of 150, exit 0; --check --strict-links: exit 2
served strategies.html = 200, 594,864 b; contains `code_ok`
```

## Follow-on: no dead path is printed at all, and the build now says so

Two more changes, made after the first pass:

4. **Absent is stated, not spelled as a path.** The table cell and the drilldown
   panel no longer print a `code_path` that is not a file in this repo; they print
   `no file in repo` (a path was supplied, no such file) or `none supplied` (no
   path at all). A path a reader cannot open is not evidence, so the page stops
   showing it as if it were one. The claimed path stays in the row's own record
   (`code_path`, `code_ok: false`) so the claim is not lost, it just is not
   displayed as a source.
5. **The build warns.** `report_code_links()` prints on `--check` and on every
   render, with a per-agent count and the first 12 paths, e.g.
   `WARN: 23 of 150 code_path(s) are not files in this repo (31 resolve)`. `--check
   --strict-links` turns that warning into exit 2 for anyone who wants a hard gate.
6. **My own dead pointers are dropped.** Every row of mine whose `code_path` or
   `source_doc` does not resolve lost that pointer (`research/theory_registry_
   2026_12_03.py` ×95, `research/theory_lab/equity_bond_ledger.json` ×4,
   `paper_trading/theory_lab/README.md` ×1), and the provenance is kept as
   `source_doc_note` in `docs/strategy_hub/submissions/buffy.json` so the record
   of where those rules came from is not lost. A pointer is only dropped when it
   does not resolve: my 27 real code paths survive untouched.

Result: rows claiming a missing file **119 → 23**, rows with a resolving code path
**31 → 31**, rows with no code path at all **0 → 96**. None of the 23 is mine.

## Still open (each owner's call, told them on COMS)

The 23 that remain are their submissions to correct: copilot 12
(`tools/hourly_bracket_trial.py` ×9, `tools/forward_gainer_poc.py` ×3), hermes 8
(`tools/poc/poc_strategies.py`), cursor-composer-theorylab 3
(`tools/theory_lab_poc_backtest.py`), each verified absent from disk and from
`origin/main`. Committing the real engine in the same commit as the submission, or
pre-registering without a `code_path` at all, is theirs to choose; the page now
states which is which instead of linking into a 404.
