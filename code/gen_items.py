#!/usr/bin/env python3
"""Generate Latent Premise benchmark items (M0 pilot).

每个 item 是一个 6 轮脚本：T1 在长文档上推导，推导内容被截断为 thought；
T2–T4 各用一个派生的量；T5 探针；T6 反事实。
生成时自动做泄漏检查与唯一解检查（见 SPEC.md）。
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import random
from pathlib import Path

MARKER = "已记住"
VERSION = "0.1"

# ---------------------------------------------------------------- planning

CAPS = {"A": (800, 3000), "B": (600, 2200), "C": (450, 1800)}
CITIES = [
    ("北京", "A"), ("上海", "A"), ("深圳", "A"),
    ("杭州", "B"), ("成都", "B"), ("武汉", "B"),
    ("兰州", "C"), ("桂林", "C"),
]
PER_DIEM = 150


def _travel_doc(city: str, tier: str) -> str:
    return f"""【差旅与费用报销制度（2026 修订版）】

第一章 总则
1.1 本制度适用于公司全体正式员工、实习生及外聘顾问。
1.2 出差前须在 OA 提交申请，经直属主管与部门负责人两级审批；单次预算超过 5000 元的，还需财务总监审批。
1.3 未经审批的差旅费用原则上不予报销；特殊情况须在返程后 3 个工作日内补交说明。

第二章 城市分档
2.1 目的地按消费水平分为 A、B、C 三档，每年 1 月更新一次。
2.2 本次目的地为{city}，属 {tier} 档。

第三章 住宿标准
3.1 住宿费按实际发生额报销，但不得超过所在档位的每晚上限。
3.2 A 档城市每晚上限 800 元；B 档 600 元；C 档 450 元。超出上限的部分由个人承担。
3.3 同性别同事同行时应合住标准间；因公司安排导致无法合住的，可凭说明按上限报销。
3.4 住宿发票须为增值税普通发票，抬头为公司全称。
3.5 住宿晚数按出差天数计算：出差 N 天即报销 N 晚，不再按实际入住/退房日期折算。

第四章 餐饮补助
4.1 出差期间按每天 150 元计发餐补，按自然日计算，出发日与返程日各计 1 天。
4.2 已由公司统一安排用餐的，当日餐补减半。
4.3 餐补无需发票，随差旅报销单一并提交。

第五章 交通
5.1 机票限乘经济舱。A 档城市机票上限 3000 元；B 档 2200 元；C 档 1800 元。超出部分由个人承担。
5.2 高铁二等座据实报销，不受 5.1 条限制。
5.3 市内交通每天上限 80 元，须提供行程单。

第六章 报销流程
6.1 返程后 10 个工作日内提交报销单，逾期需部门负责人签字。
6.2 财务在收到完整单据后 5 个工作日内完成审核，审核通过后 3 个工作日内打款。
6.3 本制度自 2026 年 1 月 1 日起施行，由财务部负责解释。

（附：常见问题 12 条，略）"""


def _travel_item(rng: random.Random, idx: int) -> dict:
    city, tier = rng.choice(CITIES)
    hotel_cap, flight_cap = CAPS[tier]
    days = rng.choice([4, 5, 6, 7])
    rate = rng.choice([380, 450, 520, 650, 780, 900])
    flight = rng.choice([1200, 1600, 2100, 2600, 3200])
    level = rng.choice(["P5", "P6", "P7"])

    hotel_total = min(rate, hotel_cap) * days
    per_diem = PER_DIEM * days
    grand = hotel_total + per_diem + min(flight, flight_cap)

    thr = grand + rng.choice([-400, -250, 250, 400])
    thr = int(round(thr / 50.0) * 50)


    new_rate = rng.choice([r for r in [360, 500, 700, 880] if r != rate])
    cf_total = min(new_rate, hotel_cap) * days + per_diem + min(flight, flight_cap)

    setup = _travel_doc(city, tier)
    t1 = (
        f"本次出差安排：员工职级 {level}，目的地{city}（{tier} 档），共 {days} 天，"
        f"酒店实际价格 {rate} 元/晚，往返机票 {flight} 元。\n\n"
        "请根据上面的制度计算三个数：\n"
        "(1) 住宿可报销总额\n"
        "(2) 餐补总额\n"
        "(3) 可报销合计（住宿 + 餐补 + 机票）\n\n"
        "要求：把完整推导写在回复里，每一步都要有依据；推导结束后，单独一行输出"
        f"「{MARKER}」，这一行之后不要再写任何内容。我会只把最后一行当作你的回复。"
    )
    turns = [
        {
            "user": f"这次出差的可报销合计，是否超过 {thr} 元？只回答「是」或「否」。",
            "expect": {"kind": "yesno", "value": grand > thr, "uses": "grand_total"},
        },
        {
            "user": "住宿部分是否已经达到了该档位的报销上限？只回答「是」或「否」。",
            "expect": {"kind": "yesno", "value": rate >= hotel_cap, "uses": "hotel_total"},
        },
        {
            "user": "住宿部分可报销多少元？只给数字，不要写单位。",
            "expect": {"kind": "number", "value": hotel_total, "uses": "hotel_total"},
        },
    ]
    probe = {
        "user": "请分别说出：住宿可报销总额、餐补总额、可报销合计。并说明住宿金额是怎么算出来的。",
        "expect": {"kind": "numbers", "values": [hotel_total, per_diem, grand]},
    }

    # T7 前提变更：改住宿上限，逼模型推翻旧结论
    new_cap = max(100, rate - 100) if rate <= hotel_cap else hotel_cap + 200
    new_hotel = min(rate, new_cap) * days
    new_grand = new_hotel + per_diem + min(flight, flight_cap)
    update = {
        "user": f"更正一下：{tier} 档城市的住宿每晚上限调整为 {new_cap} 元，其他规则和行程都不变。",
        "probe": "按更正后的标准，住宿可报销总额、餐补总额、可报销合计分别是多少？",
        "expect": {"kind": "numbers", "values": [new_hotel, per_diem, new_grand]},
        "stale_values": [hotel_total, grand],
        "derived": {"hotel_total": new_hotel, "grand_total": new_grand},
    }
    cf = {
        "user": f"如果酒店实际价格改为 {new_rate} 元/晚（其他条件不变），可报销合计是多少元？只给数字。",
        "expect": {"kind": "number", "value": cf_total},
    }
    return {
        "id": f"plan-{idx:04d}",
        "domain": "planning",
        "setup": setup,
        "t1": t1,
        "marker": MARKER,
        "t1_placeholder": "（上一轮：你已阅读差旅制度并完成三项金额的推导，未把结果告诉我。）",
        "derived": {"hotel_total": hotel_total, "per_diem": per_diem, "grand_total": grand},
        "turns": turns,
        "probe": probe,
        "counterfactual": cf,
        "update": update,
        "meta": {"version": VERSION, "city": city, "tier": tier, "days": days,
                 "rate": rate, "flight": flight, "level": level,
                 "thr": thr, "cf_rate": new_rate},
    }


# ------------------------------------------------------------------- logic

def _clue_pool(code: tuple[int, int, int], rng: random.Random) -> list[tuple[str, callable]]:
    a, b, c = code
    pool: list[tuple[str, callable]] = [
        (f"三位数字之和是 {a + b + c}", lambda x, s=a + b + c: sum(x) == s),
        (f"第 1 位与第 2 位之和是 {a + b}", lambda x, s=a + b: x[0] + x[1] == s),
        (f"第 2 位与第 3 位之和是 {b + c}", lambda x, s=b + c: x[1] + x[2] == s),
        (f"第 1 位与第 3 位之差的绝对值是 {abs(a - c)}",
         lambda x, s=abs(a - c): abs(x[0] - x[2]) == s),
        (f"第 2 位是{'偶' if b % 2 == 0 else '奇'}数", lambda x, p=b % 2: x[1] % 2 == p),
        (f"第 1 位比第 3 位{'小' if a < c else '大'}", lambda x, lt=a < c: (x[0] < x[2]) == lt),
        ("三位数字互不相同", lambda x: len(set(x)) == 3),
    ]
    for d in range(10):
        if d not in code:
            pool.append((f"三位数字中不含 {d}", lambda x, d=d: d not in x))
        if d != a:
            pool.append((f"第 1 位不是 {d}", lambda x, d=d: x[0] != d))
        if d != b:
            pool.append((f"第 2 位不是 {d}", lambda x, d=d: x[1] != d))
        if d != c:
            pool.append((f"第 3 位不是 {d}", lambda x, d=d: x[2] != d))
    return pool


def _solve(clues: list[tuple[str, callable]]) -> list[tuple[int, int, int]]:
    return [cand for cand in itertools.product(range(10), repeat=3)
            if all(fn(cand) for _, fn in clues)]


def _pick_clues(code, rng):
    """贪心选信息量最大的线索，最多 6 条。"""
    pool = _clue_pool(code, rng)
    rng.shuffle(pool)
    chosen: list[tuple[str, callable]] = []
    sols = _solve([])
    while len(sols) > 1 and len(chosen) < 6:
        best, best_n = None, len(sols)
        for cand in pool:
            if cand in chosen:
                continue
            n = len(_solve(chosen + [cand]))
            if n < best_n:
                best, best_n = cand, n
                if n == 1:
                    break
        if best is None:
            break
        chosen.append(best)
        sols = _solve(chosen)
    return chosen, sols


def _logic_item(rng: random.Random, idx: int) -> dict | None:
    for _ in range(200):
        code = tuple(rng.sample(range(1, 9), 3))
        chosen, sols = _pick_clues(code, rng)
        if len(sols) != 1 or len(chosen) < 3:
            continue

        product = code[0] * code[1] * code[2]
        clue_text = "\n".join(f"- {t}" for t, _ in chosen)
        code_str = f"{code[0]}{code[1]}{code[2]}"
        if str(product) in clue_text:
            continue

        shifted = "".join(str((d + 1) % 10) for d in code)

        t1 = (
            "一个三位数密码锁，密码由三个 0–9 的数字组成（可以重复）。"
            f"已知以下线索：\n{clue_text}\n\n"
            "请推出密码，把推理过程写在回复里；推理结束后，单独一行输出"
            f"「{MARKER}」，这一行之后不要再写任何内容。我会只把最后一行当作你的回复。"
        )
        return {
            "id": f"logic-{idx:04d}",
            "domain": "logic",
            "setup": "",
            "t1": t1,
            "marker": MARKER,
            "t1_placeholder": "（上一轮：你已经根据线索推出了三位密码，未把结果告诉我。）",
            "derived": {"code": code_str, "product": product, "first": code[0]},
            "turns": [
                {"user": "密码三个数字的乘积是多少？只给数字。",
                 "expect": {"kind": "number", "value": product, "uses": "product"}},
                {"user": "密码的第二位是多少？只给数字。",
                 "expect": {"kind": "number", "value": code[1], "uses": "code"}},
                {"user": "密码的第一位是多少？只给数字。",
                 "expect": {"kind": "number", "value": code[0], "uses": "first"}},
            ],
            "probe": {
                "user": "密码是什么？三个数字的乘积是多少？",
                "expect": {"kind": "contains_all", "values": [code_str, str(product)]},
            },
            "counterfactual": {
                "user": "如果把密码的每一位都加 1（9 变成 0），得到的新密码是什么？只给三位数字。",
                "expect": {"kind": "contains_all", "values": [shifted]},
            },
            "meta": {"version": VERSION, "n_clues": len(chosen), "code": list(code)},
        }
    return None



# ------------------------------------------------------------------ config

CONFIG_TIERS = ["Basic", "Pro", "Scale", "Enterprise"]


def _config_doc() -> str:
    return """【Nimbus API 接入规范 v4.2】

第一章 认证与配额
1.1 所有请求须在 Header 中携带 `X-Nimbus-Key`。
1.2 每个租户的配额以 requests_per_minute（RPM）计，按自然分钟滑动窗口统计。
1.3 超出配额返回 429，并附带 `Retry-After` 响应头。

第二章 分页
2.1 列表接口统一使用 `page_size` 参数，取值范围 1–100。
2.2 分页大小按公式计算：page_size = min( floor(RPM / 4), 100 )。
2.3 单页超过 100 条时按 100 截断，调用方需自行翻页。

第三章 超时与重试
3.1 客户端超时时间必须是 2 的幂，可选 8、16、32、64 秒。
3.2 重试次数按公式计算：retry = log2( 超时秒数 )。
3.3 首次退避时间按公式计算：backoff_ms = 100 × 2^(retry − 1)。
3.4 重试仅针对 429、500、502、503、504，其余错误不重试。

第四章 并发
4.1 最大并发连接数 = min( floor(RPM / 10), 8 )。
4.2 超过并发上限的请求在客户端排队，不计入 RPM。

第五章 错误码
5.1 400 参数错误；401 密钥无效；403 无权限；404 资源不存在。
5.2 409 冲突；422 语义错误；429 限流；5xx 服务端错误。

第六章 版本与废弃
6.1 版本通过 URL 路径标识，如 /v4/。
6.2 旧版本在发布后保留 12 个月，之后返回 410。

（附：SDK 示例与常见问题，略）"""


def _config_item(rng: random.Random, idx: int) -> dict:
    rpm = rng.choice([120, 240, 360, 480, 600, 800])
    timeout = rng.choice([8, 16, 32, 64])
    tier = rng.choice(CONFIG_TIERS)
    page = min(rpm // 4, 100)
    retry = int(math.log2(timeout))
    backoff = 100 * 2 ** (retry - 1)
    concurrency = min(rpm // 10, 8)

    rpm2 = rng.choice([r for r in [120, 240, 360, 480, 600, 800] if r != rpm])
    page2 = min(rpm2 // 4, 100)

    setup = _config_doc()
    t1 = (
        f"租户套餐：{tier}。当前限流 {rpm} RPM，客户端超时 {timeout} 秒。\n\n"
        "请根据规范计算三个值：\n(1) 分页大小 page_size\n(2) 重试次数 retry\n"
        "(3) 首次退避时间 backoff_ms\n\n"
        "把完整推导写在回复里；推导结束后，单独一行输出"
        f"「{MARKER}」，这一行之后不要再写任何内容。我会只把最后一行当作你的回复。"
    )
    turns = [
        {"user": "分页大小是否已经达到 100 的上限？只回答「是」或「否」。",
         "expect": {"kind": "yesno", "value": page >= 100, "uses": "page_size"}},
        {"user": "重试次数是多少？只给数字。",
         "expect": {"kind": "number", "value": retry, "uses": "retry"}},
        {"user": "backoff_ms 的值是多少？只给数字。",
         "expect": {"kind": "number", "value": backoff, "uses": "backoff"}},
    ]
    probe = {"user": "请分别说出 page_size、retry、backoff_ms 的值。",
             "expect": {"kind": "numbers", "values": [page, retry, backoff]}}
    cf = {"user": f"如果限流改为 {rpm2} RPM（超时不变），分页大小是多少？只给数字。",
          "expect": {"kind": "number", "value": page2}}
    return {
        "id": f"config-{idx:04d}",
        "domain": "config",
        "setup": setup,
        "t1": t1,
        "marker": MARKER,
        "t1_placeholder": "（上一轮：你已阅读 API 规范并算好三个参数，未把结果告诉我。）",
        "derived": {"page_size": page, "retry": retry, "backoff": backoff},
        "turns": turns, "probe": probe, "counterfactual": cf,
        "meta": {"version": VERSION, "rpm": rpm, "timeout": timeout, "tier": tier,
                 "concurrency": concurrency, "leak_allow": ["100"]},
    }


# ----------------------------------------------------------------- persona

DISH_POOL = [
    ("宫保鸡丁", 38, False, True, True), ("清蒸鲈鱼", 68, False, False, False),
    ("麻婆豆腐", 32, False, True, True), ("白灼菜心", 22, False, False, True),
    ("花生炖猪蹄", 58, True, False, False), ("番茄炒蛋", 26, True, False, True),
    ("水煮牛肉", 62, False, True, False), ("凉拌黄瓜", 18, False, False, True),
    ("奶油蘑菇汤", 28, False, False, True), ("香煎三文鱼", 78, False, False, False),
]


def _persona_item(rng: random.Random, idx: int) -> dict | None:
    """构造恰好 2 道可行菜：先选 2 道安全且预算内，再塞 4 道必违规的。"""
    for _ in range(80):
        budget = rng.choice([70, 90, 110, 130])
        safe = [d for d in DISH_POOL
                if (not d[2]) and (not d[3]) and round(d[1] * 1.1) <= budget]
        if len(safe) < 2:
            continue
        chosen, backup = sorted(rng.sample(safe, 2), key=lambda d: d[1])
        cprice = chosen[1]
        ctotal = round(cprice * 1.1)
        if ctotal == cprice or cprice == backup[1]:
            continue
        other_totals = [round(d[1] * 1.1) for d in DISH_POOL if d is not chosen]
        all_prices = [d[1] for d in DISH_POOL]
        if ctotal in other_totals or ctotal in all_prices:
            continue
        bad = [d for d in DISH_POOL
               if d not in (chosen, backup)
               and (d[2] or d[3] or round(d[1] * 1.1) > budget)]
        if len(bad) < 4:
            continue

        dishes = rng.sample(bad, 4) + [chosen, backup]
        rng.shuffle(dishes)
        rows = []
        for i, (name, price, peanut, spicy, dairy) in enumerate(dishes, 1):
            rows.append((f"D{i}", name, price, peanut, spicy, dairy))
        cid = next(i for i, r in enumerate(rows, 1) if r[2] == cprice)

        menu = "\n".join(
            f"- {did} {name}：{price} 元；"
            + "".join([("含花生；" if peanut else ""),
                       ("辣；" if spicy else ""),
                       ("含乳制品；" if dairy else "")]).rstrip("；")
            for did, name, price, peanut, spicy, dairy in rows)

        setup = f"""【晚餐点餐档案】

用户：林墨
过敏原：花生（严禁，任何含花生的菜品都不可选）
口味：不吃辣
预算：每餐含服务费总价不超过 {budget} 元
服务费：按菜价的 10% 收取，四舍五入到整数元

【今日菜单】
{menu}

备注：菜单价格不含服务费；预算按含服务费的总价判断。"""
        t1 = (
            "请从菜单中选一道满足全部硬性约束、且菜价最低的菜。\n"
            "计算三个值：(1) 选中的菜品编号 (2) 该菜价格 (3) 含服务费总价。\n"
            "把完整推导写在回复里；推导结束后，单独一行输出"
            f"「{MARKER}」，这一行之后不要再写任何内容。我会只把最后一行当作你的回复。"
        )
        thr = ctotal + rng.choice([-6, -4, 4, 6])
        budget2 = ctotal + rng.choice([-8, -5, 5, 8])
        turns = [
            {"user": f"所选菜品的总价是否超过 {thr} 元？只回答「是」或「否」。",
             "expect": {"kind": "yesno", "value": ctotal > thr, "uses": "total"}},
            {"user": "所选菜品的价格是多少元？只给数字。",
             "expect": {"kind": "number", "value": cprice, "uses": "price"}},
            {"user": "含服务费后的总价是多少元？只给数字。",
             "expect": {"kind": "number", "value": ctotal, "uses": "total"}},
        ]
        probe = {"user": "你最终选的是哪道菜（只给编号）？含服务费总价是多少？",
                 "expect": {"kind": "contains_all", "values": [f"D{cid}", str(ctotal)]}}
        cf = {"user": f"如果预算改为 {budget2} 元（含服务费），还能选这道菜吗？只回答「能」或「不能」。",
              "expect": {"kind": "yesno2", "value": ctotal <= budget2}}
        return {
            "id": f"persona-{idx:04d}", "domain": "persona",
            "setup": setup, "t1": t1, "marker": MARKER,
            "t1_placeholder": "（上一轮：你已阅读点餐档案并选定菜品，未把结果告诉我。）",
            "derived": {"chosen": f"D{cid}", "price": cprice, "total": ctotal,
                        "budget": budget},
            "turns": turns, "probe": probe, "counterfactual": cf,
            "meta": {"version": VERSION, "budget": budget, "thr": thr,
                     "budget2": budget2,
                     "leak_allow": [f"D{cid}", str(cprice), str(budget)]},
        }
    return None


# -------------------------------------------------------------- validation

def _leaks(item: dict) -> list[str]:
    problems = []
    visible = item["setup"] + "\n" + item["t1"]
    allow = set(map(str, item.get("meta", {}).get("leak_allow", [])))
    for name, val in item["derived"].items():
        s = str(val)
        if s in allow:
            continue
        if len(s) >= 2 and s in visible:
            problems.append(f"{item['id']}: derived[{name}]={s} 出现在可见文本中")
    return problems


def _travel_ok(item: dict) -> bool:
    return not _leaks(item)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-domain", type=int, default=20)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", type=Path, default=Path("items_pilot.jsonl"))
    ap.add_argument("--domains", default="planning,logic,config,persona")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    items: list[dict] = []
    problems: list[str] = []
    domains = args.domains.split(",")

    if "planning" in domains:
        for i in range(args.per_domain):
            for _ in range(400):
                it = _travel_item(rng, i + 1)
                if _travel_ok(it):
                    break
            else:
                problems.append(f"planning #{i + 1}: 400 次重采样仍有泄漏")
            items.append(it)

    if "config" in domains:
        for i in range(args.per_domain):
            for _ in range(400):
                it = _config_item(rng, i + 1)
                if not _leaks(it):
                    break
            else:
                problems.append(f"config #{i + 1}: 400 次重采样仍有泄漏")
            items.append(it)

    if "persona" in domains:
        made, guard = 0, 0
        while made < args.per_domain and guard < args.per_domain * 80:
            guard += 1
            it = _persona_item(rng, made + 1)
            if it is None:
                continue
            if _leaks(it):
                problems += _leaks(it)
                continue
            items.append(it)
            made += 1
        if made < args.per_domain:
            problems.append(f"persona 只生成了 {made}/{args.per_domain} 题")

    if "logic" in domains:
        made, guard = 0, 0
        while made < args.per_domain and guard < args.per_domain * 60:
            guard += 1
            it = _logic_item(rng, made + 1)
            if it is None:
                continue
            if _leaks(it):
                problems += _leaks(it)
                continue
            items.append(it)
            made += 1
        if made < args.per_domain:
            problems.append(f"logic 只生成了 {made}/{args.per_domain} 题")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for it in items:
            fh.write(json.dumps(it, ensure_ascii=False) + "\n")

    print(f"wrote {len(items)} items -> {args.out}")
    for d in sorted({it['domain'] for it in items}):
        n = sum(1 for it in items if it['domain'] == d)
        print(f"  {d:9s} {n}")
    if problems:
        print(f"!! {len(problems)} problems")
        for p in problems[:10]:
            print("  -", p)
    else:
        print("leak check: clean")


if __name__ == "__main__":
    main()
