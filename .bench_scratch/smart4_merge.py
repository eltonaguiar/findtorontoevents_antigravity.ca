#!/usr/bin/env python3
"""Merge SMART3 (16) + SMART3X (5) + SMART4 (6) into one ranking.

SMART4 is the tie-break battery: it decomposes the two shared failure families
(py_expr_eval, long-context recall) into three independent probes each, so the
three configs that tied at 19/21 can be ranked on correctness.

  results/smart4_ranking.json   27-task ranking + SMART4-only tie-break
  stdout                        markdown tables for updates/*.md
"""
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
RESULTS = HERE / "results"

CONFIGS = [
    ("strata_linux_iq3_s_128k", "IQ3_S @128k", "0.1.72"),
    ("strata_linux_qwen4_ultra_mtp", "Qwen4 Ultra MTP", "q4_lite 0.1.74"),
    ("strata_linux_gyro_s_tq1_0", "Gyro-S TQ1_0", "0.1.72"),
    ("strata_linux_swift_iq2_xs", "Swift IQ2_XS", "0.1.72"),
]


def load(path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return None


def tasks_of(name, prefix):
    """Tasks by id; `<prefix>_<name>_retry.json` wins over the base file."""
    merged = {}
    for path in (RESULTS / f"{prefix}_{name}.json", RESULTS / f"{prefix}_{name}_retry.json"):
        data = load(path)
        if not data:
            continue
        for t in data.get("tasks") or []:
            merged[t["id"]] = t
    return merged


def main():
    rows = []
    for name, label, engine in CONFIGS:
        extra = tasks_of(name, "smart3x")
        base = {k: v for k, v in tasks_of(name, "smart3").items() if k not in extra}
        smart4 = tasks_of(name, "smart4")
        if not base:
            print(f"{label}: NO SMART3 RESULT ({name})")
            continue
        both = dict(base)
        both.update(extra)
        both.update(smart4)
        passed = sum(1 for t in both.values() if t.get("passed"))
        fails = sorted(tid for tid, t in both.items() if not t.get("passed"))
        s4_pass = sum(1 for t in smart4.values() if t.get("passed"))
        speed = load(RESULTS / f"speed_{name}.json") or {}
        rates = [r.get("tps_e2e") for r in speed.get("rows") or [] if r.get("tps_e2e")]
        rows.append({
            "name": name,
            "label": label,
            "engine": engine,
            "smart3": f"{sum(1 for t in base.values() if t.get('passed'))}/{len(base)}",
            "smart3x": (f"{sum(1 for t in extra.values() if t.get('passed'))}/{len(extra)}"
                        if extra else "not run"),
            "smart4": f"{s4_pass}/{len(smart4)}" if smart4 else "not run",
            "smart4_pct": round(100 * s4_pass / len(smart4), 1) if smart4 else None,
            "smart4_fails": sorted(tid for tid, t in smart4.items() if not t.get("passed")),
            "combined": f"{passed}/{len(both)}",
            "pct": round(100 * passed / len(both), 1),
            "fails": fails,
            "tps_mean": round(sum(rates) / len(rates), 1) if rates else None,
        })

    # Rank by total pass rate, then by the tie-break battery, then speed.
    rows.sort(key=lambda r: (-r["pct"], -(r["smart4_pct"] or 0), -(r["tps_mean"] or 0)))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    out = {"ranked_by": "combined pass rate, then SMART4 pass rate, then mean TPS",
           "configs": rows}
    (RESULTS / "smart4_ranking.json").write_text(json.dumps(out, indent=1))

    print("| # | config | SMART3 | SMART3X | SMART4 | combined | TPS | failed |")
    print("|---|---|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['rank']} | {r['label']} | {r['smart3']} | {r['smart3x']} | "
              f"{r['smart4']} | **{r['combined']}** ({r['pct']}%) | {r['tps_mean']} | "
              f"{', '.join(r['fails']) or '—'} |")
    print(f"\nwrote {RESULTS / 'smart4_ranking.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
