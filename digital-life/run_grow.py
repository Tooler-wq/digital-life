# -*- coding: utf-8 -*-
"""成年审查 —— 「经验能不能复制」「怎么提速」的对照实验台。（规格 §26 实验）

═══════════════════════════════════════════════════════════════════
  这个脚本要回答的两个问题，都是**能被证伪**的
═══════════════════════════════════════════════════════════════════

    问一：这些经验（判断）可以复制给另一个个体吗？
    问二：有什么办法提速？

拆成四个臂，同一段模拟时长、同一段剧本原料：

    甲 · 复制账本   把 A 的整本账灌给 B，B 再活一段
                    → 问：B 长了什么？它账上的理由还对得上事实吗？
    乙 · 自己长     空账本，**朝边界多撞**（两遍式训练场）
                    → 问：自己撞能长出什么
    丙 · 分散撞     同样多的撞击，摊在互不相干的话题上
                    → 问：**多撞 ≠ 瞎撞**（对照"提速"的正确形状）
    丁 · 借答案     空账本 + 导师器官（把人做成可以问的器官）
                    → 问：借答案换来的是知识还是判断？

═══════════════════════════════════════════════════════════════════
  训练场为什么是"两遍式"：多撞 ≠ 多问
═══════════════════════════════════════════════════════════════════

顺境里一小时只撞 8 次 —— 因为大部分题它会答。**要提速，得撞在它不会的
地方**；而"它不会的地方"不用猜，它自己会说：弃答就是边界。

所以训练场的第一遍是**探边**（每个话题问一种说法，看它塌不塌），
第二遍才是**压边**（在塌掉的那些话题上，换着说法再撞两遍）。

⚠️ 关键细节：§25.2 长桶的判据是"同一个桶里 **3 个不同问法**共享实词"。
   同一句话问三遍不算 —— 那只是同一堵墙撞三次。所以压边必须**换说法**，
   这正是"丙 · 分散撞"要对照的地方：同样的撞击次数，散在 18 个话题上，
   每个话题只有 1 个问法 → **一条都长不出来**。

═══════════════════════════════════════════════════════════════════
  ⚠️ 诚实声明（和 run_long_audit 的证人声明同一性质）
═══════════════════════════════════════════════════════════════════

导师的"知识"是这个脚本**手写的几件行话解释**，不是权威资料 ——
这里量的是**机制**（借来的话走哪条通路、能不能当事实），不是电工知识。
两臂都不装 LLM / 搜索：唯一能碰电工问题的器官就是导师本身，
这样读数干净（对照臂是纯裸身）。

用法：
    python run_grow.py --secs 1500          # 四臂，每臂 1500 秒模拟
    python run_grow.py --secs 600 --quiet   # 短一点，只看表
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
import time as _time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from run_live import HZ, Life                      # 全栈装配复用，不复制一份
from mind import classify
from life import persist
from observe import identity
from organs import mentor as _mentor

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "store")

# ═══════════════════ 训练原料：电工域的 6 个"深话题" ═══════════════════
#
# 每个话题 3 种**不同说法**（共同词 = 话题词本身）。少了这一条，桶长不出来 ——
# 而"3 个问法"正是 §25.2 的门槛，所以这批原料是照着门槛配的，不是随手写的。
#
# ⚠️ 配原料时踩到一件真事，值得记下来：**同一个话题的问法必须落进同一个桶。**
#    第一版里「家里空开老跳闸是什么原因」被 §23 分进了「事实查询」，而另两个
#    问法在「泛泛交谈」—— 于是撞墙台账被拆成两堆，每堆都够不到 3 个问法，
#    这个话题**长不出桶**。撞墙是按桶攒簇的，所以：
#
#        **分类是生长容器的形状。桶分错了，经历就攒不成簇。**（§23 ↔ §25.2）
DEEP: list[tuple[str, list[str]]] = [
    ("跳闸", ["家里空开老跳闸该怎么处理", "空开频繁跳闸是怎么回事",
              "跳闸跳得频繁该怎么办"]),
    ("接地", ["接地线到底有什么用", "接地没做好会有什么后果",
              "接地和接零有什么区别"]),
    ("零线", ["零线断了会怎么样", "零线带电是怎么回事", "零线能不能当火线用"]),
    ("线径", ["线径该怎么选", "线径不够会怎么样", "线径和空开怎么配合"]),
    ("漏电", ["漏电会有什么后果", "漏电怎么查出来", "漏电能自己修吗"]),
    ("断路器", ["断路器有什么用", "断路器怎么选型", "断路器跳了怎么复位"]),
]

# 12 个"浅话题"：每个只问一句 —— 给"分散撞"臂凑够同样的撞击次数。
BROAD: list[str] = [
    "插座发烫是什么原因", "电线老化有什么危险", "配电箱要不要装在户外",
    "穿管和明线哪个好", "照明回路要不要单独走", "阻燃线和非阻燃线差别大吗",
    "家里要不要装防雷", "短路和过载是一回事吗", "绝缘胶布能用多长时间",
    "回路是不是越少越好", "开关装在零线上行不行", "电线接头能不能藏在墙里",
]

# ═══════════════════ 剧本扮的那个人（⚠️ 示例内容，非权威资料） ═══════════════════
#
# 他**只懂几件行话**。这是故意的：一个什么都懂的人会把所有撞墙机会买走，
# 那我们就量不到"借答案的代价"了。真实的人也差不多 ——
# 他知道你问的一半，另一半他会说"这个我也不清楚"。
MENTOR_KNOWS = {
    "空开": "空气开关，就是配电箱里跳闸用的那个闸",
    "漏保": "漏电保护器，人触电或者漏电的时候它先跳，保命用的",
    "零线": "回路里回流的那根线，正常时基本不带电",
    "火线": "带电的那根，摸不得",
    "断路器": "比保险丝好用，跳了还能自己复位",
}


# ═══════════════════ 训练场剧本 ═══════════════════

def build_script(mode: str, secs: float) -> list[tuple[float, str, str]]:
    """排出一个训练场。`grow` = 聚（朝边界压），`spread` = 散（同一批撞，摊开）。"""
    qs: list[str]
    if mode == "grow":
        # 第一遍探边：每个深话题先问一种说法
        qs = [phr[0] for _, phr in DEEP]
        # 第二遍压边：在同一个话题上换两种说法再撞
        for _, phr in DEEP:
            qs += phr[1:]
    else:                                   # spread
        # 同样 18 撞，但每一个都属于不同话题 → 没有任何话题够得上 3 个问法
        qs = [phr[0] for _, phr in DEEP] + list(BROAD)

    ev: list[tuple[float, str, str]] = []
    t = 20.0
    for q in qs:
        if t >= secs:
            break
        ev.append((t, "say", q))
        t += 25.0
    if t < secs:                            # 收尾留一段独处：复盘要在安静时跑
        ev.append((min(t, secs), "tell", "今天风挺大的"))
    return ev


# ═══════════════════ 一个臂 ═══════════════════

def run_arm(label: str, script, secs: float, mentor_tool=None,
            adopt=None) -> dict:
    """跑一个臂。`adopt` = 别人的账本快照（"复制账本"臂用）。"""
    classify._GROWN.clear()                 # 自长桶是模块级全系统共用的表
    life = Life(lm=None, express_model=None,
                extra_tools=([mentor_tool] if mentor_tool else []))

    adopted = False
    if adopt is not None:
        persist._restore(life, adopt)
        adopted = True

    # ★ 出生指纹：装回旧账本的**那一刻**它长什么样。
    #   它就是"白拿来的理由"的对照基线（见 observe/identity.py 那段）——
    #   判孤儿不许问"这个问题它听过没有"（听过 ≠ 经历过），只许问
    #   "这条理由在它出生时就带着了吗"。
    birth_fp = identity.fingerprint(life)
    # ⚠️ 撞墙数是**累计**的（自主通路每拍都在撞，且复制臂还继承了旧计数）——
    #    要比起就要比起步时的差，不然读数是"它活了多久"而不是"它撞了多少"。
    miss0 = life.lessons.miss_count
    refl0 = life.lessons.reflections

    own: list[str] = []                     # 它**自己**听过的话（孤儿理由的尺）
    seen_cards: set[str] = set()
    events: list[str] = []

    orig_answer = life.engine.answer

    def wrapped(text, vec, now=0.0):
        own.append(str(text))
        before = set(life.facts.cards)
        r = orig_answer(text, vec, now)
        new = set(life.facts.cards) - before
        for k in new:
            events.append(f"[t={life.t:.0f}] LEARN 「{text}」→ 卡「{k}」")
        seen_cards.update(new)
        if getattr(r, "route", "") == "weak":
            events.append(f"[t={life.t:.0f}] BORROW 「{text}」→ 存疑留档"
                          f"（{getattr(r, 'via', '')}）")
        elif getattr(r, "route", "") == "abstain":
            events.append(f"[t={life.t:.0f}] ABSTAIN 「{text}」"
                          f"：{getattr(r, 'reason', '')}")
        return r

    life.engine.answer = wrapped

    script_map = {int(round(ti * HZ)): (ti, k, x) for ti, k, x in script}
    total = int(secs * HZ)
    buf = io.StringIO()
    t0 = _time.perf_counter()
    with contextlib.redirect_stdout(buf):          # 它在 idle 里会自言自语，压掉
        for i in range(total):
            life.tick(script_map.get(i))
    wall = _time.perf_counter() - t0

    buckets = {k: dict(v) for k, v in classify._GROWN.items()}
    fp = identity.fingerprint(life)
    snap = persist._dump(life)      # 正式存档格式 —— "复制账本"走的就是它
    rec = {
        "label": label, "adopted": adopted, "wall_s": round(wall, 1),
        "ticks": total,
        "facts": life.facts.stats(),
        "lessons": life.lessons.stats(),
        "routes": life.routes.stats(),
        "pending": life.pending.stats(life.t),
        "judge": life.judge.stats(),
        "engine": life.engine.stats(),
        "agency": life.agency.stats(),
        "buckets": buckets,
        "bucket_names": sorted(buckets),
        "vetoes": sorted(f"{s} → {t}" for s, t in life.routes.vetoes),
        "lesson_cards": life.lessons.dump(),
        "facts_cards": life.facts.dump(),
        "borrowed": _mentor.borrowed(life.pending),
        "borrowed_cards": _mentor.cards_from_mentors(life.facts),
        "mentor_lines": [t.summary() for t in life.toolbox.tools
                         if t.name in _mentor.MENTOR_NAMES],
        "misses_added": life.lessons.miss_count - miss0,
        "reflections_added": life.lessons.reflections - refl0,
        # ★ 关键一格：**这一臂自己**长出来的桶（出生就带着的不算）
        "grown_here": sorted(set(buckets) - _born_buckets(birth_fp)),
        "vetoes_here": sorted(f"{sx} → {tx}" for sx, tx in life.routes.vetoes
                              if f"{sx}|{tx}"
                              not in set(birth_fp.get("veto") or ())),
        "orphans": identity.orphan_reasons(life, buckets, adopted_fp=birth_fp),
        "fp": fp,
        "snapshot": snap,
        "own_asked": len(own),
        # 它自己**真是**在哪些话题上撞过（孤儿桶的判据用）
        "events": events[-60:],
        "narrate": buf.getvalue().strip().splitlines()[-40:],
        # 出生时带着多少判断（0 = 空账本起步）
        "born_with": {k: len(v) for k, v in birth_fp.items()},
    }
    rec["orphan_total"] = identity.orphan_total(rec["orphans"])
    return rec


# ═══════════════════ 打印 ═══════════════════

def _born_buckets(fp: dict) -> set[str]:
    """指纹里"出生就带着的桶"的名字（指纹格式是 `名字|词表`）。"""
    return {b.split("|", 1)[0] for b in (fp.get("bucket") or ())}


def show(arm: dict) -> None:
    f, l, r = arm["facts"], arm["lessons"], arm["routes"]
    print(f"  {arm['label']}")
    bw = arm.get("born_with") or {}
    if any(bw.values()):
        print(f"    出生时带着的判断："
              + "  ".join(f"{k}={bw[k]}" for k in identity.SLICES if bw.get(k)))
        print("      ↑ 这些**不是它挣的** —— 是装进来的")
    print(f"    知识：卡 {f['facts_cards']} 张（成卡 {f['facts_learned']} / "
          f"铁律拦下 {f['facts_blocked']} / 免网命中 {f['facts_uses']}）")
    print(f"    判断：**这一臂**撞墙 {arm['misses_added']} 次 → 复盘 "
          f"{arm['reflections_added']} 次 → 自己长桶 {len(arm['grown_here'])} 个 / "
          f"自己否决 {len(arm['vetoes_here'])} 条 / 经验卡 {l['learn_lessons']} 张")
    print(f"    自己长的桶：{arm['grown_here'] or '（一个都没长）'}")
    print(f"    账上的桶：{arm['bucket_names'] or '（无）'}")
    print(f"    自己写的否决：{arm['vetoes_here'] or '（无）'}")
    if arm['adopted']:
        print(f"    账上的否决：{arm['vetoes'] or '（无）'}")
    print(f"    借来的话 {arm['borrowed']} 条 → 过了证人闸的卡 {arm['borrowed_cards']} 张")
    if arm["mentor_lines"]:
        for ln in arm["mentor_lines"]:
            print(f"    导师：{ln}")
    o = arm["orphans"]
    print(f"    孤儿理由 {arm['orphan_total']} 处"
          f"（否决 {len(o['veto'])} / 桶 {len(o['bucket'])}"
          f" / 战绩 {len(o['record'])} / 经验卡 {len(o['lesson'])}）")
    for kind, items in o.items():
        for it in items[:4]:
            print(f"      · {kind}: {it}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--secs", type=float, default=1500.0, help="每臂模拟时长（秒）")
    ap.add_argument("--quiet", action="store_true", help="只打总表")
    args = ap.parse_args()

    print("═" * 72)
    print("成年审查 —— 经验能不能复制 / 怎么提速")
    print("═" * 72)
    print("器官：全程裸身（无 LLM / 无搜索）—— 唯一能碰电工问题的只有导师")
    print("⚠️ 导师的知识是本脚本手写的示例行话，不是权威资料；量的是机制不是知识\n")

    grow_script = build_script("grow", args.secs)
    spread_script = build_script("spread", args.secs)
    print(f"训练场：聚（朝边界压）{len(grow_script) - 1} 撞 / "
          f"散（摊平）{len(spread_script) - 1} 撞，各 {args.secs:.0f} 秒模拟\n")

    # ---- 乙 · 自己长（这一臂跑完的账本，接着拿去当"复制"臂的种子）----
    print("─" * 72)
    arm_grow = run_arm("乙 · 自己长（空账本 + 朝边界多撞）", grow_script, args.secs)
    show(arm_grow)

    print()
    print("─" * 72)
    print("甲 · 复制账本：把乙的整本账灌给一个新个体，让它再活同样一段")
    print("─" * 72)
    seed = arm_grow["snapshot"]
    print(f"  种子账本：卡 {len(seed.get('facts', []))} 张 / "
          f"通路 {len(seed.get('routes', []))} 条 / "
          f"桶 {len(seed.get('grown_buckets', {}))} 个 / "
          f"否决 {len(seed.get('route_vetoes', []))} 条 / "
          f"经验卡 {len(seed.get('lessons', {}).get('cards', []))} 张")
    print("  ⚠️ 灌的是 life/persist.py 的**正式存档格式** —— 复制没有特权通道")

    arm_copy = run_arm("甲 · 复制账本（B 拿 A 的账，再活一段）", grow_script,
                       args.secs, adopt=seed)
    show(arm_copy)

    print()
    print("─" * 72)
    arm_spread = run_arm("丙 · 分散撞（同样 18 撞，摊在 18 个话题上）",
                         spread_script, args.secs)
    show(arm_spread)

    print()
    print("─" * 72)
    m = _mentor.make_mentor("王师傅", MENTOR_KNOWS)
    arm_mentor = run_arm("丁 · 借答案（空账本 + 导师器官）", grow_script,
                         args.secs, mentor_tool=m)
    show(arm_mentor)

    print()
    print("─" * 72)
    # 戊 · 影子：一个**和乙同起点、跑同一段剧本**的个体。
    # 它要回答的是一个方法论问题：这个"距离"到底在量什么？
    #   影子 vs 乙 距离 ≈ 0  → 它量的是**经历差异**（同经历 → 同账本）
    #   影子 vs 乙 距离 > 0  → 系统里有真熵，个体性是自己长出来的
    arm_shadow = run_arm("戊 · 影子（与乙同起点、同剧本）", grow_script,
                         args.secs)
    print(f"  {arm_shadow['label']}")
    print(f"    自己长桶 {len(arm_shadow['grown_here'])} 个 / "
          f"经验卡 {len(arm_shadow['lesson_cards'])} 张")

    # ---- 距离 ----
    print()
    print("═" * 72)
    print("个体指纹距离（逐格 Jaccard，两边都空的不算）")
    print("═" * 72)
    fps = {"乙 自己长": arm_grow["fp"], "甲 复制账本": arm_copy["fp"],
           "丙 分散撞": arm_spread["fp"], "丁 借答案": arm_mentor["fp"],
           "戊 影子": arm_shadow["fp"]}
    names = list(fps)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            d = identity.distance(fps[names[i]], fps[names[j]])
            print(f"  {names[i]} ↔ {names[j]}：总距离 {d['total']:>5}  "
                  f"（共有经历 {d['shared']} 条）  {identity.explain(d)}")
    print()
    print("  逐格明细：")
    for nm, fp in fps.items():
        c = identity.counts(fp)
        print(f"    {nm:<10} " + "  ".join(f"{k}={c[k]}" for k in identity.SLICES))

    # ---- 总表 ----
    print()
    print("═" * 72)
    print(f"{'':<12}{'借话':>5}{'成卡':>5}{'撞墙*':>7}{'不同问法':>8}"
          f"{'自长桶':>7}{'自否决':>7}{'经验卡':>7}{'孤儿':>6}{'出生带':>7}")
    print("─" * 72)
    for arm in (arm_grow, arm_copy, arm_spread, arm_mentor, arm_shadow):
        f, l = arm["facts"], arm["lessons"]
        born = sum((arm.get("born_with") or {}).values())
        print(f"{arm['label'][:10]:<12}{arm['borrowed']:>5}"
              f"{f['facts_cards']:>5}"
              f"{arm['misses_added']:>7}{l['learn_pending']:>8}"
              f"{len(arm['grown_here']):>7}{len(arm['vetoes_here']):>7}"
              f"{len(arm['lesson_cards']):>7}{arm['orphan_total']:>6}"
              f"{born:>7}")
    print("  * 这一臂自己撞出来的记账次数（含自主通路每拍重试 —— §25.7 的"
          "\"撞墙数不许去抖\"）；不同问法 = 去重后真正卡住的话数")

    tag = f"grow_{int(args.secs)}"
    out = os.path.join(OUT_DIR, f"{tag}.json")
    # ⚠️ 只留能进 JSON 的键 —— `fp` / `snapshot` 是内存结构（集合不可序列化），
    #    而且它们本来就不该进报告：报告要的是数，不是账本原文。
    keep = ("label", "adopted", "wall_s", "ticks", "facts", "lessons", "routes",
            "pending", "judge", "engine", "agency", "bucket_names", "vetoes",
            "lesson_cards", "facts_cards", "borrowed", "borrowed_cards",
            "mentor_lines", "orphans", "orphan_total", "own_asked", "events",
            "born_with", "misses_added", "reflections_added", "grown_here",
            "vetoes_here")
    dump = {k: {kk: v.get(kk) for kk in keep}
            for k, v in (("grow", arm_grow), ("copy", arm_copy),
                         ("spread", arm_spread), ("mentor", arm_mentor),
                         ("shadow", arm_shadow))}
    dump["_distances"] = {
        f"{a}|{b}": identity.distance(fps[a], fps[b])
        for i, a in enumerate(names) for b in names[i + 1:]}
    dump["_first_arm_narrate"] = arm_grow["narrate"]
    with io.open(out, "w", encoding="utf-8") as fh:
        json.dump(dump, fh, ensure_ascii=False, indent=2)
    print()
    print(f"原始读数：{out}")
    print()
    print("乙 · 自己长 —— 它在 idle 里自言自语了什么（末 12 行）：")
    for ln in arm_grow["narrate"][-12:]:
        print(f"    {ln}")


if __name__ == "__main__":
    main()
