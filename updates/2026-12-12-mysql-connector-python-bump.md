# mysql-connector-python 8.4.0 -> 9.1.0

## What was wrong

`alpha_engine/validation/bayes/requirements.txt` pinned
`mysql-connector-python==8.4.0`. Dependabot reports GHSA-hgjp-83m4-h4fj (high) on it.
The first patched version is 9.1.0.

## What changed

One line: `8.4.0` -> `9.1.0`. No other pin touched.

## How it was checked

- The file was read back from the branch after the edit; the new pin is present.
- The rest of the file (pandas 2.2.2, numpy 2.0.0, cmdstanpy 1.2.4) is unchanged.

## Risk

The 8.x to 9.x jump is a major version. The connector API this folder uses is
`mysql.connector.connect(...)`, which is unchanged in 9.x. If a workflow installs
this file and fails, the cause will be visible in the install step, not at run time.

## Follow-up

Dependabot should close GHSA-hgjp-83m4-h4fj on its next scan.
