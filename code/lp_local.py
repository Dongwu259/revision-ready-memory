#!/usr/bin/env python3
"""在本地 GPU 上用 Qwen3-4B 复现 Latent Premise 的记忆格式对比（不依赖 API）。

流程与 benchmark/run_eval.py 一致，只是把 API 换成 transformers 批量生成，
并且**记忆也由同一个 4B 模型自己写**（summary / struct / cmp 三种），
这样测的是「4B 能否用比较型记忆」，不是「4B 读 flash 写的记忆」。

两段：
  --stage cf    T1 → 记忆 → t2/t3/t4/probe/cf
  --stage t7    记忆 → 前提变更 → 追问（不经过反事实，避免锚定）

用法：
  python3 lp_local.py --stage t7 --limit 4
  python3 lp_local.py --stage t7 --conditions kept,summary,struct,cmp --out runs/lp4b_t7.jsonl
  python3 lp_local.py --stage cf --conditions kept,cmp --out runs/lp4b_cf.jsonl
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

SYS = "你是一个严谨的助手。严格按照每轮要求的格式回答，不要展开，不要解释。"

SUMMARY_PROMPT = """下面是一段推导过程。请把它压缩成不超过 {limit} 个汉字的摘要。

硬性要求：
1. 必须保留推导中出现的所有数字（中间值和最终值）；
2. 必须保留最终结论；
3. 不要添加原文没有的解释，不要评价；
4. 直接输出摘要正文，不要任何前缀或标题。

推导：
{thought}"""

STRUCT_PROMPT = """下面是一段推导。请把它改写成「可重算的依赖笔记」：每行一个结论，格式为

<量名> = <算式>

硬性要求：
1. 算式里必须出现真正参与运算的数值，以及起约束作用的规则（上限、下限、min/max、层级对应的取值）；
2. 不要写解释、依据条款的叙述、评价；
3. 只保留「据此能重新算出结果」所需的最少内容；
4. 总长度不超过 {limit} 个字符；
5. 直接输出笔记正文，不要标题，不要代码块。

推导：
{thought}"""

CMP_PROMPT = """下面是一段推导。请把它改写成「可重算的依赖笔记」：每行一个结论，格式为

<量名> = <算式>（<比较结果>）

硬性要求：
1. 受上下限、档位约束的量，括号里写出比较结果和实际取的值，例如 `（650 > 450，取 450）`；
2. 算式里直接用数值，**不要**添加「上限」「实际价」「档位」这类标签；
3. 不要写解释；
4. 总长度不超过 {limit} 个字符；直接输出正文。

推导：
{thought}"""


def numbers(text: str) -> list[int]:
    text = text.translate(str.maketrans("０１２３４５６７８９", "0123456789"))
    out = []
    for m in re.findall(r"-?\d[\d,]*", text):
        try:
            out.append(int(m.replace(",", "")))
        except ValueError:
            pass
    return out


def _yesno(text: str):
    m = re.search(r"[是否]", text)
    if not m:
        return None
    if m.start() > 0 and text[m.start() - 1] == "不":
        return False
    return m.group() == "是"


def score(expect: dict, text: str) -> bool:
    kind = expect["kind"]
    if kind == "yesno":
        got = _yesno(text)
        return got is not None and got == expect["value"]
    if kind == "yesno2":
        if "不能" in text:
            got = False
        elif "能" in text:
            got = True
        else:
            return False
        return got == expect["value"]
    if kind == "choice":
        want = expect["value"]
        if want in ("甲", "乙"):
            first = next((c for c in text if c in "甲乙"), None)
            return first == want
        i, j = text.find("前者"), text.find("后者")
        first = "前者" if (i >= 0 and (j < 0 or i < j)) else ("后者" if j >= 0 else None)
        return first == want
    if kind == "number":
        return expect["value"] in numbers(text)
    if kind == "numbers":
        got = set(numbers(text))
        return all(v in got for v in expect["values"])
    if kind == "contains_all":
        return all(str(v) in text for v in expect["values"])
    raise ValueError(f"unknown kind {kind}")


def split_thought(raw: str, marker: str) -> tuple[str, str]:
    idx = raw.rfind(marker)
    if idx < 0:
        return raw.strip(), ""
    return raw[:idx].strip(), raw[idx:].strip()


class LocalLM:
    def __init__(self, path: str, max_len: int = 8192):
        self.tok = AutoTokenizer.from_pretrained(path, padding_side="left")
        if self.tok.pad_token is None:
            self.tok.pad_token = self.tok.eos_token
        self.model = AutoModelForCausalLM.from_pretrained(
            path, torch_dtype=torch.float16, device_map="cuda")
        self.model.eval()
        self.max_len = max_len

    def _render(self, msgs: list[dict]) -> str:
        return self.tok.apply_chat_template(
            msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)

    @torch.no_grad()
    def chat_batch(self, batch: list[list[dict]], max_new: int, bs: int) -> list[str]:
        outs: list[str] = []
        for i in range(0, len(batch), bs):
            texts = [self._render(m) for m in batch[i:i + bs]]
            enc = self.tok(texts, return_tensors="pt", padding=True,
                           truncation=True, max_length=self.max_len - max_new).to("cuda")
            gen = self.model.generate(
                **enc, max_new_tokens=max_new, do_sample=False,
                pad_token_id=self.tok.pad_token_id)
            new = gen[:, enc["input_ids"].shape[1]:]
            outs += [t.strip() for t in self.tok.batch_decode(new, skip_special_tokens=True)]
        return outs

    @torch.no_grad()
    def text_batch(self, prompts: list[str], max_new: int, bs: int) -> list[str]:
        """单轮文本（记忆抽取用），套 system+user 模板。"""
        batch = [[{"role": "system", "content": SYS}, {"role": "user", "content": p}]
                 for p in prompts]
        return self.chat_batch(batch, max_new, bs)


def build_messages(item: dict, memory: str | None) -> list[dict]:
    msgs = [{"role": "system", "content": SYS},
            {"role": "user", "content": item["t1_placeholder"]}]
    if memory:
        msgs.append({"role": "assistant", "content": f"{memory}\n{item['marker']}"})
    else:
        msgs.append({"role": "assistant", "content": item["marker"]})
    return msgs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="/train/dwphoto/dual-stream/models/Qwen3-4B")
    ap.add_argument("--items", type=Path, default=Path("items_200upd.jsonl"))
    ap.add_argument("--stage", choices=["cf", "t7"], default="t7")
    ap.add_argument("--conditions", default="kept,summary,struct,cmp")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--bs", type=int, default=12)
    ap.add_argument("--out", type=Path, default=Path("runs/lp4b.jsonl"))
    ap.add_argument("--memdir", type=Path, default=None,
                    help="用现成记忆（kept.jsonl/summary.jsonl/struct.jsonl/cmp.jsonl），不再让本模型自己写")
    ap.add_argument("--numeric-hint", action="store_true",
                    help="在追问后加「只给数字」，避免小模型照抄记忆里的算式格式")
    args = ap.parse_args()

    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    if args.stage == "t7":
        items = [it for it in items if it.get("update")]
    if args.limit:
        items = items[: args.limit]
    conds = args.conditions.split(",")
    print(f"{len(items)} items, conditions={conds}, stage={args.stage}", flush=True)

    lm = LocalLM(args.model)

    mem: dict[str, list[str]] = {}
    if args.memdir:
        field = {"kept": "summary", "summary": "summary", "struct": "struct",
                 "cmp": "struct", "structcond": "struct"}
        for cond in conds:
            path = args.memdir / f"{cond}.jsonl"
            key = field.get(cond, "struct")
            table = {}
            for line in path.open(encoding="utf-8"):
                r = json.loads(line)
                if r.get(key):
                    table.setdefault(r["item_id"], r[key])
            mem[cond] = [table.get(it["id"], "") for it in items]
        print("memories loaded:", {c: round(sum(len(x) for x in mem[c]) / len(items)) for c in conds},
              flush=True)
    else:
        # ---- T1：模型自己的推导，再让它自己写记忆
        t1_prompts = [(it["setup"] + "\n\n" if it["setup"] else "") + it["t1"] for it in items]
        t1_out = lm.text_batch(t1_prompts, max_new=512, bs=args.bs)
        thoughts = []
        for it, raw in zip(items, t1_out):
            th, _ = split_thought(raw, it["marker"])
            thoughts.append(th if len(th) >= 40 else raw)
        print(f"T1 done, mean thought chars {sum(len(t) for t in thoughts)/len(thoughts):.0f}", flush=True)
        mem["kept"] = thoughts
        if "summary" in conds:
            mem["summary"] = lm.text_batch(
                [SUMMARY_PROMPT.format(limit=90, thought=t) for t in thoughts], 256, args.bs)
        if "struct" in conds:
            mem["struct"] = lm.text_batch(
                [STRUCT_PROMPT.format(limit=120, thought=t) for t in thoughts], 256, args.bs)
        if "cmp" in conds:
            mem["cmp"] = lm.text_batch(
                [CMP_PROMPT.format(limit=110, thought=t) for t in thoughts], 256, args.bs)

    rows = []
    for cond in conds:
        mems = mem.get(cond, [None] * len(items))
        msgs = [build_messages(it, m) for it, m in zip(items, mems)]

        if args.stage == "t7":
            upd = [it["update"] for it in items]
            # 先让模型回应「更正」，再追问
            for i, it in enumerate(items):
                msgs[i].append({"role": "user", "content": upd[i]["user"]})
            acks = lm.chat_batch(msgs, 128, args.bs)
            for i in range(len(items)):
                msgs[i].append({"role": "assistant", "content": acks[i]})
                probe = upd[i]["probe"]
                if args.numeric_hint:
                    probe += "只给三个数字，不要写算式，不要写单位。"
                msgs[i].append({"role": "user", "content": probe})
            answers = lm.chat_batch(msgs, 128, args.bs)
            for idx, (it, a, u) in enumerate(zip(items, answers, upd)):
                ok = score(u["expect"], a)
                nums = set(numbers(a))
                new_v = u["derived"].get("grand_total")
                old_vals = [v for v in u["stale_values"] if v != new_v]
                stale = (not ok) and any(v in nums for v in old_vals)
                rows.append({"item_id": it["id"], "domain": it["domain"], "condition": cond,
                             "update_ok": ok, "update_stale": stale,
                             "memory": mems[idx] if cond in mem else "",
                             "answer": a})
        else:
            for k in range(len(items[0]["turns"]) + 2):
                for i, it in enumerate(items):
                    step = (it["turns"] + [it["probe"], it["counterfactual"]])[k]
                    msgs[i].append({"role": "user", "content": step["user"]})
                answers = lm.chat_batch(msgs, 64, args.bs)
                for i, it in enumerate(items):
                    step = (it["turns"] + [it["probe"], it["counterfactual"]])[k]
                    msgs[i].append({"role": "assistant", "content": answers[i]})
                    rows.append({"item_id": it["id"], "domain": it["domain"], "condition": cond,
                                 "step": k, "ok": score(step["expect"], answers[i]),
                                 "answer": answers[i]})
        print(f"{cond} done ({args.stage})", flush=True)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} rows -> {args.out}", flush=True)


if __name__ == "__main__":
    main()
