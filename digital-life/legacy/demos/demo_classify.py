#!/usr/bin/env python
"""分类颗粒度演示 —— 桶要细到能分开两件事，但粗到能攒够样本。（规格 §23）

跑法：
    python demo_classify.py

═══════════════════════════════════════════════════════════════════
  这一章补的，是 §21 幕 5 亲手撞出来的那个洞
═══════════════════════════════════════════════════════════════════

§21 结尾留了一句话：

    「经验能学的粒度，不可能比分类的粒度更细。」

当时撞出来的形状很具体：**一个桶里装了两回事。**

    「400 的十分之一是多少」  → 算术（计算器能做）
    「2000 年发生了什么」    → 根本不是算术（计算器只会报错）
    两个都叫 → 「含数字的其他问题」

于是「这一类该不该走 calc」这个问题**没有唯一答案**：一半是，一半不是。
通路账本（§21）和判断账本（§22）都是按类别记账的 —— 桶里混着，
桶上的统计就是两股反向力量互相抵消，权重永远在中线附近晃。

    两章同时失效，不是因为那两章写错了，是因为**骨头歪了**。

═══════════════════════════════════════════════════════════════════
  两条边界（这一章的地基）—— 详细论证见 mind/classify.py 的文件头
═══════════════════════════════════════════════════════════════════

  边界一  **分类只许看「问题」，一个字都不许看「结果」。**
          反例：把"上次 calc 答对的那批"单独分成一类 → calc 在这一类里
          **永远 100%**，因为它被判进来的**依据**就是它答对了。
          这是自己给自己发证书，§18.3「自洽地错」的又一个变体。
          物理保证：分类函数的入参**只有 text**，结果根本进不来。

  边界二  **回退方向写死：只能「细 → 粗」。** 不许反向，不许挑「最准的那一级」。
          反例：若"用哪一级"可学，它必然用**最粗**的那一级 ——
          粗桶样本最多、胜率最稳、看起来最可信。刚拆开的桶又被合回去。

  ⚠️ 两条边界是**咬合**的：正因为不许看结果，我们就**没法知道**哪级更准；
     所以回退只能是机械的「够厚用细的，不够爬回粗的」。**边界二是边界一逼出来的。**

═══════════════════════════════════════════════════════════════════
  这一章没有肌肉
═══════════════════════════════════════════════════════════════════

它刻意**不加任何学习**。可学的东西（排序 / 权重 / 经验）全在 §21 §22 那两块肌肉上；
这一章的产出，是让那两块肌肉**终于对得上骨头**。

  五幕各自的看点：
    幕 1  对照组 —— 把细分类拔掉：同一个粗桶里 3 胜 3 负，**一条路都没学到** ★
    幕 2  拆桶   —— 同样的 3 胜 3 负，**学到了两条**（一条该走、一条不该走）★★
    幕 3  更硬一档 —— 出处从「借粗桶的」变成「自己的」
    幕 4  同一张表，两条通路 —— 被问到 / 自己惦记，归的是同一批桶
    幕 5  它会错 —— 分类只看问题：同一个问题问多少次，签名一个字都不变 ★

  而幕 5 会顺手暴露下一章的待定问题：**退路不会被自家证据关掉。**
"""
from __future__ import annotations

import sys

from layers.l0_perception import Perceiver
from layers.l1_reflex import ReflexArc
from life.goals import GoalStore
from mind import classify
from mind.agency import Agency
from mind.classify import (GRAIN_DECAY, LEVELS, grain, ladder, signature,
                           signature_at, split_children)
from mind.efficacy import EfficacyLedger
from mind.loop import AnswerEngine
from mind.pending import PendingLedger
from mind.routes import LEARN_MIN, RouteLedger, kin
from observe import Instrument
from organs.toolbox import Toolbox

W = 84
PERCEIVE = Perceiver()
FACTS = {"光合作用": "植物把光能变成化学能的过程"}

# 那个混装的粗桶 —— 所有数字问题以前都住这儿
COARSE = "含数字的其他问题"

ROUTE_CN = {
    "reflex": "反射命中（内化过的路）",
    "local": "本地直觉",
    "tool": "用了器官",
    "weak": "器官说了，但只算「说法」",
    "stuck": "器官被拔掉了",
    "abstain": "说不知道",
    "human": "转去问人",
}

BUCKET_CN = {
    "分数换算": "分数换算（像「400 的十分之一是多少」）",
    "纪年事件": "纪年事件（像「2000 年发生了什么」）",
    "时刻数字": "时刻数字",
}


# ═══════════════════════════════════════════════════════════════════
#  一个「它」
# ═══════════════════════════════════════════════════════════════════

class Brain:
    """思维引擎 + 自主推进器，两条通路**共用同一本账、同一张分类表**。

    ⚠️ 「同一张分类表」这一条是幕 4 的证据：分类不是某条通路私有的，
       它是全系统共用的一块骨头（`mind/classify.py`，模块级）。
    """

    def __init__(self):
        self.reflex = ReflexArc()
        self.efficacy = EfficacyLedger()
        self.toolbox = Toolbox(FACTS)
        self.pending = PendingLedger()
        self.routes = RouteLedger()
        self.engine = AnswerEngine(self.reflex, self.efficacy, self.toolbox,
                                   pending=self.pending, routes=self.routes)
        self.goals = GoalStore()
        self.agency = Agency(self.goals, self.efficacy, self.toolbox,
                             pending=self.pending, routes=self.routes)

    def ask(self, text: str, t: float = 0.0):
        return self.engine.answer(text, PERCEIVE.perceive(text)["embedding"],
                                  now=t)

    def pursue(self, query: str, intent: str, t: float = 0.0):
        g = self.goals.add(intent, urgency=0.70, origin="endogenous",
                           query=query)
        return self.agency.attempt(g, mono=t)


def say(t: float, kind: str, msg: str) -> None:
    print(f"  [t={t:4.1f}s] {kind:<10} {msg}")


def head(n: int, title: str, sub: str) -> None:
    print()
    print("─" * W)
    print(f"  幕 {n}　{title}")
    print(f"        {sub}")
    print("─" * W)


def report(res, t: float, question: str) -> None:
    """把"它怎么答的"和"它为什么这么答"一起打出来。"""
    sig = res.sig
    route = ROUTE_CN.get(res.route, res.route)
    print(f"  问：{question}")
    print(f"      归类 → {sig}　（族：{' → '.join(kin(sig))}）")
    gl = grain(sig)
    if gl:
        print(f"      阶梯 → {' → '.join((sig,) + gl)}　"
              f"（细 → 粗：样本不够时往粗桶退，打 {GRAIN_DECAY} 折）")
    if res.abstained:
        print(f"      结果 → ✗ {route}")
        print(f"      它说 → 「我不知道 —— {res.reason}」")
    else:
        tag = "精确" if res.exact else ""
        via = f"　来路={res.via}" if res.via else ""
        print(f"      结果 → ✓ {route}　工具={res.tool_used or '—'}　{tag}{via}")
        print(f"      它说 → 「{res.answer}」")
    print()


def ledger(led: RouteLedger, title: str = "账本") -> None:
    d = led.dump()
    if not d:
        print(f"      {title}：（空 —— 一条路都没记下）")
        return
    print(f"      {title}：")
    for line in d:
        print(f"        · {line}")


def wins_of(w: float, tries: int) -> int:
    """Beta(1,1) 反解胜场数 —— 权重 = (胜+1)/(次+2)。"""
    return round(w * (tries + 2) - 1)


# ═══════════════════════════════════════════════════════════════════
#  五个桶里的问题
# ═══════════════════════════════════════════════════════════════════

ARITH = [
    "546 乘以 852 等于多少",
    "78 乘以 91 等于多少",
    "123 加上 456 等于多少",
    "1440 除以 12 等于多少",
]
FRAC = [
    "400 的十分之一是多少",
    "3600 的十分之一是多少",
    "7200 的十分之一是多少",
]
YEAR = [
    "2000 年发生了什么",
    "3000 年发生了什么",
    "4000 年发生了什么",
]


# ═══════════════════════════════════════════════════════════════════
#  幕 1：对照组 —— 先把细分类拔掉
# ═══════════════════════════════════════════════════════════════════

def act1() -> None:
    head(1, "对照组：一个粗桶",
         "把细分类拔掉，回到 §21 时代 —— 看那 3 胜 3 负学出了什么 ★")

    print("  先说清楚这一幕要证明什么。")
    print()
    print("  后面几幕里，它会遇到两类数字问题：")
    print(f"      「{FRAC[0]}」　→ 计算器**能做**")
    print(f"      「{YEAR[0]}」　→ 计算器**只会报错**")
    print()
    print("  两类各问 3 次 —— 于是这一个桶里，就是 **3 胜 3 负**。")
    print()
    print("  现在把细分类**拔掉**（`classify.detach()`）——")
    print("  不是把分类删了，是让它退回 §21 时代：**所有数字问题共用一个桶**。")
    print()
    print("  【对照组】一个粗桶，跑这 6 道题：")
    print()

    classify.detach()
    try:
        a = Brain()
        t = 0.0
        for q in ARITH:
            t += 0.1
            a.ask(q, t=t)                 # 先把算术族的底子攒起来
        for q in FRAC + YEAR:
            t += 0.1
            a.ask(q, t=t)

        sig = signature(FRAC[0])
        w, src = a.routes.bias(sig, "calc")
        r = a.routes.direct(sig, "calc")
        print(f"      两类问题的归类**一模一样** → {sig}")
        print(f"      （拔掉细分类之后，「{FRAC[0]}」和「{YEAR[0]}」都归到这儿）")
        print()
        ledger(a.routes, "账本")
        print()
        print(f"      {COARSE} → calc：走 {r.tries} 次通 {r.wins} 次 "
              f"→ 权重 **{r.weight:.2f}**（出处 {src}）")
        print(f"      学过的路 → {a.routes.known(sig) or '[] —— 一条都没有'}")
        print()
        print(f"  ★ {r.weight:.2f} 就是「**一胜一负**」= 什么都没学到 = **中线**。")
        print(f"    3 胜 3 负，两股力量正负相消 ——")
        print(f"    它**没有**学会「这一类该走 calc」，也**没有**学会「这一类不该走 calc」。")
        print(f"    它什么都没学到。这不是它笨，是**桶太粗**。")
        print()
    finally:
        classify.attach()

    print("  → 记住这一幕的数：**一个桶，3 胜 3 负，学到 0 条。**")
    print("    下一幕是同一串问题，只把桶拆开。")
    print()


# ═══════════════════════════════════════════════════════════════════
#  幕 2：拆桶 —— 同样的 3 胜 3 负
# ═══════════════════════════════════════════════════════════════════

def act2() -> Brain:
    head(2, "拆桶：同样的 3 胜 3 负",
         "桶一拆开，同样的战绩学到的不是 0 条，是 2 条 ★★")

    print("  把细分类插回来（`classify.attach()`）。")
    print("  **别的什么都没改** —— 同一批器官、同一本账、同一串问题。")
    print()
    print("  先看这两件事现在是怎么归的（细 → 粗）：")
    for q in (FRAC[0], YEAR[0]):
        lv = ladder(q)
        print(f"      「{q}」　→ {'　→ '.join(lv)}")
    print()
    print(f"      ★ 在**细**那一级，它们分开了。")
    print(f"        在**粗**那一级，它们仍然躺在同一个桶里（{COARSE}）。")
    print()

    a = Brain()
    t = 0.0
    for q in ARITH:
        t += 0.1
        a.ask(q, t=t)
    print("  【实验组】拆桶之后，跑**同样**这 6 道题：")
    print()
    for q in FRAC + YEAR:
        t += 0.1
        a.ask(q, t=t)
    ledger(a.routes, "账本")
    print()

    for s in ("分数换算", "纪年事件"):
        d = a.routes.direct(s, "calc")
        kn = a.routes.known(s)
        verdict = "★已学会" if kn else ""
        print(f"      {s:<10} → calc：走 {d.tries} 次通 {d.wins} 次 "
              f"→ 权重 **{d.weight:.2f}** {verdict}")
    print()
    w_frac = a.routes.direct("分数换算", "calc").weight
    w_year = a.routes.direct("纪年事件", "calc").weight
    print(f"  现在这个它，手里有**两条**结论：")
    print(f"      「分数换算」这一类 → 该走 calc（{w_frac:.2f}，过线 {LEARN_MIN}）")
    print(f"      「纪年事件」这一类 → **别**走 calc（{w_year:.2f}，掉在线下）")
    print()
    print(f"  ★ 注意后半句：**「别走 calc」也是一条学到的东西。**")
    print(f"    旧设计里它永远学不到这条 —— 因为那个桶里的正证据")
    print(f"    每次都把负证据抵消掉。于是它**明知不行还一直试**。")
    print()
    gw, gn = a.routes.grain_weight(COARSE, "calc")
    print(f"  再看那个粗桶自己（它是**算出来的**，不是存下来的）：")
    print(f"      {COARSE} → calc：{gn} 次里通 {wins_of(gw, gn)} 次 "
          f"→ 权重 **{gw:.2f}**")
    print(f"      它仍然是 0.50 —— 因为拆桶**没有篡改证据**，")
    print(f"      只是让证据分门别类地站好了。粗桶 = 子桶之和，如实相加。")
    print()
    print("  ★★ 这一幕的全部证据就一句话：")
    print()
    print("      **同样是 3 胜 3 负 ——**")
    print("      一个桶：学到的结论 **0 条**")
    print("      两个桶：学到的结论 **2 条**（一条该走，一条不该走）")
    print()
    print("      桶拆开，不是把统计变漂亮了，是**让统计第一次说得通**。")
    print()
    return a


# ═══════════════════════════════════════════════════════════════════
#  幕 3：更硬一档 —— 从「借来的」到「自己的」
# ═══════════════════════════════════════════════════════════════════

def act3(a: Brain) -> None:
    head(3, "更硬一档", "出处从「借粗桶的」变成「自己的」—— 证据硬了一档")

    print("  幕 2 之前，「纪年事件」是个**从没出现过的桶**。")
    print("  它第一次遇到时是怎么走的？（回顾一下那一刻）")
    print()
    print("  一个从没出现过的细桶，**一条记录都没有**。于是它退到粗父那一级：")
    print()

    b = Brain()
    t = 0.0
    for q in ARITH:
        t += 0.1
        b.ask(q, t=t)
    for q in FRAC:
        t += 0.1
        b.ask(q, t=t)

    sig = "纪年事件"
    gw, gn = b.routes.grain_weight(COARSE, "calc")
    w0, src0 = b.routes.bias(sig, "calc")
    print(f"      粗桶底下：{' / '.join(split_children(COARSE))} —— 这些细桶")
    print(f"                走过 {gn} 次、通了 {gn} 次 → 粗桶权重 {gw:.2f}")
    print(f"      × GRAIN_DECAY({GRAIN_DECAY}) = **{w0:.2f}**（出处 {src0}）"
          f"　≥ {LEARN_MIN} → 敢试")
    print()
    print(f"  ⚠️ 出处写着 `{src0}` —— 这句话的意思是：")
    print(f"     「这个结论**不是你自己攒的**，是你从粗桶那儿借来的。」")
    print()
    print(f"  于是它试了。试的结果：")
    print()
    res = b.ask(YEAR[0], t=3.0)
    report(res, 3.0, YEAR[0])

    w1, src1 = b.routes.bias(sig, "calc")
    print(f"  现在再看同一个问题：")
    print(f"      幕 3 之前：权重 {w0:.2f}　出处 **{src0}**　← 借来的")
    print(f"      幕 3 之后：权重 {w1:.2f}　出处 **{src1}**　← 自己的")
    print()
    print(f"  ★ 出处从 `grain:{COARSE}` 变成了 `direct`。")
    print(f"    值也从 {w0:.2f} 掉到 {w1:.2f} —— **它变难看了，但它是自己的。**")
    print()
    print(f"  ⚠️ 这里有一个很容易搞反的地方，要说清楚：")
    print(f"     「自己的记录」不代表「更好的记录」。")
    print(f"     借来的 {w0:.2f} 过线、自己的 {w1:.2f} 不过线 —— 而且**自己的更该信**。")
    print(f"     因为借来的那个数，其实是**别人的成绩单**。")
    print()
    print(f"  ★ 一句话：**借来的，再漂亮也是别人的；自己的，再难看也是自己的。**")
    print(f"     从「借」到「自有」，这就是「学会」这两个字的具体形状。")
    print()


# ═══════════════════════════════════════════════════════════════════
#  幕 4：同一张表，两条通路
# ═══════════════════════════════════════════════════════════════════

def act4(a: Brain) -> None:
    head(4, "同一张表，两条通路", "没人问它的时候，它自己惦记 —— 归的还是同一批桶")

    print("  前面三幕都是**被人问到**。现在没人问了 —— 它自己惦记一件事。")
    print()
    q = "7200 的十分之一是多少"
    print(f"      目标：{q}（origin=endogenous —— 拐点是它自己挑的）")
    print(f"      它自己会把这句话归到哪一类？")
    print(f"          → {signature(q)}")
    print(f"      和「被问到」时归的**是同一个桶** —— 因为分类是全系统共用的一张表，")
    print(f"      不是某条通路私有的。")
    print()
    act = a.pursue(q, f"搞清楚 {q}", t=4.0)
    print(f"      结果 → {ROUTE_CN.get(act.kind, act.kind)}　"
          f"工具={act.tool or '—'}　来路={act.via or '—'}")
    print(f"      {act.detail}")
    if act.answer:
        print(f"      它说 → 「{act.answer}」")
    print()
    print(f"  ⚠️ 这一幕的重点是「来路 = {act.via}」出现在**自主推进**这条通路上。")
    print("     两条通路（被别人问 / 自己惦记）共用同一本账、**同一张分类表** ——")
    print("     不共用的话，「被问出来的经验」和「自己琢磨出来的经验」")
    print("     会分裂成两套，而它们是同一个它。")
    print()


# ═══════════════════════════════════════════════════════════════════
#  幕 5：它会错 —— 边界一
# ═══════════════════════════════════════════════════════════════════

def act5(a: Brain) -> None:
    head(5, "它会错：分类只看问题",
         "边界一 —— 签名不许因为「上次谁答对了」而变 ★")

    WATCH = [FRAC[0], YEAR[0], FRAC[1], YEAR[1], "光合作用是什么"]

    print("  这一章的边界一：**分类只许看问题，一个字都不许看结果。**")
    print()
    print("  怎么验证？把同一批问题在**不同的时候**问它，看签名变不变 ——")
    print("  第一次问之前 / 中途答对答错都发生过之后 / 最后再问一次。")
    print()
    before = {q: signature(q) for q in WATCH}
    print("  第一遍（这些题它还没答过）：")
    for q in WATCH:
        print(f"      「{q}」　→ {before[q]}")
    print()

    t = 5.0
    for q in WATCH:
        t += 0.1
        a.ask(q, t=t)
    print("  现在把它们都问过一遍了（中间既有答对的，也有答错的）。")
    print()
    after = {q: signature(q) for q in WATCH}
    print("  第二遍（答过之后）：")
    same = True
    for q in WATCH:
        mark = "=" if before[q] == after[q] else "≠"
        if before[q] != after[q]:
            same = False
        print(f"      「{q}」　→ {after[q]}　{mark}")
    print()
    print(f"  → 签名{'**一个字都没变**' if same else '**变了**'}。")
    print(f"     分类`偷看过结果的次数` = **{classify.peeks()}**")
    print()
    print("  ⚠️ 这个 0 **不是「还没接上」，是「结构上够不着」**：")
    print("     `signature_at()` 的入参**只有 text**。结果（outcome）")
    print("     根本没有通道能进来 —— 要让这个数变成 1，得先改函数签名，")
    print("     那是一次代码级的边界破坏，会在 diff 里留下痕迹。")
    print("     **不是承诺，是够不着。**")
    print()
    print("  ★ 那如果这条边界破了，会出什么事？（反例要做足）")
    print()
    print("     假设它允许「看结果来分类」：")
    print("        第 1 次：「400 的十分之一是多少」→ 归到「数字问题」→ calc 答对 ✓")
    print("        第 2 次：既然 calc 答对过，就把它归到「calc 答对过的数字问题」")
    print("        第 3 次：这类里 **calc 永远 100%** ——")
    print("                 因为它被判进这一类的**依据**，就是它答对了。")
    print()
    print("     这不是聪明，这是**自己给自己发证书**。")
    print("     和 §18.3「自洽地错」是同一个病，只是换了个器官。")
    print()
    print("  ★ 一句话：")
    print("     分类一旦会**变**，建在它上面的所有统计**全是流沙** ——")
    print("     这正是 §21 开头那句「分类不许学」的全部理由，")
    print("     §23 只是把它**落实成了一行函数签名**。")
    print()
    print("  ⚠️ 而幕 5 顺手暴露了下一个问题（见收尾的待定问题）：")
    print("     **退路不会被自家证据关掉。**")
    print()


# ═══════════════════════════════════════════════════════════════════
#  收尾
# ═══════════════════════════════════════════════════════════════════

def finale(a: Brain) -> None:
    print("═" * W)
    print("  收尾 · 那些「程序恒为 0」的数")
    print("═" * W)
    st = a.engine.stats()
    keys = [
        ("cls_peeked", "★ 分类偷看过结果的次数", "程序：函数入参只有 text，够不着"),
        ("cls_grain_hits", "★ 退到粗桶去问过路", "程序：没有「粗细两级」这个概念"),
        ("cls_grain_held", "★ 退回粗桶、且它够厚（敢试）", "程序：同上"),
        ("cls_fine_cats", "拆出来的细桶个数", "程序：所有数字问题共用一个桶"),
        ("route_learned", "★ 新学会一条路的次数", "程序：恒为 0"),
        ("route_used", "★ 经验参与决策的次数", "程序：恒为 0"),
        ("abstained", "★ 说「我不知道」的次数", "程序：恒为 0 —— 它总会生成一个东西"),
    ]
    for k, name, why in keys:
        print(f"  {name:<30} {st.get(k, 0):>4}    {why}")
    print()
    print("  这一章最该记住的一句话：")
    print()
    print("      **经验能学的粒度，不可能比分类的粒度更细。**")
    print()
    print("      桶里装了两回事，桶上的统计就是两股力量互相抵消 ——")
    print("      再好的经验也白搭。而拆桶这件事**不需要它更聪明**，")
    print("      只需要分类别跟着结果跑。")
    print()
    print("  ⚠️ 也别把它想大：它**没让它变聪明**，只让它**说话算数**了。")
    print("     答案对不对，永远由器官自己的性质决定（§18 §19）。")
    print()
    print("  → 待定问题（进 §25）：")
    print(f"      **退路不会被自家证据关掉。**「纪年事件」已经攒下 3 次失败")
    print(f"      （权重 0.20，明确过不了线），可它的 `kin_options()` 里，")
    print(f"      粗桶那条路**还在** —— 因为粗桶里「分数换算」的成绩一直很硬。")
    print(f"      于是它**明知不行还会一直试**。")
    print(f"      要不要改成：**自己已经有账的工具，就不许再借别人的？**")
    print(f"      但那样又可能被**一次偶然的失败**永久锁死（一次手气差 = 永不再试）。")
    print(f"      分寸在哪，留给下一章。")
    print("═" * W)


def main() -> None:
    print()
    print("═" * W)
    print("  分类颗粒度演示 · 桶要细到能分开两件事，但粗到能攒够样本　（规格 §23）")
    print("═" * W)
    print(f"  分类是**骨头**（纯查表，不许漂），路由和判断是**肌肉**（学出来的）。")
    print(f"  这一章只动骨头：{LEVELS} 级阶梯（细 → 粗），"
          f"回退折扣 GRAIN_DECAY = {GRAIN_DECAY}。")

    act1()

    a = act2()

    # ★ 观测仪：一台**只读**采样器。它跟着同一个它跑完后三幕，绝不写状态。
    ins = Instrument(a, demo="demo_classify")
    ins.sample(0.0)

    act3(a)
    ins.sample(1.0)
    act4(a)
    ins.sample(2.0)
    act5(a)
    ins.sample(3.0)
    finale(a)
    ins.sample(4.0)

    print()
    for line in ins.summary_lines():
        print(line)
    path = ins.write("store/observe_classify.html")
    print("-" * W)
    print(f"观测仪报告已写出：{path}")
    print("  看那一组青色的「分类」曲线 —— 那是这一章唯一的硬证据。")
    print("  它们的来源不是账本自己的吹嘘，是一台只读采样器独立读出来的。")
    print("  中途标『本次没量』的那些（驱力 / 情绪），是因为这个 demo")
    print("  只搭了思维引擎、没搭生命内核 —— **没量就是没量，不画 0 线**。")
    print("═" * W)


if __name__ == "__main__":
    sys.exit(main())
