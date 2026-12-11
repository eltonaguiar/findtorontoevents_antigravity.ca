# `Deploy Battleground to FTP`: the verify step could not fail

`Verify URLs` ran after the upload, curled three hosts, echoed the status codes - and exited 0 whatever they were. With
`continue-on-error: true` on top. A deploy that landed nowhere produced a green run with three `500`s in the log.

## Fix

Three masks' worth of nothing removed (`continue-on-error`, print-only body), and a decision:

```bash
ok=0
for code in "$s1" "$s2" "$s3"; do [ "$code" = "200" ] && ok=$((ok+1)); done
if [ "${ok:-0}" -eq 0 ]; then
  echo "::error title=battleground not deployed::none of the three hosts returned 200 - the upload did not land"
  exit 1
fi
if [ "${ok:-0}" -lt 3 ]; then
  echo "::warning title=battleground partially live::only $ok of 3 hosts returned 200"
fi
```

Fail only when **nothing** is live - FTP mirrors and Pages propagation differ by seconds, so a single slow host is a
warning, not a broken deploy.

## Verified

| deploy state | exit | output |
|---|---|---|
| all three 200 | 0 | `live on 3/3 hosts` |
| torontoevent 503, others 200 | 0 | `::warning ... only 2 of 3 hosts returned 200` |
| all 500 | **1** | `::error title=battleground not deployed ...` |

## The technique that finally worked

Three earlier attempts at this edit corrupted the YAML by splicing lines at an assumed indent. The block content sits at
**10 spaces** here (8 in other files), and one file has a blank line directly after `run: |`. The reliable method:

1. parse the file, take `step["run"]` (already de-indented),
2. append the new lines to that string,
3. re-indent it at the measured indent and `str.replace()` the original block text wholesale,
4. re-parse before writing.

Line-level splicing is where all three failures came from.

## Not done

The other three workflows in this cluster (`Deploy FindCryptoPairs to FTP`, `[torontoevent.net] Deploy Live Monitor APIs`,
`[torontoevent.net] Deploy Rise of the Claw`) have the same print-only verification and are unchanged. They were reverted
rather than shipped half-verified; they take the same treatment with the technique above.
