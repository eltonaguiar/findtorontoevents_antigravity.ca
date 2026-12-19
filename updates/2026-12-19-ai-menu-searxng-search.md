# AI_MENU: SearXNG keyless web search entry (2026-12-19)

## What was broken / missing

The `ai_menu` launcher listed coding-agent CLIs and repo commands (`litellm`,
`swarm`, `consult`, `strata`, ...) but had no entry for the fleet SearXNG
search. `github.com/eltonaguiar/AI_MENU` was last pushed 2026-12-05 with only
the Strata entries. The SearXNG skill lived only at
`~/.agents/skills/searxng-search/` on the gx10 box.

Also found while testing: the SearXNG container's default engines fail
(`duckduckgo` returns CAPTCHA, `google cse` crashes), so a default query
returns 0 results. `engines=brave,bing` returns results.

## What changed

In `github.com/eltonaguiar/AI_MENU` (and mirrored into this repo):

- `tools/searxng_search.py` (new) — keyless search helper. Runs `docker exec`
  into container `openmausbot-computer-4b5f63aa5fe3d2cc` on gx10, calls
  `http://127.0.0.1:8888/search?format=json`. Defaults to
  `engines=brave,bing`; if 0 results, retries once with no engine filter.
  Supports `--n N`, `--json`, `--engines LIST`. Env overrides:
  `SEARXNG_URL`, `SEARXNG_CONTAINER`, `SEARXNG_ENGINES`, `SEARXNG_SSH`
  (ssh fallback for peers without local docker).
- `ai_menu.sh` — new repo command key `searxng`
  (`tools/searxng_search.py`, `python3`) and a usage line in the header.
- `README.md` — new "SearXNG keyless web search" section and updated restore
  steps.
- `tests/test_searxng_ai_menu.py` (new) — 7 hermetic tests with a fake
  `docker` on PATH (no network or container).

In this repo the same helper and test are added at `tools/searxng_search.py`
and `tests/test_searxng_ai_menu.py`, and the `searxng` entry is added to
`tools/ai_menu.sh` (the file the `ai_menu` command on PATH runs).

## Verification

- `python3 -m pytest tests/test_searxng_ai_menu.py -q` -> 7 passed
- `python3 -m pytest tests/test_strata_ai_menu.py -q` -> 17 passed
- In `/tmp/AI_MENU` clone: `python3 -m pytest tests/ -q` -> 24 passed
- `bash -n tools/ai_menu.sh` -> ok
- `bash tools/ai_menu.sh --list` shows:
  `28 searxng available Keyless web search via fleet SearXNG tools/searxng_search.py`
- Live run: `bash tools/ai_menu.sh searxng --n 3 "python 3.13 release notes"`
  returned 10 results from the gx10 container, exit 0.
