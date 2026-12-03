# Cursor "Storage Error" + Windows memory pressure (2026-12-03, win081g9oh)

## Symptom

Grok Build / Cursor dialog: "unable to open local storage ... Storage path:
`c:\Users\zerou\AppData\Roaming\Cursor\User\globalStorage\state.vscdb`".

## Verdict: the database is fine

Read-only checks with Cursor open:

- `select count(*) from ItemTable` -> 540 rows
- `pragma quick_check(1)` -> **ok**

The DB is not corrupt. The error is a **rename collision**, not a parse failure.

## Root cause

Cursor's own log (`%APPDATA%\Cursor\logs\20261203T094007\main.log`, 09:40:12-14):

```
[error] [uncaught exception in main]: Error: EBUSY: resource busy or locked,
        rename '...\User\globalStorage\state.vscdb' -> '...'
[error] StorageIPC#init: Unable to init application storage due to Error: EBUSY ...
```

Cursor renames `state.vscdb` on startup while another process holds it open. Three
contributors:

1. **Two Cursor installs share one data folder.** Both `product.json`
   `dataFolderName` = `.cursor`:
   - `C:\Program Files\cursor` -> version **3.33.17**
   - `C:\Users\zerou\AppData\Local\Programs\cursor` -> version **3.32.10**

   Either build reads/writes `%APPDATA%\Cursor\...`, so one can hold the file while the
   other renames it.

2. **A script made 11.6 GB copies of the DB into the same folder**, six times in eight
   minutes (temp scripts `cursor_patch_freellm.py`, `cursor_add_router_models.py`,
   `cursor_force_router.py`; each does `shutil.copy2(state.vscdb, ...bak-<tag>-<epoch>)`),
   and `cursor_force_router.py` starts with `taskkill /IM Cursor.exe /F`. A hard kill plus
   a copy of the live DB is exactly what produces the busy lock.

3. **Junk written into the reactive-storage row.** The live row now has:

   ```
   openAIBaseUrl: https://gx10-c9b9.tail11125f.ts.net/v1
   useOpenAIKey:  true
   composerModel: auto   cmdKModel: auto
   userAddedModels: [..., "auto", "auto:fast", "auto:more", "auto:reliable", "agnes-3.0-flash", "fusion", "deepseek-v4-pro"]
   ```

   `auto` / `auto:*` collide with Cursor's own Auto model, and Cursor does not read a
   base URL from this row (the Cursor Models UI owns it) — so the values are noise, and
   pinning `composerModel` to `auto` is wrong for this gateway.

   `%APPDATA%\Cursor\User\settings.json` also gained two invented keys and the gateway
   key in plaintext:

   ```
   "cursor.general.openAIBaseURL": "https://gx10-c9b9.tail11125f.ts.net/v1",
   "cursor.general.openAIAPIKey":  "freellmapi-...a79ec2700cc822"
   ```

   Those are not Cursor settings; remove them (the key belongs in
   `~/.config/freellmapi/env` on the GX10 box).

## Disk bloat (not the crash cause)

`C:\` has 147.9 GB free of 1,861.6 GB, but `%APPDATA%\Cursor\User\globalStorage`
holds **92.4 GB**:

| File | Size |
|---|---|
| `state.vscdb` (live) | 12,410,949,632 |
| `state.vscdb.bak-freellm-1796308379` | 12,407,250,944 |
| `state.vscdb.bak-freellm-1796308443` | 12,409,651,200 |
| `state.vscdb.bak-router-1796308646` | 12,409,769,984 |
| `state.vscdb.bak-router-1796308728` | 12,410,556,416 |
| `state.vscdb.bak-router-1796308774` | 12,410,556,416 |
| `state.vscdb.bak-router-1796308821` | 12,410,556,416 |
| `state.vscdb.corrupted.1771983137403` | 11,923,968,000 |

## Cleanup (order matters)

1. Quit **both** Cursor windows (File -> Exit), confirm `Get-Process Cursor` is empty.
   Do not `taskkill /F` — that is what set this off.
2. Delete the seven `.bak-*` copies and the Feb `.corrupted.*` file (they are copies, the
   live DB verifies `ok`). This returns the folder to ~12 GB.
3. Revert the two invented `cursor.general.*` keys in `settings.json` and delete the
   plaintext key from that file.
4. Uninstall or never launch the stale 3.32.10 build under
   `%LOCALAPPDATA%\Programs\cursor`; keep one Cursor install per machine.
5. Configure the gateway in **Settings -> Models** (base URL + key + custom model
   `agnes-3.0-flash`), not by patching `state.vscdb` or `settings.json`.
6. Start Cursor once, then verify a chat reply and that no new `EBUSY` appears in
   `%APPDATA%\Cursor\logs\<latest>\main.log`.

## Memory: what is actually holding RAM

63.7 GB total, 22.6 GB free at 09:45Z:

| Process | Commit | Note |
|---|---|---|
| `vmmemWSL` | ~20.98 GB | WSL2 VM, all distros **Stopped** — the VM keeps its memory. `.wslconfig` allows `memory=48GB`, `swap=32GB`, `sparseVHD=true`. `wsl --shutdown` releases it; consider `memory=24GB`. |
| `llama-server.exe` (Ollama) | ~7.64 GB | loaded `qwen3:4b` (3.4 GB, 100% GPU, "Stopping..."); `ollama stop qwen3:4b` frees it. |
| `Memory Compression` | 26.4 GB working set | symptom of the pressure above, not a process to kill. |
| 13x `Code.exe` (VS Code) | up to 573 MB each | includes port forwards 8000 / 11436. |
| 24x `chrome`, 18x `msedgewebview2`, 7x `DeepAI Code`, 4x `FreeLLMAPI`, 11x `python`, `Hermes Agent`, `opencode` | 70-500 MB each | many windows; close what you are not using. |

Disk and pagefile are healthy: pagefile 28 GB allocated, 6.3 GB peak.

## Verified after the WSL shutdown (09:47Z)

- RAM is back to **43.1 GB free of 63.7 GB** (15.6 GB at 09:40).
- `vmmemWSL` is gone; `UbuntuRecovered`, `Ubuntu` and `docker-desktop` are all
  Stopped; only `vmmemCmZygote` (819 MB private) remains.
- Cursor is up again with a new log dir `20261203T094144`: **no `EBUSY`, no
  `StorageIPC#init` failure**. The storage error is resolved.
- `qwen3:4b` (3.4 GB, 100 % GPU) is **Zoo Code's** model on this Windows box — do
  **not** run `ollama stop qwen3:4b`. It has a keep-alive countdown and `llama-server`
  is already down to 4,382 MB, so leave it to idle out or Zoo Code to keep warm.
- Still outstanding: 92.4 GB in `globalStorage` (six `.bak-*` plus the February
  `.corrupted` copy), now redundant because the live DB verified `ok`; and the two
  invented `cursor.general.*` keys with the plaintext gateway key in `settings.json`.

## Lesson

Never let a script copy or patch a running editor's 12 GB state DB, and never kill the
editor with `/F` to apply a settings change. Use the Models UI, one install per machine,
and keep DB backups out of `globalStorage`.
