#!/usr/bin/env python3
"""E12：自然 trace 小规模验证（GSM8K）。

对每题：改一个数字（+3）→ flash 解更正后题目得 gold（并用原题校验它解得出原答案）；
三种记忆：原始解题文本 / 机械台账（value-based 链）/ 符号台账（flash 把每步写成 v 或题目量的函数）。
"""
from __future__ import annotations
import argparse, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for cand in (ROOT / "explore",):
    if cand.exists(): sys.path.insert(0, str(cand))

ANN = re.compile(r"<<([^<>]+?)=([^<>]+?)>>")
NUM = re.compile(r"\d[\d,]*")
SYS = "你是一个严谨的数学解题助手。只输出要求的格式。"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, default=Path("e12/gsm8k_test.jsonl"))
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--out", type=Path, default=Path("e12/items.jsonl"))
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    from openai import OpenAI
    from run_interrupt import load_key
    client = OpenAI(api_key=load_key(), base_url="https://api.deepseek.com")

    def chat(user, max_tokens=400):
        r = client.chat.completions.create(model="deepseek-flash",
            messages=[{"role":"system","content":SYS},{"role":"user","content":user}],
            temperature=0.0, max_tokens=max_tokens, extra_body={"thinking":{"type":"disabled"}})
        return (r.choices[0].message.content or "").strip()

    rows = [json.loads(l) for l in args.source.open(encoding="utf-8")][:200]
    picked = []
    for r in rows:
        m = re.search(r"####\s*(-?[\d,\.]+)", r["answer"])
        if not m: continue
        nums = [n for n in NUM.findall(r["question"]) if n not in ("0","1")]
        if not nums: continue
        old = nums[0]
        try: new = str(int(old.replace(",","")) + 3)
        except ValueError: continue
        mod = re.sub(rf"(?<![\d.]){re.escape(old)}(?![\d.])", new, r["question"], count=1)
        if mod == r["question"]: continue
        picked.append({"id": len(picked), "question": r["question"], "answer": r["answer"],
                       "old": old, "new": new, "mod_question": mod,
                       "orig_final": m.group(1).replace(",","")})
        if len(picked) >= args.n: break

    def gold_one(it):
        q = (f"请解这道题，只输出最后答案（数字）：\n{it['mod_question']}")
        g = chat(q, 120)
        m = re.search(r"-?\d[\d,\.]*", g)
        return (it["id"], m.group(0).replace(",","") if m else None)

    def orig_ok(it):
        g = chat(f"请解这道题，只输出最后答案（数字）：\n{it['question']}", 120)
        m = re.search(r"-?\d[\d,\.]*", g)
        return m is not None and abs(float(m.group(0).replace(',','')) - float(it["orig_final"])) < 1e-6

    def ledger_one(it):
        q = ("把下面的解题过程改写成显式台账：每行 `vK=算式=数值`，"
             "算式里只能用题目给出的量、数字和前面出现过的 v；不要解释。\n\n题目：\n" + it["question"] + "\n\n解答：\n" + it["answer"].split("####")[0])
        return (it["id"], chat(q, 400))

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        golds = dict(ex.map(gold_one, picked))
        oks = list(ex.map(orig_ok, picked))
        syms = dict(ex.map(ledger_one, picked))
    out = []
    for it, ok in zip(picked, oks):
        if not ok or not golds.get(it["id"]): continue
        raw = re.sub(r"<<[^<>]*>>", "", it["answer"].split("####")[0]).strip()
        anns = [(m.group(1), m.group(2)) for m in ANN.finditer(it["answer"])]
        mech = "\n".join(f"v{i}={e}={v}" for i, (e, v) in enumerate(anns, 1))
        it.update({"raw": raw, "ledger_mech": mech, "ledger_sym": syms.get(it["id"], ""),
                   "gold": golds[it["id"]], "correction": f"题目里的 {it['old']} 改为 {it['new']}。"})
        out.append(it)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as fh:
        for x in out: fh.write(json.dumps(x, ensure_ascii=False) + "\n")
    print("items", len(out), "of", len(picked))

if __name__ == "__main__":
    main()
