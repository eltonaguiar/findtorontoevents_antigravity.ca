#!/usr/bin/env python3
"""Replace the stale '1M did not answer' paragraph on both tier pages with the verified result."""
import pathlib
import sys

OLD = (
    "  (38.8 min, ~237 tokens/s prompt eval, 392 tokens out). The full 1M-token needle was then attempted and <b>did not answer</b>:\n"
    "  prompt eval reached <b>829,952 of 1,048,576 tokens</b> (80%, ~156 tok/s) when the 90-minute client timeout fired and the server\n"
    "  cancelled the task, so <b>518k is the deepest verified depth</b>; 1M-depth retrieval is not claimed."
)
NEW = (
    "  (38.8 min, ~237 tokens/s prompt eval, 392 tokens out). The full 1M-token needle then <b>passed</b>: <b>1,036,885 prompt tokens</b>\n"
    "  prefilled in 8,346 s (~124 tok/s) and the planted passphrase came back as <code>ZEPHYR-9142</code>, so <b>1M-depth retrieval\n"
    "  is verified</b> at the full declared context."
)

for repo in ("/tmp/BROKENMERMAIDTEST", "/tmp/AIModelBenchmarks"):
    p = pathlib.Path(repo) / "local-models-by-tier.html"
    h = p.read_text()
    if NEW.split("\n")[0] in h:
        print(f"already patched {p}")
        continue
    if OLD not in h:
        print(f"ERROR: anchor missing in {p}")
        sys.exit(1)
    p.write_text(h.replace(OLD, NEW, 1))
    print(f"patched {p}")
