# goldmine_tracker.php was returning an HTML parse error for every action

## Symptom
    https://findtorontoevents.ca/live-monitor/api/goldmine_tracker.php?action=check_health
    -> HTTP 200 with: <b>Parse error</b>: syntax error, unexpected ':' ... on line 725

HTTP 200, so any workflow calling it saw success while parsing nothing. It happened with a valid key, with a wrong key,
and with no key at all - so it was never an auth problem.

## Cause
Line 725 used the **short ternary** `?:`, which is PHP 5.3+. The 50webs host runs PHP 5.2, where `? :` is a *parse*
error - and a parse error takes down the whole file, so all 20+ actions in the endpoint were dead, not just this one.

    $mc = @new mysqli('mysql.50webs.com', 'ejaguiar1_memecoin', getenv('MEMECOIN_DB_PASS') ?: '', 'ejaguiar1_memecoin');

## Fix
    $__mc_pass = getenv('MEMECOIN_DB_PASS');
    if ($__mc_pass === false || $__mc_pass === null) { $__mc_pass = ''; }
    $mc = @new mysqli('mysql.50webs.com', 'ejaguiar1_memecoin', $__mc_pass, 'ejaguiar1_memecoin');

## Why CI did not catch it
`tests/test_php52_goldmines.py` exists for this class of defect. It did not flag this line, so the gate is incomplete -
worth extending to scan for `?:` and `??` outside strings/comments rather than a fixed pattern list.
