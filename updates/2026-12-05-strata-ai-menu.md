# Strata local-model entries in `ai_menu.sh` (2026-12-05)

## What was missing

`tools/ai_menu.sh` could launch the AI coding CLIs and a handful of repo
scripts, but it knew nothing about the Strata local-model install on this box.
Reaching a local model meant remembering the CLI's own incantations by hand:

- `strata models list --json --installed` and then hand-picking a
  `source_config` path,
- `strata serve --profile <json> --port <n>` with the port chosen manually and
  no warning when the profile's port was already taken,
- `strata status --url …` against a port you had to discover by reading
  `ps`,
- and the isolated Qwen4 Ultra install under `~/strata-qwen4-isolated`, which
  must **never** be launched through the shared `strata` binary or with the
  shared environment.

Two failure modes were live: launching Qwen4 from the shared control binary
(mutates/blends the shared install), and launching a second `serve` for the
same profile on an occupied port.

## What changed

| File | Change |
|------|--------|
| `tools/strata_ai_menu.sh` (new, 464 lines) | Model selection + `serve`; installed-model listing with honest compatibility status; server discovery via `/proc/*/cmdline` for both `strata serve` and `<install>/control/serve/server.py --engine strata`; isolated Qwen4 plan/launch path. |
| `tools/ai_menu.sh` | Four new repo-command keys (`strata`, `strata-models`, `strata-status`, `strata-qwen4`), plus a 5th `PROJECT_CMDS` field so an entry can pass a default sub-command (`models` / `status` / `qwen4`) before the user's own args. Also fixed the header so it describes what the menu now does. |
| `tests/test_strata_ai_menu.py` (new, 370 lines) | 17 hermetic tests. A fake `strata` executable is injected via `STRATA_BIN`, so no model files, network, GPU, or real Strata install are needed. |

Safety behaviour now enforced in code rather than by convention:

- Qwen4 is refused unless it is the **isolated** profile under
  `STRATA_QWEN4_ROOT`; the shared binary is never used for it.
- The isolated launch validates the profile against the root (`--model`,
  `--ple-gguf`, tokenizer, `cwd`, `log`, component paths all inside the root),
  requires control >= 0.2.26, and runs `doctor --components` before serving.
- Isolated execution uses `env -i` with `STRATA_*`/`XDG_*` pointed into the
  root, so `STRATA_ENGINE` and friends cannot leak in from the caller.
- Any launch asks for confirmation; if a `serve` process is already detected it
  asks again before starting a second one.
- An occupied profile port moves to the next free port in
  `[port, port+100]` instead of failing.

## Verification

Run from the repo root:

```bash
bash -n tools/ai_menu.sh && bash -n tools/strata_ai_menu.sh
bash tools/ai_menu.sh --list | tail -6      # 4 strata entries resolve to tools/strata_ai_menu.sh
/usr/bin/python3 -m pytest tests/test_strata_ai_menu.py -q
```

Result: both scripts parse; `--list` lists `strata`, `strata-models`,
`strata-status`, `strata-qwen4` as `available`; **17 passed**.

The same tree was pushed to `github.com/eltonaguiar/AI_MENU` (the standalone
backup of this script) and its 17 tests pass there too, which proves the
scripts do not depend on this repo's working tree.

## Known gaps

- ~~Qwen4 Ultra has never been generation-tested.~~ **Superseded 2026-12-05:**
  Qwen4 Ultra was launched through `strata-qwen4` and generated for real —
  `qwen4-35b-a3b-ultra`, 131072 context, ~52 tok/s, OpenAI endpoint on
  `http://127.0.0.1:8082/v1`, multi-turn tool calling intact. The menu still
  warns that the shared server may be using the same RAM/GPU before starting.
  `--plan` remains the way to inspect a launch without spending memory.
- `strata-status` only finds servers started as `strata serve` or via the
  installed `control/serve/server.py`; a server started under a different
  wrapper will not be discovered and the menu falls back to
  `strata launch --status`.
- The menu entries are repo-local: they resolve through `REPO_ROOT`, so running
  `tools/ai_menu.sh` outside a git checkout will report them as missing
  (pre-existing behaviour for every project command).
