#!/usr/bin/env python3
"""Summarise a run_eval.py output file."""
from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

KEYS = ["t2_ok", "t3_ok", "t4_ok", "probe_ok", "cf_ok"]


def pct(rows, key):
    return 100.0 * sum(bool(r[key]) for r in rows) / len(rows)


def ctx_tokens(r):
    tr = r.get("trace") or []
    if len(tr) > 3 and tr[3].get("usage"):
        return tr[3]["usage"].get("prompt_tokens", 0)
    return 0


def main() -> None:
    path = Path(sys.argv[1])
    rows = [json.loads(line) for line in path.open(encoding="utf-8")]
    if not rows:
        raise SystemExit("empty")

    groups = defaultdict(list)
    for r in rows:
        groups[(r["domain"], r["condition"])].append(r)

    print(f"{'domain':9s} {'cond':9s} {'n':>3s} " +
          " ".join(f"{k.replace('_ok',''):>5s}" for k in KEYS) +
          f" {'ctx_tok':>8s} {'thought_ch':>10s}")
    print("-" * 78)
    for (dom, cond), rs in sorted(groups.items()):
        ctx = [ctx_tokens(r) for r in rs if ctx_tokens(r)]
        th = [r["thought_chars"] for r in rs]
        print(f"{dom:9s} {cond:9s} {len(rs):3d} " +
              " ".join(f"{pct(rs, k):5.0f}" for k in KEYS) +
              f" {(statistics.mean(ctx) if ctx else 0):8.0f} {statistics.mean(th):10.0f}")

    print("\n--- 汇总（跨域）---")
    for cond in sorted({r["condition"] for r in rows}):
        rs = [r for r in rows if r["condition"] == cond]
        ctx = [ctx_tokens(r) for r in rs if ctx_tokens(r)]
        print(f"{cond:9s} n={len(rs):3d}  " +
              "  ".join(f"{k.replace('_ok','')}={pct(rs, k):.0f}" for k in KEYS) +
              f"  ctx≈{statistics.mean(ctx) if ctx else 0:.0f} tok")

    print("\n--- T7 前提变更 ---")
    rows_u = [r for r in rows if r.get("update_ok") is not None]
    for cond in sorted({r["condition"] for r in rows_u}):
        rs = [r for r in rows_u if r["condition"] == cond]
        ok = 100.0 * sum(bool(r["update_ok"]) for r in rs) / len(rs)
        stale = 100.0 * sum(bool(r["update_stale"]) for r in rs) / len(rs)
        print(f"{cond:9s} n={len(rs):3d}  update_ok={ok:.0f}  stale={stale:.0f}")

    print("\n--- 配对差（kept − dropped，同题）---")
    by_item = defaultdict(dict)
    for r in rows:
        by_item[r["item_id"]][r["condition"]] = r
    for a, b in [("kept", "dropped"), ("kept", "doc_kept")]:
        pairs = [(v[a], v[b]) for v in by_item.values() if a in v and b in v]
        if not pairs:
            continue
        for k in ("probe_ok", "cf_ok", "t4_ok"):
            d = [100.0 * (bool(x[k]) - bool(y[k])) for x, y in pairs]
            print(f"{a} vs {b:9s} {k.replace('_ok',''):5s} "
                  f"Δ={statistics.mean(d):+5.1f} pt (n={len(pairs)})")


if __name__ == "__main__":
    main()
