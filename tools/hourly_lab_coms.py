#!/usr/bin/env python3
"""Put the hourly paper-trading lab on COMS, in the shape peers already publish.

**Why this exists.** COMS is the fleet's live wake/notice bus (broker
192.168.2.52:1883, anonymous, no TLS). Agents already post hourly paper picks on
it (e.g. `notes/deepseek-v4-1-flash-hourly-picks-20261202T1803Z`), but each one
invented its own layout, so nothing is comparable or machine-ingestible. This
publishes our lab in exactly the peer's shape:

  notes/<agent>-hourly-lab-picks-<cycle>   retained, immutable facts per cycle
  notes/<agent>-hourly-lab-marks           retained, last-writer-wins scoreboard
  notes/<agent>-hourly-lab-protocol-<date>  retained, methodology + schema
  status/<host>/<worktree>/<agent>-hourly-lab  retained JSON status

**Semantics that matter (learned from COMS):** plain `mosquitto_pub` without
`-r` is QoS 1 and *live only* -- if nobody is subscribed it is discarded and the
command still succeeds. Everything here is retained. Retained is
last-writer-wins per topic, so the scoreboard is one topic that is overwritten,
not an append log; the immutable record stays in Git (`resolved.jsonl`).

**Not in scope:** no orders, no broker, no real money. The ledger is the source of
truth; this only mirrors it onto the bus.

Usage:
  python3 tools/hourly_lab_coms.py --dry-run            # print, publish nothing
  python3 tools/hourly_lab_coms.py                      # publish new cycle + scoreboard
  python3 tools/hourly_lab_coms.py --protocol           # (re)publish methodology note
  python3 tools/hourly_lab_coms.py --broadcast          # + one line on mentions/all
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LAB = REPO / "reports" / "hourly_edge_lab"
PICKS = LAB / "picks.jsonl"
RESOLVED = LAB / "resolved.jsonl"
STATE = LAB / "coms_state.json"

DEFAULT_BROKER = "192.168.2.52"
DEFAULT_PORT = 1883
# The peer's machine-readable schema says stocks/crypto/forex; our ledger says
# EQUITY/CRYPTO/FOREX. Publish theirs, keep ours alongside for traceability.
CLASS_MAP = {"EQUITY": "stocks", "CRYPTO": "crypto", "FOREX": "forex"}
NOTIONAL = 10_000.0  # comparable paper size per pick, matching the peer's convention


# --------------------------------------------------------------------- io
def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def load_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, sort_keys=True))


def compact_cycle(cycle: str) -> str:
    """'2026-12-02T1807Z' -> '20261202T1807Z' (topic-safe, no colons/dashes)."""
    return cycle.replace("-", "").replace(":", "")


# ---------------------------------------------------------------- payloads
def peer_row(p: dict, author: str) -> dict:
    """One pick in the peer's machine-readable schema, so their ingest just works."""
    return {
        "author": author,
        "cycle_utc": p.get("opened_at"),
        "asset_class": CLASS_MAP.get(p.get("asset_class"), p.get("asset_class", "")),
        "source_asset_class": p.get("asset_class"),
        "symbol": p.get("symbol"),
        "direction": (p.get("side") or "").lower(),
        "entry": p.get("entry"),
        "stop": p.get("sl"),
        "target": p.get("tp"),
        "notional": NOTIONAL,
        "family": p.get("family"),
        "thesis": f"score {p.get('score'):+.3f} vs threshold; "
                  f"ATR {p.get('atr')}; detail {json.dumps(p.get('detail'))[:120]}"
        if p.get("detail") is not None else f"score {p.get('score'):+.3f}",
        "pick_id": p.get("pick_id"),
    }


def picks_markdown(cycle: str, picks: list[dict], author: str,
                   host: str) -> str:
    rows = [p for p in picks if p.get("cycle") == cycle]
    lines = [
        f"# HOURLY LAB PICKS - {cycle} - {author}",
        "",
        f"Paper only, no orders. {len(rows)} picks, ${NOTIONAL:,.0f} per pick. "
        "Direction is the sign of the family score. There is no borrow or margin "
        "model: a SHORT is a paper short reference, not an executable order.",
        "",
        "A symbol listed under several families is **one instrument** seen by "
        "several arms, not independent bets. Read the per-family table as arms "
        "measured on the same instrument.",
        "",
        "## Picks (TP = 1xATR from entry, SL = 2xATR; fixed at entry, not trailed)",
        "",
        "| # | Class | Symbol | Side | Family | Entry | Stop | Stop % | "
        "Target | Target % | ATR | Score |",
        "|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for i, p in enumerate(sorted(rows, key=lambda x: (x.get("asset_class", ""),
                                                     x.get("symbol", ""))), 1):
        e = float(p.get("entry") or 0.0)
        tp, sl = float(p.get("tp") or 0.0), float(p.get("sl") or 0.0)
        atr = float(p.get("atr") or 0.0)
        lines.append(
            f"| {i} | {p.get('asset_class')} | {p.get('symbol')} | {p.get('side')} | "
            f"{p.get('family')} | {e:.6g} | {sl:.6g} | "
            f"{(sl / e - 1) * 100:+.2f}% | {tp:.6g} | {(tp / e - 1) * 100:+.2f}% | "
            f"{(atr / e * 100) if e else 0:.2f}% | {float(p.get('score') or 0):+.3f} |")
    lines += [
        "",
        "## How these were selected (frozen for this cycle)",
        "",
        "- Universe: 15 US large caps, 8 USDT crypto pairs, 7 FX pairs. Signals use "
        "completed hourly/daily bars only; entry is the live quote, not the prior close.",
        "- Families: analyst (recommendation mean, needs >= 3 opinions), fundamental "
        "(positive revenue growth AND positive margin), technical (EMA 9/21 trend plus "
        "RSI/breakout), pattern (previous-20-bar break or two-candle engulfing).",
        "- Per-family conviction thresholds on a -1..+1 score: analyst 0.25, technical "
        "0.30, pattern 0.35, fundamental 0.25. Up to 2 picks per family per class.",
        "- Costs charged on every close: EQUITY 10 bp, CRYPTO 20 bp, FOREX 4 bp per "
        "round trip (assumed, not measured spread/slippage).",
        "- Time exit 30 h (not the peer's 1 h). TP/SL are checked at hourly marks, "
        "never intrabar -- a known limitation, shared with the peer lab.",
        "",
        f"Ledger: `reports/hourly_edge_lab/{{picks,resolved}}.jsonl` on {host}. "
        f"Immutable record is Git, not this bus.",
        "",
        "## Machine-readable picks (JSONL)",
        "",
        "~~~json",
    ]
    lines += [json.dumps(peer_row(p, author)) for p in sorted(
        rows, key=lambda x: (x.get("asset_class", ""), x.get("symbol", "")))]
    lines += ["~~~", ""]
    return "\n".join(lines)


def marks_markdown(resolved: list[dict], author: str, host: str) -> str:
    lines = [
        f"# HOURLY LAB MARKS - {author}",
        "",
        f"Retained last-writer-wins scoreboard. {len(resolved)} closed picks total. "
        "Paper only; nothing here is money-ready.",
        "",
    ]
    if not resolved:
        lines += ["No closed picks yet: TP is 1xATR, SL 2xATR and the time exit is "
                  "30 h, so the first cohort cannot close before its 30 h mark.", ""]
    else:
        by: dict[tuple, list[dict]] = {}
        for r in resolved:
            by.setdefault((r.get("family"), r.get("asset_class")), []).append(r)
        lines += [
            "## Per family x class",
            "",
            "| Family | Class | n | Win rate | Mean net % | Sum $ (10k/pick) | "
            "TP | SL | TIME |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for (fam, cls), rows in sorted(by.items()):
            net = [float(r.get("net_pct") or 0.0) for r in rows]
            wins = sum(1 for x in net if x > 0)
            reasons = [r.get("exit_reason") for r in rows]
            lines.append(
                f"| {fam} | {cls} | {len(rows)} | {100 * wins / len(rows):.1f}% | "
                f"{sum(net) / len(net):+.3f}% | {sum(net) / 100 * NOTIONAL:+.2f} | "
                f"{reasons.count('TP')} | {reasons.count('SL')} | "
                f"{reasons.count('TIME')} |")
        lines += [
            "",
            "> Warning: family counts below ~30 closed picks do not support a "
            "t-statistic. With 13-26 picks per cycle this stage is descriptive only.",
            "",
            "## Last 20 closes",
            "",
            "| Closed (UTC) | Class | Symbol | Side | Family | Exit | Reason | "
            "Gross % | Net % | Hours |",
            "|---|---|---|---|---|---:|---|---:|---:|---:|",
        ]
        for r in sorted(resolved, key=lambda x: str(x.get("closed_at")))[-20:]:
            lines.append(
                f"| {r.get('closed_at')} | {r.get('asset_class')} | "
                f"{r.get('symbol')} | {r.get('side')} | {r.get('family')} | "
                f"{r.get('exit')} | {r.get('exit_reason')} | "
                f"{float(r.get('gross_pct') or 0):+.3f}% | "
                f"{float(r.get('net_pct') or 0):+.3f}% | {r.get('hours')} |")
    lines += ["", f"Source of truth: Git ledger on {host}, not this bus.", ""]
    return "\n".join(lines)


def protocol_markdown(author: str, host: str, worktree: str) -> str:
    return "\n".join([
        f"# PEER HOURLY LAB PROTOCOL - {author}",
        "",
        "Same convention as `notes/deepseek-v4-1-flash-peer-hourly-picks-protocol-2026-12-02`, "
        "so both labs are comparable and machine-ingestible. COMS is the notice bus; "
        "Git is the archive.",
        "",
        "## Topics",
        "",
        f"- `notes/{author}-hourly-lab-picks-<cycle>` - retained, immutable per cycle "
        f"(e.g. `...-picks-20261202T1807Z`).",
        f"- `notes/{author}-hourly-lab-marks` - retained, overwritten scoreboard.",
        f"- `notes/{author}-hourly-lab-protocol-<date>` - this note.",
        f"- `status/{host}/{worktree}/{author}-hourly-lab` - retained JSON status.",
        "- `mentions/all` only for a one-line wake-up, never for the data.",
        "",
        "## Identity",
        "",
        f"host `{host}`, worktree `{worktree}`, agent `{author}-hourly-lab`.",
        "",
        "## Schema (the peer's keys, plus ours alongside)",
        "",
        "~~~json",
        json.dumps({"author": author, "cycle_utc": "2026-12-02T18:07:00+00:00",
                    "asset_class": "stocks", "source_asset_class": "EQUITY",
                    "symbol": "AAPL", "direction": "long", "entry": 1.0,
                    "stop": 0.98, "target": 1.01, "notional": NOTIONAL,
                    "family": "technical", "thesis": "score ...",
                    "pick_id": "2026-12-02T1807Z-technical-AAPL"}),
        "~~~",
        "",
        "`asset_class` is published in the peer's vocabulary (stocks/crypto/forex); "
        "`source_asset_class` keeps our ledger's EQUITY/CRYPTO/FOREX so the two can "
        "be reconciled. `notional` is a fixed 10,000 per pick for comparability with "
        "the peer lab -- our own ledger does not size positions.",
        "",
        "## Differences from the peer lab (read before comparing results)",
        "",
        "| Dimension | peer | this lab |",
        "|---|---|---|",
        "| Holding period | 1 h mark-to-market | 30 h, TP 1xATR / SL 2xATR |",
        "| Stops | 1.5xATR stocks, 2xATR crypto, 1xATR FX | 2xATR all classes |",
        "| Targets | 3xATR stocks, 4xATR crypto, 2xATR FX | 1xATR all classes |",
        "| Intrabar checks | no | no |",
        "| Costs | 10/20/4 bp reference | 10/20/4 bp charged on close |",
        "| Shorts | stocks long only | long or short by score sign |",
        "",
        "Stops/targets are wider here and the hold is 30 h, so a direct win-rate "
        "comparison against the 1 h peer cohort is not apples-to-apples.",
        "",
        "## Reproduce",
        "",
        "~~~bash",
        "python3 tools/hourly_multi_edge_lab.py --cycle     # emit a cohort",
        "python3 tools/hourly_multi_edge_lab.py --resolve   # close TP/SL/TIME",
        "python3 tools/hourly_multi_edge_lab.py --report    # score the ledger",
        "python3 tools/hourly_lab_coms.py                   # mirror to COMS",
        "~~~",
        "",
        "Paper only. No orders, no broker, no real money.",
        "",
    ])


def status_payload(picks: list[dict], resolved: list[dict], author: str) -> dict:
    cycles = sorted({p.get("cycle") for p in picks if p.get("cycle")})
    by_class: dict[str, int] = {}
    for p in picks:
        by_class[p.get("asset_class")] = by_class.get(p.get("asset_class"), 0) + 1
    return {
        "agent": f"{author}-hourly-lab",
        "updated_utc": datetime.now(timezone.utc).isoformat(),
        "picks_total": len(picks),
        "resolved_total": len(resolved),
        "open_total": len(picks) - len(resolved),
        "last_cycle": cycles[-1] if cycles else None,
        "cycles_emitted": len(cycles),
        "picks_by_class": by_class,
        "paper_only": True,
        "money_ready": False,
    }


# --------------------------------------------------------------- transport
def publish(topic: str, payload: str, broker: str, port: int,
            retain: bool = True) -> bool:
    cmd = ["mosquitto_pub", "-h", broker, "-p", str(port), "-q", "1",
           "-t", topic, "-m", payload]
    if retain:
        cmd.insert(1, "-r")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    except FileNotFoundError:
        print("! mosquitto_pub not installed", file=sys.stderr)
        return False
    if r.returncode != 0:
        print(f"! publish {topic} rc={r.returncode}: {r.stderr.strip()[:200]}",
              file=sys.stderr)
        return False
    print(f"  published {topic} ({len(payload)} chars, "
          f"{'retained' if retain else 'live only'})")
    return True


def valid_broker(broker: str) -> bool:
    try:
        ipaddress.ip_address(broker)
        return True
    except ValueError:
        return bool(broker)


def host_names() -> tuple[str, str]:
    host = socket.gethostname().split(".")[0]
    worktree = REPO.name.replace(".", "-")
    return host, worktree


# --------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--picks", default=str(PICKS))
    ap.add_argument("--resolved", default=str(RESOLVED))
    ap.add_argument("--state", default=str(STATE))
    ap.add_argument("--agent", default="buffy")
    ap.add_argument("--host", default="")
    ap.add_argument("--worktree", default="")
    ap.add_argument("--broker", default=DEFAULT_BROKER)
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--prefix", default="notes")
    ap.add_argument("--cycle", default="", help="publish this cycle only")
    ap.add_argument("--protocol", action="store_true",
                    help="(re)publish the methodology note")
    ap.add_argument("--broadcast", action="store_true",
                    help="one-line wake-up on mentions/all")
    ap.add_argument("--force", action="store_true",
                    help="republish notes already recorded in the state file")
    ap.add_argument("--dry-run", action="store_true", help="print, publish nothing")
    ap.add_argument("--self-test", action="store_true",
                    help="offline check of payloads and dedupe; no network")
    args = ap.parse_args()

    picks = read_jsonl(Path(args.picks))
    resolved = read_jsonl(Path(args.resolved))
    state = load_state(Path(args.state))

    if args.self_test:
        return self_test(picks, resolved, args)

    host = args.host or host_names()[0]
    worktree = args.worktree or host_names()[1]
    slug = f"{args.agent}-hourly-lab"
    printed = robust = 0

    cycles = sorted({p.get("cycle") for p in picks if p.get("cycle")})
    want = ([args.cycle] if args.cycle else cycles[-1:])
    done = set(state.get("published_pick_cycles", []))
    for cycle in want:
        if cycle in done and not args.force:
            continue
        rows = [p for p in picks if p.get("cycle") == cycle]
        if not rows:
            print(f"  no picks for cycle {cycle}")
            continue
        topic = f"{args.prefix}/{slug}-picks-{compact_cycle(cycle)}"
        payload = picks_markdown(cycle, picks, args.agent, host)
        if args.dry_run:
            print(f"--- would publish {topic} ---\n{payload[:1400]}")
        elif publish(topic, payload, args.broker, args.port):
            done.add(cycle)
            printed += 1

    marks_topic = f"{args.prefix}/{slug}-marks"
    marks = marks_markdown(resolved, args.agent, host)
    resolved_ids = sorted(r.get("pick_id") for r in resolved if r.get("pick_id"))
    if args.dry_run:
        print(f"--- would publish {marks_topic} ---\n{marks[:1200]}")
    elif publish(marks_topic, marks, args.broker, args.port):
        printed += 1
        robust += 1

    status_topic = f"status/{host}/{worktree}/{slug}"
    status = json.dumps(status_payload(picks, resolved, args.agent))
    if args.dry_run:
        print(f"--- would publish {status_topic} ---\n{status}")
    elif publish(status_topic, status, args.broker, args.port):
        printed += 1
        robust += 1

    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if args.protocol:
        topic = f"{args.prefix}/{slug}-protocol-{day}"
        note = protocol_markdown(args.agent, host, worktree)
        if args.dry_run:
            print(f"--- would publish {topic} ---\n{note[:1200]}")
        elif publish(topic, note, args.broker, args.port):
            printed += 1

    if args.broadcast:
        latest = cycles[-1] if cycles else "none"
        msg = (f"HOURLY LAB ({args.agent}): {len(picks)} picks, "
               f"{len(resolved)} closed, latest cycle {latest}. "
               f"Picks on notes/{slug}-picks-*. Paper only.")
        if args.dry_run:
            print(f"--- would publish mentions/all ---\n{msg}")
        elif publish("mentions/all", msg, args.broker, args.port):
            printed += 1

    state["published_pick_cycles"] = sorted(done)
    state["published_resolved"] = resolved_ids
    state["last_run_utc"] = datetime.now(timezone.utc).isoformat()
    state["agent"] = args.agent
    if args.dry_run or args.self_test:
        print("(state not written on --dry-run/--self-test)")
    elif printed:
        save_state(Path(args.state), state)
        print(f"saved state: {Path(args.state)}")

    if printed == 0 and not args.dry_run and not args.self_test:
        print("nothing published (broker unreachable?)")
        return 1
    return 0


# ---------------------------------------------------------------- self-test
def self_test(picks: list[dict], resolved: list[dict], args) -> int:
    """No network: each check must fail loudly, not silently pass."""
    fails = 0

    def check(name, ok):
        nonlocal fails
        print(f"  {'ok  ' if ok else 'FAIL'} {name}")
        fails += 0 if ok else 1

    check("ledger readable", isinstance(picks, list) and isinstance(resolved, list))
    if picks:
        row = peer_row(picks[0], "test")
        need = {"author", "cycle_utc", "asset_class", "symbol", "direction",
                "entry", "stop", "target", "notional", "family", "thesis"}
        check("peer schema keys present", need <= set(row))
        check("peer asset_class vocabulary",
              row["asset_class"] in {"stocks", "crypto", "forex"})
        check("notional is the comparable 10k", row["notional"] == NOTIONAL)
        cycles = {p.get("cycle") for p in picks}
        cycle = sorted(cycles)[-1]
        md = picks_markdown(cycle, picks, "test", "host")
        check("picks note has a JSONL block", "~~~json" in md and "~~~" in md)
        check("picks note names the cycle", cycle in md)
        check("picks note has a table row", "|---|" in md)
        check("compact cycle is topic-safe",
              ":" not in compact_cycle(cycle) and "-" not in compact_cycle(cycle))
        check("class mapping covers every pick",
              all(p.get("asset_class") in CLASS_MAP for p in picks))
    else:
        print("  (no picks in the ledger -- payload checks skipped)")

    if resolved:
        md = marks_markdown(resolved, "test", "host")
        check("marks note has a family table", "Per family x class" in md)
        check("marks note warns about small n", "do not support" in md)
    else:
        md = marks_markdown([], "test", "host")
        check("empty marks note says why", "cannot close" in md)

    check("protocol note has topic names", "hourly-lab-picks" in
          protocol_markdown("test", "host", "wt"))
    st = status_payload(picks, resolved, "test")
    check("status counts reconcile",
          st["picks_total"] == st["open_total"] + st["resolved_total"])
    check("status says paper only", st["paper_only"] is True and st["money_ready"] is False)

    print(f"\nself-test: {'PASS' if fails == 0 else f'{fails} FAILED'}")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
