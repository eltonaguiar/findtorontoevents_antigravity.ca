#!/usr/bin/env python3
"""Per-session size / token report for opencode's session database.

Why: opencode has no way to see how big a conversation is before you resume it
(upstream issue #69767). On 2026-12-10 this DB held 839 sessions / 609 MB, and the
four largest were 2.4M-3.6M input tokens each - resuming one of those is effectively
unusable, and nothing warned about it beforehand. This prints the missing column.

Read-only: opens the DB with mode=ro, never writes, never touches a session.

Columns:
  TOK_IN    tokens_input   (this is the number that matters for context cost)
  TOK_OUT   tokens_output
  REASON    tokens_reasoning
  COST      session cost
  MSGS      rows in session_message
  PARTS     rows in session_part
  PAYLOAD   summed length of session_part.data (the actual stored text, MB)
  FLAG      "!" when TOK_IN is at/over --context, "~" when over half of it

Usage:
  python bin/opencode-session-report.py                  # top 20 by input tokens
  python bin/opencode-session-report.py --top 40
  python bin/opencode-session-report.py --sort size       # by stored payload
  python bin/opencode-session-report.py --sort recent
  python bin/opencode-session-report.py --min-payload 1   # only >= 1 MB
  python bin/opencode-session-report.py --context 128000  # your model's window
  python bin/opencode-session-report.py --json
  python bin/opencode-session-report.py --all             # no TOP-N cut
"""
import json
import os
import sqlite3
import sys
from datetime import datetime

DB = os.path.expanduser(r"~/.local/share/opencode/opencode.db")


def arg(name, default):
    if f"--{name}" in sys.argv:
        i = sys.argv.index(f"--{name}")
        if i + 1 < len(sys.argv) and not sys.argv[i + 1].startswith("--"):
            v = sys.argv[i + 1]
            try:
                return type(default)(v)
            except ValueError:
                return v
        return True
    return default


def pretty_model(raw):
    if not raw:
        return "-"
    try:
        d = json.loads(raw)
        mid = d.get("id") or d.get("modelID") or ""
        prov = d.get("providerID") or ""
        return f"{prov}/{mid}" if prov else str(mid)
    except Exception:
        return str(raw)[:24]


def ts(ms):
    try:
        return datetime.fromtimestamp(ms / 1000).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return "-"


def main():
    if not os.path.exists(DB):
        print(f"missing db: {DB}")
        return 2
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=15)
        cur = con.cursor()
    except Exception as e:
        print(f"cannot open {DB} read-only: {e}")
        return 2

    top = arg("top", 20)
    if "--all" in sys.argv:
        top = 10 ** 9
    sort = arg("sort", "tokens")
    context = arg("context", 1048576)
    min_payload = arg("min_payload", 0.0)

    order = {
        "tokens": "tok_in desc",
        "size": "payload desc",
        "recent": "s.time_updated desc",
        "cost": "cost desc",
    }.get(sort, "tok_in desc")

    sql = f"""
    select s.id, s.title, s.time_updated, s.directory, s.model,
           coalesce(s.tokens_input,0)   as tok_in,
           coalesce(s.tokens_output,0)  as tok_out,
           coalesce(s.tokens_reasoning,0) as reason,
           coalesce(s.cost,0)           as cost,
           (select count(*) from session_message m where m.session_id = s.id) as msgs,
           -- parts/payload live in session_part for V2 sessions and in the legacy
           -- `part` table for older ones; a session can have rows in one, the other,
           -- or both, so count both. Reading only session_part reported 0 for every
           -- pre-V2 session even though the rows existed in `part`.
           (select count(*) from session_part p where p.session_id = s.id)
         + (select count(*) from part p2 where p2.session_id = s.id) as parts,
           (select coalesce(sum(length(p.data)),0) from session_part p where p.session_id = s.id)
         + (select coalesce(sum(length(p2.data)),0) from part p2 where p2.session_id = s.id) as payload
    from session s
    order by {order}
    limit ?
    """
    rows = cur.execute(sql, (top,)).fetchall()
    out = []
    for r in rows:
        (sid, title, upd, directory, model, tok_in, tok_out, reason, cost,
         msgs, parts, payload) = r
        mb = payload / 1048576
        if mb < min_payload:
            continue
        flag = "!" if tok_in >= context else ("~" if tok_in >= context / 2 else "")
        out.append({
            "id": sid, "title": (title or "(untitled)"), "updated": ts(upd),
            "directory": directory, "model": pretty_model(model),
            "tokens_in": tok_in, "tokens_out": tok_out, "reasoning": reason,
            "cost": round(cost or 0, 4), "messages": msgs, "parts": parts,
            "payload_mb": round(mb, 2), "flag": flag,
        })

    if arg("json", False):
        print(json.dumps(out, indent=2))
        return 0

    db_mb = os.path.getsize(DB) / 1048576
    print(f"db {DB}")
    print(f"{db_mb:.0f} MB | {len(out)} session(s) shown, sorted by {sort} | context {context:,}\n")
    hdr = f"{'!':1} {'TOK_IN':>10} {'TOK_OUT':>8} {'REASON':>8} {'COST':>7} {'MSGS':>5} {'PARTS':>6} {'PAYLOAD':>8}  {'UPDATED':16} TITLE"
    print(hdr)
    print("-" * len(hdr))
    for s in out:
        print(f"{s['flag']:1} {s['tokens_in']:>10,} {s['tokens_out']:>8,} {s['reasoning']:>8,} "
              f"{s['cost']:>7.3f} {s['messages']:>5,} {s['parts']:>6,} {s['payload_mb']:>7.2f}M  "
              f"{s['updated']:16} {s['title'][:44]}")

    total_tok = sum(s["tokens_in"] for s in out)
    over = [s for s in out if s["flag"] == "!"]
    print(f"\nsum of TOK_IN shown : {total_tok:,}")
    print(f"at/over context     : {len(over)} session(s)" + (f" -> {', '.join(s['id'][:16] for s in over[:5])}" if over else ""))
    if over:
        print("These cannot be resumed usefully. Start a new session instead of continuing them.")
    print("\nlegend: ! = at/over context window, ~ = over half of it, PAYLOAD = stored part text")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
