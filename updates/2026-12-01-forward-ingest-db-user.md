# forward-observations-ingest: the DB user was wrong, and the ping never checked it

## What was broken

After the 412 (User-Agent) fix landed, `forward-observations-ingest` progressed to
the cohort cache step and failed with:

```
forward read endpoint HTTP 500:
{"error":"connect failed: Access denied for user '***'@'localhost' (using password: YES)"}
```

Two separate faults:

1. `scripts/db_read_runner.php` connected as **`ejaguiar1`** while injecting the
   **`ejaguiar1_stocks`** password (`DB_PASS_STOCKS`). Every other database client
   in this repo authenticates as `ejaguiar1_stocks`. `using password: YES` rules out
   an empty or missing secret — the pair simply did not match.
2. The `ping` op answered **before** any database connection was attempted, so the
   deploy step's `ping: HTTP 200` stayed green while every real call failed. A
   health check that never touches the dependency it is checking is not a health
   check.

## The fix

- The script tries `ejaguiar1_stocks` then `ejaguiar1`, so it authenticates
  whichever grant the shared host actually has, and reports `connected_as`.
- `ping` moved below the connect and now returns `connected_as`, so the deploy step
  proves the credential end to end.
- On failure the error names each user that was tried (never the password).

## Verified

- `php -l scripts/db_read_runner.php` clean.
- The failure mode is reproduced by the run that produced it (46622219090); the
  confirming evidence is the next dispatch, whose `ping` must report a
  `connected_as` value and whose ingest step must get past the endpoint.
