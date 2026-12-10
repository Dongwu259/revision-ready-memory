#!/usr/bin/env python3
"""F1 分析：各条件的字段准确率 + cmp vs ctl_pad 的配对检验（按换边/不换边分层）。

用法：
  python3 f1_analyze.py runs/f1_flash.jsonl runs/f1_4b.jsonl runs/f1_17b.jsonl
"""
from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from pathlib import Path


def load(path: str) -> dict[str, dict[str, dict]]:
    out: dict[str, dict[str, dict]] = defaultdict(dict)
    for line in Path(path).open(encoding="utf-8"):
        r = json.loads(line)
        out[r["item_id"]][r["condition"]] = r
    return out


def pct(rows, key) -> float:
    return 100.0 * sum(bool(r[key]) for r in rows) / len(rows) if rows else float("nan")


def boot_ci(diffs, n=4000, seed=0):
    rng = random.Random(seed)
    m = len(diffs)
    means = sorted(sum(diffs[rng.randrange(m)] for _ in range(m)) / m for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n)]


def main() -> None:
    for path in sys.argv[1:]:
        data = load(path)
        conds = sorted({c for v in data.values() for c in v})
        backend = next(iter(next(iter(data.values())).values()))["backend"]
        print(f"\n=== {path} (backend={backend}, n={len(data)}) ===")
        print(f"{'cond':8s} {'n':>3s} {'all':>5s} {'hotel':>6s} {'total':>6s} {'stale':>6s}")
        for cond in conds:
            rows = [v[cond] for v in data.values() if cond in v]
            print(f"{cond:8s} {len(rows):3d} {pct(rows,'all_ok'):5.1f} {pct(rows,'hotel_ok'):6.1f} "
                  f"{pct(rows,'total_ok'):6.1f} {pct(rows,'stale'):6.1f}")

        if "cmp" not in conds or "ctl_pad" not in conds:
            continue
        print("\n-- 配对：cmp vs ctl_pad（all_ok）--")
        for label, keep in (("all", lambda i: True),
                            ("switch", lambda i: data[i]["cmp"]["switch"]),
                            ("stay", lambda i: not data[i]["cmp"]["switch"])):
            ids = [i for i in data if keep(i) and "cmp" in data[i] and "ctl_pad" in data[i]]
            wins = sum(data[i]["cmp"]["all_ok"] and not data[i]["ctl_pad"]["all_ok"] for i in ids)
            losses = sum(data[i]["ctl_pad"]["all_ok"] and not data[i]["cmp"]["all_ok"] for i in ids)
            d = [100.0 * (bool(data[i]["cmp"]["all_ok"]) - bool(data[i]["ctl_pad"]["all_ok"])) for i in ids]
            lo, hi = boot_ci(d)
            print(f"{label:7s} n={len(ids):3d} cmp {pct([data[i]['cmp'] for i in ids],'all_ok'):5.1f} "
                  f"vs pad {pct([data[i]['ctl_pad'] for i in ids],'all_ok'):5.1f} "
                  f"| W/L={wins}/{losses} Δ={sum(d)/len(d):+5.1f} [{lo:+.1f},{hi:+.1f}]")


if __name__ == "__main__":
    main()
