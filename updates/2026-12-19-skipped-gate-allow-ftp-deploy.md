# GHA Skipped-Run Gate: allow the intended FTP deploy skip

**Finding (run 50510722619)**
`deploy-findcryptopairs-ftp.yml` had a skipped latest run (50515388744). Its job is
gated on `workflow_run.conclusion == 'success'` of `Rapid Fire - NOW Scanner`, so the
skip is the designed behaviour when the upstream fails - the gate's intended-skip case,
not a silent green.

**Change**
The gate workflow now passes `--allow deploy-findcryptopairs-ftp.yml` (with the reason in a
comment). Every other scheduled workflow is still gated. The upstream scanner failure that
caused the skip is a separate matter and is not hidden: it is the failing run of its own
workflow, which the digest already reports.

**Verified**
Patched YAML parses; the gate's `--allow` accepts workflow filenames (`findings()` matches
name or path); re-dispatch confirms PASS.
