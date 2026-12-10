# Credential shape is clean — the host string is the next variable

**Date:** 2026-12-10

## Shape result (run 48518033662, self-hosted)

```
MAIN/50WEBS creds   user_len=9  has_at=no  user_ws=no  pass_len=21  pass_ws=no  pass_newline=no  user_case=alllower
50WEBS creds        user_len=9  has_at=no  user_ws=no  pass_len=21  pass_ws=no  pass_newline=no  user_case=alllower
TDOTEVENT creds     user_len=9  has_at=no  user_ws=no  pass_len=21  pass_ws=no  pass_newline=no  user_case=alllower
GODADDY creds       user_len=22 has_at=yes user_ws=no  pass_len=21  pass_ws=no  pass_newline=no  user_case=alllower
```

`TDOTEVENT` has the **same shape** as `50WEBS`, which the deploy action accepts, and it authenticates via
lftp in the same run. So a mangled username/password is ruled out.

## What is left

The host **string** the step passes as `server:`. A value carrying a scheme, a trailing slash, a port or a
space would be harmless to lftp (which parses it) and fatal to an action that composes its own connection
string - and it is the only input still unexamined.

## Change

The shape step now also reports `host_len, has_scheme, has_slash, has_colon, has_space, has_dot` for
`FTP_HOST`, `FTP_SERVER_50WEBS` and `FTP_SERVER_TDOTEVENT`. No values are printed.

`yaml.safe_load` parses; the shape step's env carries all eleven keys; `bash -n` clean on the extracted body.

## Note on my own process

Two earlier attempts at this patch targeted the wrong `env:` block (the matrix step has an identical
`U_TE:` line) and one was cut from a stale `origin/main`. Both were reverted from git and re-applied by
index rather than by first-match string replacement.
