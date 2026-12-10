#!/usr/bin/env python3
"""E12 读者：三种记忆（原始文本 / 机械台账 / 符号台账）+ 更正 → 最终答案。"""
from __future__ import annotations
import argparse, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for cand in (ROOT / "explore",):
    if cand.exists(): sys.path.insert(0, str(cand))

SYS = "你是一个严谨的数学助手。只给一个数字，不要解释。"
NUM = re.compile(r"-?\d[\d,\.]*")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e12/items.jsonl"))
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    from openai import OpenAI
    from run_interrupt import load_key
    client = OpenAI(api_key=load_key(), base_url="https://api.deepseek.com")
    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]

    def ask(q, mem, corr):
        prompt = f"题目：\n{q}\n\n记录：\n{mem}\n\n更正：{corr}\n\n按更正后的条件，最终答案是多少？只给一个数字。"
        r = client.chat.completions.create(model="deepseek-flash",
            messages=[{"role":"system","content":SYS},{"role":"user","content":prompt}],
            temperature=0.0, max_tokens=30, extra_body={"thinking":{"type":"disabled"}})
        return (r.choices[0].message.content or "").strip()

    def one(args_):
        it, key = args_
        mem = it[key]
        ans = ask(it["question"], mem, it["correction"])
        m = NUM.search(ans)
        got = m.group(0).replace(",", "") if m else None
        ok = got is not None and abs(float(got) - float(it["gold"])) < 1e-6
        return {"id": it["id"], "mem": key, "ok": ok, "got": got, "gold": it["gold"]}

    jobs = [(it, k) for it in items for k in ("raw", "ledger_mech", "ledger_sym")]
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        rows = list(ex.map(one, jobs))
    for k in ("raw", "ledger_mech", "ledger_sym"):
        rs = [r for r in rows if r["mem"] == k]
        print(f"{k:12s} n={len(rs)} acc={100*sum(r['ok'] for r in rs)/len(rs):.0f}")
    with open("e12/read.jsonl", "w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")

if __name__ == "__main__":
    main()
