#!/usr/bin/env python3
"""E12 4B 读者：三种记忆 + 更正 → 最终答案。"""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for cand in (ROOT / "explore", ROOT.parent / "eval", ROOT / "eval", ROOT / "code" / "eval"):
    if cand.exists(): sys.path.insert(0, str(cand))
SYS = "你是一个严谨的数学助手。只给一个数字，不要解释。"
NUM = re.compile(r"-?\d[\d,\.]*")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e12/items.jsonl"))
    ap.add_argument("--model", default="/train/dwphoto/dual-stream/models/Qwen3-4B")
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--out", type=Path, default=Path("e12/read4b.jsonl"))
    args = ap.parse_args()
    from lp_local import LocalLM
    lm = LocalLM(args.model)
    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    jobs, meta = [], []
    for it in items:
        for k in ("raw", "ledger_mech", "ledger_sym"):
            prompt = f"题目：\n{it['question']}\n\n记录：\n{it[k]}\n\n更正：{it['correction']}\n\n按更正后的条件，最终答案是多少？只给一个数字。"
            jobs.append([{"role":"system","content":SYS},{"role":"user","content":prompt}])
            meta.append((it, k))
    outs = lm.chat_batch(jobs, 30, args.bs)
    rows = []
    for (it, k), ans in zip(meta, outs):
        m = NUM.search(ans)
        got = m.group(0).replace(",", "") if m else None
        ok = got is not None and abs(float(got) - float(it["gold"])) < 1e-6
        rows.append({"id": it["id"], "mem": k, "ok": ok, "got": got, "gold": it["gold"]})
    with args.out.open("w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    for k in ("raw", "ledger_mech", "ledger_sym"):
        rs = [r for r in rows if r["mem"] == k]
        print(f"{k:12s} n={len(rs)} acc={100*sum(r['ok'] for r in rs)/len(rs):.0f}")

if __name__ == "__main__":
    main()
