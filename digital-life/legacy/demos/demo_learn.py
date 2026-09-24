"""数字生命 · 自主学习 —— 不靠人喂：自己补 → 验证 → 沉淀   公理 4 / §21 / §22 / §25

零第三方依赖。§16–§24 把"发现不会 → 自己动手 → 验证"整条链造完了，
但有一个缺口一直没人管：

    学过的东西，下次还要重新花钱；撞过的墙，下次还要重新撞一遍。

本章补上**沉淀**这一环（§25），三本新账本：

    ① 事实卡（mind/facts.py）     查到、核实过的说法 → 成卡
                                  下次同类问题先翻卡（2ms），不用再惊动外人
    ② 自长的细桶（classify.grow） 同一个桶反复撞墙、问题共享一个实词
                                  → 长出新细桶（分类照旧只看题面）
    ③ 复盘与经验卡（mind/reflect.py） 空闲时回头想：哪儿老摔倒？
                                  全败的路 → 否决（只改排序，不改信任）

⚠️ 一条贯穿全章的铁律：**没有证人的知识绝不成卡**（真值传染，§18.3）。
翻卡通路比上网便宜，一张没核实的卡会**优先**被命中、当前提、繁殖污染 ——
所以写卡只有两个入口：§18 结案（证人坐实）、§22 判审定案（精确锚）。

用法：
    python demo_learn.py               # 有啥演啥：搜索 / LM Studio 任配
    python demo_learn.py --fast        # 少生成 token
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from layers.l1_reflex import ReflexArc
from life.affect import AffectField
from life.drives import Drive, DriveField
from mind import classify
from mind.efficacy import EfficacyLedger
from mind.facts import FactLedger
from mind.judge import Judge
from mind.loop import AnswerEngine
from mind.pending import PendingLedger
from mind.reflect import LessonLedger
from mind.routes import RouteLedger
from organs.lmstudio import LMStudio, make_llm_tool
from organs.toolbox import Tool, Toolbox
from organs.websearch import WebSearch, make_search_tool

HZ = 10.0


def hr(ch: str = "─", n: int = 86) -> None:
    print(ch * n)


def head(title: str) -> None:
    print()
    hr("═")
    print(f"  {title}")
    hr("═")


def n_vec(text: str) -> list[float]:
    from layers.l0_perception import encode
    return encode(text)


# ═══════════════════ 内核（对"学习"一无所知）═══════════════════
class Kernel:
    """最小内核。⚠️ 没有一行代码知道"事实卡""复盘"是什么 ——
    它们只是三本账本 + 一个便宜的 Tool：有名、有成本、会失手、可拔掉。"""

    def __init__(self, tools=(), facts: FactLedger | None = None,
                 lessons: LessonLedger | None = None):
        self.drives = DriveField([
            Drive("competence", 0.75, 0.55, 1.00, drift=-0.010, weight=1.5),
            Drive("curiosity",  0.75, 0.35, 1.00, drift=-0.012, weight=0.8),
            Drive("energy",     0.50, 0.20, 1.00, drift=+0.008, weight=0.4),
        ], tick_hz=HZ)
        self.affect = AffectField(lam=0.95, tick_hz=HZ)
        self.efficacy = EfficacyLedger()
        self.facts = facts if facts is not None else FactLedger()
        self.lessons = lessons if lessons is not None else LessonLedger()
        self.toolbox = Toolbox({})
        for t in tools:
            self.toolbox.register(t)
        self.pending = PendingLedger()
        self.pending.on_verified = self._on_verified
        self.routes = RouteLedger()
        self.judge = Judge()
        self.engine = AnswerEngine(ReflexArc(), self.efficacy, self.toolbox,
                                   pending=self.pending, routes=self.routes,
                                   judge=self.judge,
                                   lessons=self.lessons, facts=self.facts)
        self.beats = 0
        self._now = 0.0

    def _on_verified(self, cand, truth: str) -> None:
        """§18 结案（证人点头）→ 报给卡账本。铁律在 learn 里把关。"""
        srcs = {s for s, _ in (cand.weighed or ())} or {cand.source or "?"}
        learned = self.facts.learn(cand.query, cand.sig, truth or cand.claim,
                                   "+".join(sorted(srcs)), verified=True,
                                   witness=cand.witness, now=self._now)
        if learned:
            print(f"    ★ 学进一张卡：「{cand.query}」→"
                  f"「{(truth or cand.claim)[:44]}」（证人={cand.witness}）")
        else:
            print(f"    ✗ 没学：这条说法没有资格成卡"
                  f"（facts_blocked={self.facts.blocked}）")

    def step(self) -> None:
        self.beats += 1
        self._now = self.beats / HZ
        self.drives.step()

    def ask(self, q: str) -> None:
        self.beats += 1
        self._now = self.beats / HZ
        r = self.engine.answer(q, vec=n_vec(q), now=self._now)
        tag = {"weak": "（⚠待核实）", "abstain": "", "stuck": "",
               "memory": "（翻卡·学过的）"}.get(r.route, "")
        print(f"  问：「{q}」")
        said = r.answer if r.answer else (r.reason or "（没说，但也没崩）")
        print(f"    → 通路={r.route}  出处={r.via or '—'}{tag}")
        print(f"    → 它说：{said}")

    def accounts(self) -> str:
        return {t.name: f"{t.calls}次/失手{t.fails}" for t in self.toolbox.tools}


def make_narrow(name: str, keyword: str,
                triggers=("事实查询", "泛泛交谈", "纪年事件"),
                cost_ms: int = 1) -> Tool:
    """一个**真实但窄**的器官：只认一个关键词，认不出就答不上来。

    它和"永远失败"的假器官不同 —— 它总体是**可靠**的（ Warm 起来之后
    失手率很低），只是在这一类问题上全败。复盘否决要演示的正是这种：
    一个好器官 + 一条对它来说不通的路。
    """
    def fn(args: dict) -> dict:
        q = str(args.get("query", ""))
        if keyword in q:
            return {"ok": True, "value": f"{keyword}上有记载",
                    "shown": f"{name}说：{keyword}上有相关记载"}
        return {"ok": False, "err": "没找到可说的结果"}
    return Tool(name=name, capability=f"只查「{keyword}」（窄器官）",
                triggers=triggers, cost_ms=cost_ms, fn=fn, exact=False)


# ═══════════════════ 主流程 ═══════════════════
def main() -> None:
    ap = argparse.ArgumentParser(description="数字生命 · 自主学习")
    ap.add_argument("--fast", action="store_true", help="少生成 token")
    args = ap.parse_args()

    hr("═")
    print("数字生命 · 自主学习 —— 发现不会 → 自己补 → 验证 → 沉淀")
    print("三本新账本：事实卡（§25.1）· 自长细桶（§25.2）· 复盘经验卡（§25.3）")
    print("铁律：没有证人的知识绝不成卡 —— 翻卡比上网便宜，脏卡会繁殖污染")
    hr("═")

    # ───────── 幕 0：探测外挂 ─────────
    head("幕 0 · 探测外挂（不在场不是错误，是器官缺失）")
    lm = LMStudio()
    lm_ok = False
    try:
        lm_ok = lm.available()
    except Exception:
        lm_ok = False
    ws = WebSearch()
    ws_ok = ws.available()
    print(f"  本地模型    LM Studio {'✓ 在线' if lm_ok else '✗ 不在场'}")
    print(f"  网络搜索    [{'✓ 在线' if ws_ok else '✗ 不在场'}] 源={ws.provider}")

    # 跨身体共享的两本学习账（公理 4：身体可以换，账本不行）
    facts = FactLedger()
    lessons = LessonLedger()

    # ───────── 幕 1：知识内化 —— 学费交一次 ─────────
    head("幕 1 · 知识内化：第一次花学费，第二次翻自己的卡")
    if ws_ok:
        tools = [make_search_tool(ws, triggers=("事实查询", "泛泛交谈", "纪年事件"))]
        if lm_ok:
            llm = make_llm_tool(lm, name="llm")
            llm.triggers = ("事实查询", "泛泛交谈", "纪年事件")  # 让本地模型也进事实桶 —— 两家才好对质
            tools.append(llm)
        k1 = Kernel(tools, facts=facts, lessons=lessons)
        print("  第一遍（没学过 → 只能去问外人）：")
        k1.ask("黑洞里面是什么")
        print(f"    器官账：{k1.accounts()}")
        # §18 结案：人点头 —— 这是学习真正发生的那一刻
        open_c = k1.pending.open()
        cand = open_c[-1] if open_c else None
        if cand is not None:
            print(f"    —— 人在旁边点了个头：「{cand.claim[:30]}…」这话靠谱")
            k1.pending.verify(cand.cand_id, ok=True, now=k1._now,
                              witness="人", truth=cand.claim)
        print()
        if not facts.cards:
            print("  没成卡（只有一家之词、没人核实 —— 学习需要证人，如实跳过第二遍）")
        else:
            print("  第二遍（加个前缀换个说法 —— 学过的东西，不该再花钱）：")
            web_before = ws.calls
            k1.ask("请问黑洞里面是什么？")
            print(f"    器官账：{k1.accounts()}   （搜索在第二遍里被叫"
                  f" {ws.calls - web_before} 次）")
            print(f"    卡账：{facts.stats()}")
            print("  ★ 答案是从**自己的卡**上翻出来的（档 1.5，记忆位），"
                  "不是网上查回来的（2000ms）。")
            print("  ★ 话里带着来源和证人 —— 记忆开口也要报出处（§19）。")
    else:
        print("  （网络不在场 —— 没有外人可问，也就没有学费可交，这幕如实跳过）")
        print(f"  卡账：{facts.stats()}   ★ facts_blocked>0：没证人的话，一张卡都不许成")

    # ───────── 幕 2：换身体 —— 公理 4 ─────────
    head("幕 2 · 换身体：器官没了，学过的东西还在（公理 4）")
    if facts.cards:
        k2 = Kernel([], facts=facts, lessons=lessons)   # 新身体：一件外挂都没有
        k2.ask("黑洞里面是什么")
        print(f"    器官账：{k2.accounts()}   ← 这个身体上根本没有搜索器官")
        print("  ★ 身体整组换掉，账本装回来 —— 学过的东西跟着人走，不跟着器官走。")
    else:
        print("  （上一幕没学到卡 —— 没东西可带，如实跳过）")

    # ───────── 幕 3：自长的细桶 —— 摔多了，回头看 ─────────
    head("幕 3 · 自长的细桶：同一类墙撞三遍，长出一个新桶（§25.2）")
    k3 = Kernel([], facts=FactLedger(), lessons=lessons)
    print("  问三遍没人答得上来的问题（这个身体上没有会查的家伙）：")
    for q in ("马拉松全程是多少", "马拉松世界纪录是多少", "马拉松的起源是什么"):
        k3.ask(q)
    print(f"  撞墙台账：{lessons.stats()['learn_misses']} 次，"
          f"挂在「事实查询」桶上没人管")
    print()
    print("  空闲了 —— 复盘一次：")
    for card in lessons.reflect(routes=k3.routes):
        print(f"    经验卡：{card}")
    q = "马拉松比赛全程有多长"
    print()
    print(f"  再问一句：「{q}」")
    print(f"    之前它的归类：{classify.signature_at(q, 1)}（粗桶）")
    print(f"    现在它的归类：{classify.signature(q)}"
          f"  阶梯：{classify.ladder(q)}")
    k3.ask(q)
    print(f"    ★ 分类偷看结果的次数：{classify.peeks()}（恒 0 —— "
          f"长桶的决定看了结果，长出来的分类器仍只查词）")
    print("  ★ 新桶还不等于会答 —— 路要一步步学：先退粗桶借，借不到就诚实说不知道。")

    # ───────── 幕 4：复盘否决 —— 好器官也会走死路 ─────────
    head("幕 4 · 复盘否决：总体可靠的器官在这一类上全败 → 排到队尾"
         "（只改排序，不改信任）")
    k4 = Kernel([make_narrow("wiki", "维基", cost_ms=1),
                 make_narrow("bige", "百科", cost_ms=5,
                             triggers=("事实查询",))],
                facts=FactLedger(), lessons=lessons)
    print("  先让 wiki 干它擅长的活（攒下总体可靠的好名声）：")
    for q in ("去维基看看今天的更新", "维基上怎么说这个词条", "帮我在维基查资料"):
        k4.ask(q)
    print(f"    wiki 可靠度涨到：{k4.toolbox.get('wiki').reliability:.0%}"
          f" —— 好器官，队首当之无愧")
    order = [t.name for t in k4.toolbox.candidates("事实查询", k4.routes)]
    print(f"    事实查询的候选顺序：{order}")
    print()
    print("  但这一类问题上它连败两次（它只会查「维基」一个词）：")
    for q in ("珠峰有多高", "长江有多长"):
        k4.ask(q)
    print("    ★ 档 5 只试最靠谱的一家 —— wiki 失手就弃答，bige 根本没轮到。")
    print()
    print("  空闲了 —— 复盘一次：")
    for card in lessons.reflect(routes=k4.routes):
        print(f"    经验卡：{card}")
    order2 = [t.name for t in k4.toolbox.candidates("事实查询", k4.routes)]
    print(f"    现在的候选顺序：{order2}   ← wiki 退到 bige 后面"
          f"（门后留一条缝：还能被试到）")
    print(f"    可靠度账原样没动：wiki={k4.toolbox.get('wiki').reliability:.0%}")
    print()
    print("  同类问题再问一句 —— 这回头一个上场的就是 bige 了：")
    k4.ask("百科里说珠峰有多高")
    print(f"    器官账：{k4.accounts()}")

    # ───────── 幕 5：拔掉学习 —— 退化，但不死 ─────────
    head("幕 5 · 拔掉测试：学习是器官，拔了难受，但活着（§15.2）")
    if facts.cards:
        facts.detach()
        k5 = Kernel([], facts=facts, lessons=lessons)
        k5.ask("黑洞里面是什么")
        print("    ★ 卡就在账本上，但翻卡器官被拔了 → 退化成答不上来。")
        facts.attach()
        k5.ask("黑洞里面是什么")
        print("    ★ 插回来 → 马上又会了。**知识在账本里，不在这个进程里。**")
    else:
        print("  （没有卡可翻 —— 演对照的另一侧：复盘拔掉）")
    lessons.detach()
    before = lessons.stats()["learn_reflections"]
    out = lessons.reflect()
    print(f"    复盘被拔掉：reflect 跑了 → 产出 {len(out)} 张卡"
          f"（复盘次数 {lessons.stats()['learn_reflections'] - before}）—— 不再回头想，但照常活着")
    lessons.attach()

    # ───────── 收尾 ─────────
    print()
    hr("═")
    print("  收尾 · 学习账本总账")
    hr("═")
    print(f"    事实卡：{facts.stats()}")
    print(f"    经验卡：{lessons.stats()}")
    print(f"    自长细桶：{classify.stats()}")
    print()
    print("  本章三本账本都在铁律之内：")
    print("    事实卡 → 没有证人不成卡（真值传染，§18.3）")
    print("    细桶   → 分类器照旧只看题面（peeks 恒 0，§23 边界一）")
    print("    复盘   → 否决只改排序，不改信任（§21/§22 同一条规矩）")


if __name__ == "__main__":
    main()
