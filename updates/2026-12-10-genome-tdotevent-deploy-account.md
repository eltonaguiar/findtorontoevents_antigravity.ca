# `genome-daily-pipeline`: the tdotevent deploy was re-uploading the same bytes, then failing

## What the three-attempt ladder actually did

Run `48505504322` (this cycle) exercised the ladder I made reachable in #1943:

| step | result |
|---|---|
| Deploy to findtorontoevents.ca (`FTP_*_50WEBS`) | **success** |
| Deploy to tdotevent.ca / try 1 (`FTP_*_TDOTEVENT`) | conclusion `success`, **outcome failure** (masked by `continue-on-error`) |
| Pause (300 s) | success |
| Deploy to tdotevent.ca / try 2 | **failure** - `FTPError: 530 Login authentication failed` |
| Pause before third (300 s) | **success** (previously *skipped* - the #1943 fix working) |
| Deploy / try 3 | **failure** - same 530 |

Three 530s over ~10 minutes, in a job whose *previous* step uploaded the same local directory to the same remote
directory with a different secret set.

## Why the ladder could not work

`ops-ftp-matrix` run `48518033662` logged in successfully with **all four** credential sets:

```
MAIN       OK  login works  ip=162.210.101.60
50WEBS     OK  login works  ip=162.210.101.60
TDOTEVENT  OK  login works  ip=162.210.101.60
GODADDY    OK  login works  ip=132.148.176.163
```

MAIN, 50WEBS and TDOTEVENT are the **same host**. The tdotevent step also declared
`server-dir: /findtorontoevents.ca/genome/` - identical to the 50webs step above it. So the ladder was:

- not recovering from an unknown flake (the account logs in fine), and
- re-deploying bytes that had already been deployed successfully seconds earlier,

while costing 600 s of `sleep` per failing run and turning the job red. It never once wrote to `tdotevent.ca`'s own
docroot, which is what its name promises.

## Fix

One step, on the account that works, to the directory the mirror actually uses:

```yaml
- name: Deploy to tdotevent.ca
  uses: SamKirkland/FTP-Deploy-Action@110f9186c050f71550953127052e77650219c287  # v4.4.0
  with:
    server: ${{ secrets.FTP_SERVER_50WEBS }}
    username: ${{ secrets.FTP_USERNAME_50WEBS }}
    password: ${{ secrets.FTP_PASSWORD_50WEBS }}
    local-dir: ./genome/
    server-dir: /tdotevent.ca/genome/
    protocol: ftps
```

That is the same host/account/protocol proven to work one step earlier, pointed at `/tdotevent.ca/genome/` - the layout
`audit-dashboard` uses to publish `/tdotevent.ca`.

Removed: three deploy steps, two `sleep 300` steps, all `FTP_*_TDOTEVENT` references. `deploy-to-ftp` now has two steps.

## Status

**Verification pending:** the workflow's deploy job runs after data-collection, permutation and scoring (~40 min). The
next run either shows both deploys green, or shows the new `Deploy to tdotevent.ca` failing - in which case the account is
fine and the *path* is wrong, which is a one-line correction rather than a credential problem.
