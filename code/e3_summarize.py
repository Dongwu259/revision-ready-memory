#!/usr/bin/env python3
"""把 E3 测试集的 trace 压成 90 字摘要（自由文本基线）。"""
from __future__ import annotations
import argparse, json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "explore"))
PROMPT = """把下面这段推导压缩成不超过 90 个汉字的摘要，必须保留所有数字与最终结论，不要解释。
直接输出摘要正文。

推导：
{thought}"""

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e3/test.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("e3/summaries.jsonl"))
    args = ap.parse_args()
    from openai import OpenAI
    from run_interrupt import load_key
    client = OpenAI(api_key=load_key(), base_url="https://api.deepseek.com")
    rows = [json.loads(l) for l in args.items.open(encoding="utf-8")]

    def one(r):
        thought = r["prompt"].split("推导：\n", 1)[1].split("\n\n按下面字段", 1)[0]
        resp = client.chat.completions.create(
            model="deepseek-flash", messages=[{"role": "user", "content": PROMPT.format(thought=thought)}],
            temperature=0.0, max_tokens=200, extra_body={"thinking": {"type": "disabled"}})
        return {"id": r.get("id", str(rows.index(r))), "summary": (resp.choices[0].message.content or "").strip()}

    with ThreadPoolExecutor(max_workers=8) as ex:
        out = list(ex.map(one, rows))
    with args.out.open("w") as fh:
        for x in out: fh.write(json.dumps(x, ensure_ascii=False) + "\n")
    print("wrote", len(out))

if __name__ == "__main__":
    main()
