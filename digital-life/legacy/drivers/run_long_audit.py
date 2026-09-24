# -*- coding: utf-8 -*-
"""长时程运行审查 —— 让它连跑 1 小时模拟时间，再审计「学习/涌现是否自然发生」。

═══════════════════════════════════════════════════════════════════
  和 run_live.py 的区别：那个是「演一场」（180s 固定剧本），这个是「过日子」
═══════════════════════════════════════════════════════════════════

长跑要回答的问题不是"它能不能答对"，而是：

    ① 学习账本**在自然流量下**长不长？（卡 / 长桶 / 否决 / 经验卡）
    ② 涌现补丁在长跑里干了什么？（相关降级次数、卡命中入账次数）
    ③ 会不会崩、会不会说谎（理由与事实对不上）、指标有没有假曲线？
    ④ 无人核实的时段里，铁律闸门（blocked）是不是在正常工作？

⚠️ 关于「证人」的诚实声明：脚本里有一个 `human_verify()` —— 它**扮演人**，
   在固定时刻核实已知答对的问题。这不是作弊，是模拟真实部署里"旁边有人"；
   但报告里必须写清"卡上的证人 = 剧本扮的人"，否则结论是假的。
   加 `--no-witness` 可以跑无人核实的对照（此时卡应恒为 0 —— 铁律使然）。

用法：
    python run_long_audit.py --secs 3600            # 1 小时模拟，带证人
    python run_long_audit.py --secs 600 --no-witness # 10 分钟，无证人对照
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
import time as _time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from run_live import HZ, MYSTERIES, Life          # 全栈装配复用，不复制一份

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "store")

# ═══════════════════ 剧本扮的「人」：只核实它**确实知道**的事 ═══════════════════
# 键是问题原文（归一化后比对），值是真值。不认识的问题一律不碰 ——
# 一个乱点头的证人和没有证人一样糟。
HUMAN_TRUTHS = {
    "光合作用是什么": "植物把光能变成化学能的过程",
    "光合作用是怎么回事": "植物把光能变成化学能的过程",
    "猫住在哪里": "猫一般和人类住在一起，也有流浪猫",
    "400 的一半是多少": "200",
    "2000 年发生了什么": "2000 年是千禧年，全球庆祝了新年",
}


def build_script(secs: float) -> list[tuple[float, str, str]]:
    """长跑剧本：卡沉淀 → 换问法复用 → 撞墙（长桶/否决原料）→ 大段独处。

    排布的用意，每一段都对应一个要审计的行为：
      幕 1  同一问题多种问法    → 卡沉淀 + 换问法免网命中
      幕 2  一组共词的冷门问题  → 撞墙台账 → 空闲复盘的原料（长桶 / 否决）
      幕 3  大段沉默（无事件）  → 自主通路 + 复盘自然触发
      幕 4  再问一遍幕 1 的事   → 验证"学过的东西第二次还花不花钱"
      幕 5  同一组共词问题再撞  → 长桶之后新桶从零记账，看它怎么走
      幕 6  收尾：相关问法（带疑问词）→ 验证 E1 降级护栏在自然流量里生效
    """
    ev: list[tuple[float, str, str]] = []
    q = lambda t, x: ev.append((t, "say", x))
    s = lambda t, x: ev.append((t, "tell", x))

    # ---- 幕 1：教它三件事（换着问法问，人核实）----
    for i, x in enumerate(["光合作用是什么", "光合作用是怎么回事",
                           "请问光合作用是什么", "你说光合作用是什么"]):
        q(12 + i * 30, x)
    q(150, "猫住在哪里")
    q(200, "400 的一半是多少")
    s(240, "今天天气不错")

    # ---- 幕 2：一组共词的冷门问题（撞墙 → 复盘的原料）----
    for i, x in enumerate(["马拉松怎么练配速", "马拉松比赛怎么补给",
                           "马拉松历史上的最快纪录", "马拉松为什么叫马拉松",
                           "马拉松的训练周期多长", "马拉松补水的间隔多久"]):
        q(300 + i * 90, x)

    # ---- 幕 3：独处时段（剧本留白，自主通路自己动）----
    q(1000, "鲸鱼睡觉会做梦吗")
    q(1060, "鲸鱼一次能潜多深")
    q(1120, "鲸鱼是靠什么呼吸的")
    s(1180, "今天有点想喝热汤")

    # ---- 幕 4：再问一遍教过的事（看卡有没有省下外出的钱）----
    for i, x in enumerate(["光合作用是什么", "猫住在哪里", "400 的一半是多少",
                           "光合作用是怎么回事", "光合作用是什么"]):
        q(1400 + i * 60, x)

    # ---- 幕 5：同一组共词问题再撞一遍（长桶之后的新桶从零记账）----
    for i, x in enumerate(["马拉松怎么练配速", "马拉松比赛怎么补给",
                           "马拉松赛前怎么吃"]):
        q(2000 + i * 80, x)
    s(2280, "窗外有只鸟叫了两声")

    # ---- 幕 6：相关问法（带疑问词）→ E1 降级护栏的自然流量验证 ----
    q(2600, "光合作用需要什么条件")
    q(2700, "光合作用晚上也进行吗")
    q(2800, "猫住在哪里")
    q(2900, "马拉松怎么练配速")
    q(3100, "光合作用是什么")
    s(3300, "明天好像要下雨")

    return sorted([e for e in ev if e[0] < secs], key=lambda x: x[0])


class LongRun:
    """把 Life 包一层：只读地插桩，记录长跑最关心的那几个数。"""

    def __init__(self, lm, express_model, extra_tools, witness: bool):
        self.life = Life(lm=lm, express_model=express_model,
                         extra_tools=extra_tools)
        self.witness = witness
        self.counters = {
            "asks": 0, "answers": 0, "memory_hits": 0,
            "related_downgrades": 0, "verified": 0, "refused_unknown": 0,
        }
        self.events: list[tuple[float, str]] = []
        self._wrap()
        self._verified_cand_ids: set[str] = set()

    def _wrap(self) -> None:
        """插桩 —— 只在外面数数，不动任何内部状态。"""
        life = self.life
        orig_answer = life.engine.answer

        def wrapped_answer(text, vec, now=0.0):
            self.counters["answers"] += 1
            r = orig_answer(text, vec, now)
            if getattr(r, "route", "") == "memory":
                self.counters["memory_hits"] += 1
                if str(getattr(r, "answer", "")).startswith("我想起一件相关的事"):
                    self.counters["related_downgrades"] += 1
                self.events.append((life.t, f"CARD  「{text}」→ 翻卡命中（没花网费）"))
            return r

        life.engine.answer = wrapped_answer

        orig_attempt = life.agency.attempt

        def wrapped_attempt(goal, mono, supervised=False):
            act = orig_attempt(goal, mono, supervised)
            if act.kind == "memory":
                self.counters["memory_hits"] += 1
                if str(getattr(act, "answer", "")).startswith("我想起一件相关的事"):
                    self.counters["related_downgrades"] += 1
                self.events.append((life.t, f"CARD* 自主目标「{goal.query}」→ 翻卡"))
            return act

        life.agency.attempt = wrapped_attempt

    # ---------------- 剧本扮的人 ----------------
    def human_verify(self) -> None:
        """在固定时刻核实**认识**的挂起候选。不认识的、错了的，一律不碰。"""
        if not self.witness:
            return
        life = self.life
        for c in life.pending.open():
            if c.cand_id in self._verified_cand_ids:
                continue
            truth = HUMAN_TRUTHS.get(str(c.query).strip())
            if truth is None:
                continue
            life.pending.verify(c.cand_id, True, life.t, witness="人（剧本）",
                                truth=truth)
            self._verified_cand_ids.add(c.cand_id)
            self.counters["verified"] += 1
            self.events.append((life.t, f"VERIFY 人核实「{c.query}」→「{truth[:20]}」"))

    # ---------------- 跑 ----------------
    def run(self, secs: float, script) -> None:
        life = self.life
        script_map = {int(round(t * HZ)): (t, k, x) for t, k, x in script}
        total = int(secs * HZ)
        # 人核实窗口：每次提问后 10 秒检查一次挂起账本
        verify_ticks = {int(round((t + 10) * HZ)) for t, k, _ in script if k == "say"}
        for i in range(total):
            life.tick(script_map.get(i))
            if i in verify_ticks:
                self.human_verify()
        return total


def probe_organs():
    """和 run_live.main 同一套探测 —— 缺席不是错误，是器官缺失（§15.2）。"""
    lm = express_model = None
    extras = []
    try:
        from organs.lmstudio import DEFAULT_EXPRESS_MODEL, LMStudio
        cand = LMStudio()
        if cand.models(timeout=6.0):
            lm, express_model = cand, DEFAULT_EXPRESS_MODEL
    except Exception:
        pass
    try:
        from organs.websearch import WebSearch, make_search_tool
        ws = WebSearch()
        if ws.available():
            extras.append(make_search_tool(ws))
    except Exception:
        pass
    try:
        from organs.clouder import make_cloud_tool
        ct = make_cloud_tool()
        if ct is not None:
            ct.triggers = ("泛泛交谈", "纪年事件")
            extras.append(ct)
    except Exception:
        pass
    return lm, express_model, extras


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--secs", type=float, default=3600.0, help="模拟时长（秒）")
    ap.add_argument("--no-witness", action="store_true",
                    help="不要证人 —— 对照：此时事实卡应恒为 0（铁律使然）")
    ap.add_argument("--bare", action="store_true",
                    help="裸身跑：不装 LLM、不装外挂（只剩内置 calc/clock/lookup）"
                         "—— 复盘的原料（撞墙/全败）只有在逆境里才够多")
    ap.add_argument("--tag", default="", help="输出文件名后缀")
    args = ap.parse_args()

    if args.bare:
        lm, express_model, extras = None, None, []
        print("器官：裸身（无 LLM / 无外挂）—— 拔掉测试的日常形态")
    else:
        lm, express_model, extras = probe_organs()
        print(f"器官：LM Studio {'在线' if lm else '缺席'} / 外挂 {len(extras)} 件 / "
              f"证人 {'在场（剧本扮的人）' if not args.no_witness else '不在场（对照）'}")

    L = LongRun(lm, express_model, extras, witness=not args.no_witness)
    script = build_script(args.secs)
    print(f"长跑：{args.secs:.0f} 秒模拟时间（{int(args.secs * HZ)} tick），"
          f"剧本 {len(script)} 个事件\n")

    t0 = _time.perf_counter()
    total = L.run(args.secs, script)
    wall = _time.perf_counter() - t0

    life = L.life
    tag = args.tag or ("with_witness" if not args.no_witness else "no_witness")
    report = os.path.join(OUT_DIR, f"observe_long_{tag}.html")
    life.instrument.write(report)
    na = sorted(life.instrument.unavailable)

    # ---- 账本快照（审计的原始素材）----
    snap = {
        "tag": tag, "secs": args.secs, "ticks": total, "wall_s": round(wall, 1),
        "counters": L.counters,
        "facts": life.facts.stats(),
        "lessons": life.lessons.stats(),
        "routes": life.routes.stats(),
        "pending": life.pending.stats(life.t),
        "judge": life.judge.stats(),
        "efficacy": life.efficacy.stats(),
        "think": life.thinker.stats(),
        "agency": life.agency.stats(),
        "engine": life.engine.stats(),
        "classify": __import__("mind.classify", fromlist=["stats"]).stats(),
        "toolbox": life.toolbox.stats(),
        "unavailable_metrics": na,
        "facts_cards": life.facts.dump(),
        "lesson_cards": life.lessons.dump(),
        "route_vetoes": sorted(f"{s}→{t}" for s, t in life.routes.vetoes),
        "grown_buckets": sorted(
            k for k in __import__("mind.classify",
                                  fromlist=["_GROWN"])._GROWN),
        "sample_events": [f"[t={t:.0f}] {m}" for t, m in L.events[-40:]],
    }
    jout = os.path.join(OUT_DIR, f"long_audit_{tag}.json")
    with io.open(jout, "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=2)

    # ---- 打印审计摘要 ----
    print("═" * 70)
    print(f"长跑结束：{args.secs:.0f}s 模拟 / {wall:.0f}s 真实（{wall / max(1, total) * 1000:.1f}ms per tick）")
    print("═" * 70)
    f_, l_, r_ = snap["facts"], snap["lessons"], snap["routes"]
    print(f"  事实卡：{f_['facts_cards']} 张（成卡 {f_['facts_learned']} 次 / "
          f"免网命中 {f_['facts_uses']} 次 / 铁律拦下 {f_['facts_blocked']} 次）")
    print(f"  复盘：{l_['learn_reflections']} 次 → 经验卡 {l_['learn_lessons']} 张 / "
          f"否决 {l_['learn_vetoes']} 条 / 自长细桶 {l_['learn_grown']} 个 / "
          f"撞墙 {l_['learn_misses']} 次")
    print(f"  通路账：记录 {r_['route_records']} 条、已学会 {r_['route_known']} / "
          f"新学会 {r_['route_learned']} / 被经验提前 {r_['route_used']} / "
          f"借路成功 {r_['route_leaps']} / 经验探路 {r_['route_explored']}")
    print(f"  插桩：提问 {L.counters['answers']} 次，翻卡命中 {L.counters['memory_hits']} 次，"
          f"其中降级为「相关的事」{L.counters['related_downgrades']} 次，"
          f"人核实 {L.counters['verified']} 次")
    print(f"  待核实账：{snap['pending']}")
    print(f"  自长桶：{snap['grown_buckets'] or '（无）'}")
    print(f"  否决集：{snap['route_vetoes'] or '（无）'}")
    print(f"  思维：{snap['think']}")
    print(f"  自主：{snap['agency']}")
    print(f"  观测报告：{report}（{'全部有数据源' if not na else '缺数据源：' + ', '.join(na)}）")
    print(f"  账本快照：{jout}")
    print()
    print("  末段事件：")
    for line in snap["sample_events"][-18:]:
        print(f"    {line}")


if __name__ == "__main__":
    main()
