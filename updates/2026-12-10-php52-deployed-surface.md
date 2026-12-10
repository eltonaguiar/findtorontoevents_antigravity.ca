# PHP 5.2: the deployed surface, measured — and a linter so it stops recurring

## What was actually broken

`favcreators/docs/api/**`, `live-monitor/api/**` and `TORONTOEVENTS_ANTIGRAVITY/**` deploy to the 50webs host, which runs
**PHP 5.2.17**. On that host a single 5.3+/5.4+ construct is a whole-file parse error, so the endpoint returns an empty 500
body and looks *down* rather than *broken* — exactly the symptom in issue #2083.

Four real short ternaries were still live after #2085:

| file | line | before |
|---|---|---|
| `favcreators/docs/api/ft_get_friends.php` | 60 | `'tags' => json_decode($row['tags'], true) ?: array(),` |
| `favcreators/docs/api/ft_save_friend.php` | 151 | `'tags' => json_decode($row['tags'], true) ?: array(),` |
| `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS2/api/freestyle-search.php` | 75 | `(getenv('YOUTUBE_API_KEY') ?: '')` |
| `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS3/api/freestyle-search.php` | 75 | `(getenv('YOUTUBE_API_KEY') ?: '')` |

`live-monitor/api/pair_fingerprint.php` (merged in #2085) also still called `http_response_code(503)` — PHP 5.4+ — on the
DB-failure path, i.e. it would fatal exactly when the database was down and the handler mattered most.

## What changed

1. The four short ternaries replaced with hoisted variables + explicit conditionals (`$tags`, `$yt_key`), so each `getenv()`
   / `json_decode()` is still evaluated once.
2. `http_response_code(503)` -> `header('HTTP/1.1 503 Service Unavailable', true, 503)`, which is 5.2-safe and identical in
   effect.
3. **`tools/php52_lint.py`** — a comment- and string-aware scanner for the constructs that break 5.2
   (`?:`, `??`, `[]` literals, closures with `use()`, `::class`, `finally`, `http_response_code`, `__DIR__`, `goto`,
   namespaces, traits). Exit 0 clean / 1 findings / 2 usage.
4. **`tests/test_php52_lint.py`** — 9 tests pinning the two things a naive implementation gets wrong.

## Why a linter and not another grep

The first pass of this work counted **25 short ternaries in 11 files**. Twenty-one of them were false positives:
non-capturing regex groups `(?:...)`, `https?:` inside URL patterns, and `(?:` inside `preg_match` strings. Grep cannot tell
code from a string literal, so it buried four real defects under 21 fake ones.

Two bugs found while writing it, both now covered by tests:
- **Line numbers drifted.** Blanking a *multi-line* string used to replace its newlines too, shifting every later finding.
  The stripper now preserves `\n` inside strings (`test_multiline_string_does_not_shift_line_numbers`).
- **The ternary rule was too wide.** `\?[^:]?\s*:` also matched a legitimate `$x ? 1 : 0`. It is now `\?\s*:`, which
  matches only an empty middle (`test_real_short_ternary_is_flagged_with_correct_line` plus the regex/url negatives).

## Verified

```
python tools/php52_lint.py favcreators/docs/api live-monitor/api TORONTOEVENTS_ANTIGRAVITY
  short-ternary: 0     (was 4)
  total findings: 259  (was 263 before the fixes above)

python -m pytest tests/test_php52_lint.py -q
  9 passed
```

## What this PR does NOT fix — the remaining 259 findings

Deliberately out of scope, because each class needs a per-file decision rather than a mechanical rewrite:

| rule | count | note |
|---|---|---|
| `??` null coalesce | 165 | 164 of them in `live-monitor/api/sports_failover_proxy.php` alone — that file is PHP 7-shaped and needs a real rewrite, not a patch |
| `[]` short array | 69 | concentrated in `sports_failover_proxy.php`, `fetch_platform_status.php`, `thumbnail_proxy.php` |
| `http_response_code()` | 19 | mechanical: swap for `header(...)` once each reason phrase is chosen |
| `__DIR__` | 5 | `dirname(__FILE__)` |
| closure with `use()` | 1 | `live-monitor/api/sports_value_analyze_lib.php` |

Two caveats a follow-up must resolve before touching them:
1. **Not every file in those directories is necessarily served by the 5.2 host** — the deploy workflows push whole trees, but
   some scripts may only run under a modern PHP. Confirm per file against the deploy workflow that publishes it.
2. **No `php -l` on this host** (no PHP binary), so parse-level verification happens in the repo's `php52-gate` workflow.
