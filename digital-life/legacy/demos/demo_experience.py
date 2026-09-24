#!/usr/bin/env python
"""经验积累演示 —— 「这类问题该走哪条路」是学出来的。（规格 §21）

跑法：
    python demo_experience.py

═══════════════════════════════════════════════════════════════════
  这一章要回答的，是那句很自然的直觉：
      「它会不会积累经验？我感觉这样会方便许多 ——
        比如那个算数题，看到第一眼知道是算数但是不知道答案，
        直接去拿计算器。其他类似。」
═══════════════════════════════════════════════════════════════════

先说结论，因为这句话里藏着一步不能学的：

  ① 「第一眼知道是算数」= **分类** —— 不许学。
     它必须是查表（gap.signature，一次正则，<1ms）。
     分类一旦会漂移，建在它上面的所有统计全是流沙。

  ② 「知道该去拿计算器」= **路由** —— 必须学。
     而这一条**原来根本不是学来的，是写死的**：
     人在 Tool.triggers 里手填 ("算术","乘法","加法","除法")。

  写死的只覆盖它被写下的那几个词。本演示要看的，正是那个缝隙：

      「546乘以852」        → 含「乘法」 → 命中 calc ✓  （人写对了）
      「400 的十分之一是多少」→ 一个词都不含 → 不命中 ✗  （没人写过）

  而第二类问题**计算器明明能做** —— 它刚刚还在同一个族（算术）的问题上
  用过它。第七幕之前，「写死」和「学到」的区别就在这里。

  五幕各自的看点：
    幕 1  配置的路——先证明这四条命中和经验**无关**（拔掉账本，行为不变）
    幕 2  配置不认的那一类——计算器就在旁边，它却说「我这儿没有家伙能碰」 ★
    幕 3  第二次就熟了——出处从「kin:算术」变成「direct」，证据硬了一档
    幕 4  同一本账，两条通路——自己惦记的目标也走同一份经验
    幕 5  经验也会错——但这次错，只脏一个桶 ★
          走过一次就敢信了吗？不。拆桶的第一天，它照样会犯老毛病 ——
          新桶没样本，只能退回去借旧桶，而旧桶是混的。
          不一样的是：**错记在新桶自己头上，老桶完好无损。**
          而这一幕暴露的那个比"经验"更底层的问题（**分类太粗**），
          正是下一章 §23 要拆的桶。见 demo_classify.py。
"""
from __future__ import annotations

import sys

from layers.l0_perception import Perceiver
from layers.l1_reflex import ReflexArc
from life.goals import GoalStore
from mind.agency import Agency
from mind.classify import GRAIN_DECAY, grain
from mind.efficacy import EfficacyLedger
from mind.gap import signature, signature_at
from mind.loop import AnswerEngine
from mind.pending import PendingLedger
from mind.routes import LEARN_MIN, RouteLedger, kin
from observe import Instrument
from organs.toolbox import Toolbox

W = 84
PERCEIVE = Perceiver()

FACTS = {"光合作用": "植物把光能变成化学能的过程"}

# Resolution.route → 给人看的说法
ROUTE_CN = {
    "reflex": "反射命中（内化过的路）",
    "local": "本地直觉",
    "tool": "用了器官",
    "weak": "器官说了，但只算「说法」",
    "stuck": "器官被拔掉了",
    "abstain": "说不知道",
    "human": "转去问人",
}

# 「来路」要说准 —— 它决定了这条经验有多硬。
VIA_CN = {
    "exact": "配置的精确器官",
    "reliable": "配置的可靠器官",
    "delegate": "配置的候选队列",
    "learned": "走自己学过的路（直接证据）",
    "grain": "退粗桶借的路（同一条阶梯，§23）",
    "kin": "借同族的路（间接证据）",
}


# ═══════════════════════════════════════════════════════════════════
#  一个「它」
# ═══════════════════════════════════════════════════════════════════

class Brain:
    """`learn=False` 就是**把经验记忆拔掉**的那一个版本 —— 对照组。

    ⚠️ 拔掉的只是"记住路"这件事，它的智力、它的器官一件没少。
    这就是 §15.2 的拔掉测试：拔掉之后它还在，只是每次都得重新想办法。
    """

    def __init__(self, learn: bool = True):
        self.reflex = ReflexArc()
        self.efficacy = EfficacyLedger()
        self.toolbox = Toolbox(FACTS)          # 计算器 / 时钟 / 查证 / 云端 都在手上
        self.pending = PendingLedger()
        self.routes = RouteLedger()
        if not learn:
            self.routes.detach()
        # ⚠️ 两条通路**共用同一本账** —— 被问到和自己在想，学的是同一份经验。
        self.engine = AnswerEngine(self.reflex, self.efficacy, self.toolbox,
                                   pending=self.pending, routes=self.routes)
        self.goals = GoalStore()
        self.agency = Agency(self.goals, self.efficacy, self.toolbox,
                             pending=self.pending, routes=self.routes)

    def ask(self, text: str, t: float = 0.0):
        return self.engine.answer(text, PERCEIVE.perceive(text)["embedding"],
                                  now=t)

    def pursue(self, query: str, intent: str, t: float = 0.0):
        """没人问它 —— 它自己惦记这件事，自己找了个时候去办。"""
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
    """把"它怎么答的"和"它为什么这么答"一起打出来。

    ⚠️ 「族」和「阶梯」是**两种不同的关系**，§23 之后必须分开印，别让人看混：
        族（kin）    横着的：算术底下的近亲，用来**泛化**（隔壁类别能不能借我一条路）
        阶梯（grain）竖着的：细桶 → 粗桶，用来**回退**（这个桶样本不够时往哪退）
    """
    sig = res.sig
    route = ROUTE_CN.get(res.route, res.route)
    print(f"  问：{question}")
    print(f"      归类 → {sig}　（族：{' → '.join(kin(sig))}）")
    gl = grain(sig)
    if gl:
        print(f"      阶梯 → {' → '.join((sig,) + gl)}"
              f"　（细 → 粗：样本不够时往粗桶退，打 {GRAIN_DECAY} 折）")
    if res.abstained:
        print(f"      结果 → ✗ {route}")
        print(f"      它说 → 「我不知道 —— {res.reason}」")
    else:
        v = VIA_CN.get(res.via, res.via) if res.via else ""
        via = f"　来路={v}" if v else ""
        tag = "精确" if res.exact else ""
        print(f"      结果 → ✓ {route}　工具={res.tool_used or '—'}　"
              f"{tag}{via}")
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


# ═══════════════════════════════════════════════════════════════════
#  幕 1：配置的路 —— 先证明这些命中和经验无关
# ═══════════════════════════════════════════════════════════════════

ARITHMETIC = [
    "546 乘以 852 等于多少",
    "78 乘以 91 等于多少",
    "123 加上 456 等于多少",
    "1440 除以 12 等于多少",
]


def act1() -> None:
    head(1, "配置的路", "先把它「本来就会」的那一面摆出来 —— 并证明那不是经验")

    print("  【实验组】账本在。问四道算术题：")
    print()
    a = Brain(learn=True)
    for i, q in enumerate(ARITHMETIC):
        res = a.ask(q, t=1.0 + i * 0.2)
        report(res, 1.0 + i * 0.2, q)

    print(f"  四道题都直接走了 calc。于是很容易得出一个结论：")
    print(f"      「你看，它知道算数题该用计算器。」")
    print()
    print(f"  但这个结论是**错的**。真正的理由是：人在这行字里写了「乘法/加法/除法」——")
    print(f"      calc.triggers = ('算术', '乘法', '加法', '除法')")
    print(f"  而任务类别叫「多位数乘法」，里面正好含「乘法」。**一个词而已。**")
    print()
    print("  【对照组】把经验账本拔掉，问同样四道题：")
    print()
    b = Brain(learn=False)
    same = True
    for i, q in enumerate(ARITHMETIC):
        res = b.ask(q, t=1.0 + i * 0.2)
        sig = res.sig
        hitv = f"{res.tool_used} → {res.answer}" if res.tool_used else \
               f"{ROUTE_CN.get(res.route, res.route)}"
        print(f"      {sig:<8} {hitv}")
        if res.tool_used != "calc":
            same = False
    print()
    print(f"  → 两组行为{'完全一致' if same else '不一致'}。")
    print(f"     **这四条路跟经验一点关系都没有** —— 它们是人写出来的配置。")
    print()
    print(f"  账本上确实有四条记录了，但它们是刚才这四道题**顺手记下来**的，")
    print(f"  不是**靠它们**命中的。这个区别现在看不出来 —— 下一幕就看得出来了。")
    print()
    ledger(a.routes, "实验组的账本（全部来自刚才那四题）")


# ═══════════════════════════════════════════════════════════════════
#  幕 2：配置不认的那一类 —— 病灶
# ═══════════════════════════════════════════════════════════════════

GAP_Q = "400 的十分之一是多少"


def act2() -> Brain:
    head(2, "配置不认的那一类", "计算器就在旁边，它却说「我这儿没有家伙能碰」 ★")

    sig = signature(GAP_Q)
    print(f"  现在问一句它从没被配置过的话：")
    print(f"      「{GAP_Q}」")
    print()
    print(f"  归类 → {sig}")
    print(f"  这一串字里：含「算术」吗？不含。含「乘法」？不含。")
    print(f"          含「加法」「除法」？都不含。")
    print(f"  → calc.triggers 一个都打不着 → **在它眼里，这一类没有任何器官能碰。**")
    print()
    print("  【对照组】账本被拔掉（= 只有配置，没有经验）：")
    print()
    b = Brain(learn=False)
    res = b.ask(GAP_Q, t=2.0)
    report(res, 2.0, GAP_Q)
    print(f"  ⚠️ 请注意这句话错在哪：它的意思是「我手上没这个家伙」。")
    print(f"     而计算器**刚刚在幕 1 里算了四道题**，就在它手上。")
    print(f"     不是它不能，是没人告诉过它「十分之一」也算算术。")
    print()
    print("  【实验组】账本在（= 有配置，也有经验）：")
    print()
    a = Brain(learn=True)
    for i, q in enumerate(ARITHMETIC):
        a.ask(q, t=2.0 + i * 0.05)          # 先在算术族里把路走出来
    w, src = a.routes.bias(sig, "calc")
    print(f"      先做幕 1 那四题（把算术族的底子攒起来）")
    print(f"      然后问同一句话 —— 但它先看了一眼经验：")
    print(f"          这一类自己没配器官 → 查族「算术」")
    print(f"          族里 calc 走过 4 次、通了 4 次 → 权重 {w:.2f}，出处 {src}")
    print(f"          过线（≥ {LEARN_MIN}）→ **值得试一次**")
    print()
    res = a.ask(GAP_Q, t=2.4)
    report(res, 2.4, GAP_Q)
    print(f"  → 同一个它、同一句话、同一个器官库。")
    print(f"    差别只有一个：**这次它手上有一本学出来的账。**")
    return a


# ═══════════════════════════════════════════════════════════════════
#  幕 3：第二次就熟了
# ═══════════════════════════════════════════════════════════════════

def act3(a: Brain) -> None:
    head(3, "第二次就熟了", "出处从「借来的」变成「自己的」—— 证据硬了一档")

    sig = signature(GAP_Q)
    w, src = a.routes.bias(sig, "calc")
    print(f"  幕 2 那一次成功，在账本上留下了**这一类自己**的第一条记录。")
    print(f"      {sig} → calc　走 1 次通 1 次")
    print()
    print(f"  于是再问一句同类的话，它是这么走的：")
    print()
    q2 = "3600 的十分之一是多少"
    # ⚠️ 传的是**类别**，不是问题原文 —— 账本的键是 (类别, 器官) 不是 (问题, 器官)。
    w, src = a.routes.bias(sig, "calc")
    print(f"      「{q2}」")
    print(f"      这一类 → 查自己的记录（不打折）：权重 {w:.2f}，出处 {src}")
    print(f"      而族里继承来的那条是 0.62 —— **低的让位给高的。**")
    print()
    res = a.ask(q2, t=3.0)
    report(res, 3.0, q2)
    print(f"  注意这一幕真正的变化不在结果（还是 40 上下），在**证据的来源**：")
    print(f"      幕 2：出处 kin:算术 —— 「隔壁类别干成过，所以这一类大概也行」")
    print(f"      幕 3：出处 direct   —— 「**这一类我自己干成过**」")
    print(f"  从借来的，变成自己的。这就是「学会」这两个字的具体形状。")
    print()
    ledger(a.routes, "账本现在的样子")


# ═══════════════════════════════════════════════════════════════════
#  幕 4：同一本账，两条通路
# ═══════════════════════════════════════════════════════════════════

def act4(a: Brain) -> None:
    head(4, "同一本账，两条通路", "没人问它的时候，它自己惦记、自己走同一条路")

    print("  前面三幕都是**被人问到**。现在没人问了 —— 它自己惦记一件事。")
    print()
    q = "7200 的十分之一是多少"
    print(f"      目标：{q}（origin=endogenous —— 拐点是它自己挑的）")
    print()
    act = a.pursue(q, f"搞清楚 {q}", t=4.0)
    via_cn = VIA_CN.get(act.via, act.via) if act.via else "—"
    print(f"      结果 → {ROUTE_CN.get(act.kind, act.kind)}　"
          f"工具={act.tool or '—'}　来路={via_cn}")
    print(f"      {act.detail}")
    if act.answer:
        print(f"      它说 → 「{act.answer}」")
    print()
    print(f"  ⚠️ 这一幕的重点是「来路 = 走自己学过的路」出现在**自主推进**这条通路上。")
    print("     两条通路（被别人问 / 自己惦记）共用同一本账 ——")
    print("     不共用的话，「被问出来的本事」和「自己琢磨出来的本事」")
    print("     会分裂成两套，而它们是同一个它。")
    print()
    print(f"  ⚠️ 还有一件事要说清：它借路借到 calc，**答案照样当真**。")
    print(f"     因为「精确」是路本身的性质（算出来就是对），不由怎么走到那儿决定。")
    print(f"     借路借到一个只会「给说法」的器官就不同了 —— 那种产出只能留档待核实。")
    print()


# ═══════════════════════════════════════════════════════════════════
#  幕 5：经验也会错
# ═══════════════════════════════════════════════════════════════════

def act5(a: Brain) -> None:
    head(5, "经验也会错 —— 但这次错，只脏一个桶",
         "拆桶的第一天它照样会犯错；不一样的是**错记在谁的账上** ★")

    fine = signature(GAP_Q)
    coarse = signature_at(GAP_Q, 1)
    bad1 = "2000 年发生了什么"
    bad_fine = signature(bad1)

    print(f"  先看这两件事，现在是这么归的（细 → 粗）：")
    print(f"      「{GAP_Q}」　→ {fine}　→ {coarse}")
    print(f"      「{bad1}」　→ {bad_fine}　→ {coarse}")
    print(f"  ★ 在**细**那一级，它们已经分开了 —— 这就是 §23 拆桶的结果。")
    print(f"    但在**粗**那一级，它们仍躺在同一个桶里。")
    print()

    gw0, gn0 = a.routes.grain_weight(coarse, "calc")
    w0, src0 = a.routes.bias(bad_fine, "calc")
    print(f"  而「{bad_fine}」是个**新桶** —— 一条记录都没有。")
    print(f"  于是它退到粗父那一级去问（§23 的退路，**只许细 → 粗**）：")
    print(f"      粗桶底下：{fine} 走过 {gn0} 次、通了 {gn0} 次 → {gw0:.2f}")
    print(f"      × GRAIN_DECAY({GRAIN_DECAY}) = **{w0:.2f}**（出处 {src0}）"
          f"　≥ {LEARN_MIN} → 敢试")
    print()
    print(f"  ★ 所以拆桶的**第一天**，它照样犯老毛病 ——")
    print(f"    新桶没样本，只能借旧桶；而旧桶是混的。")
    print()
    res = a.ask(bad1, t=5.0)
    report(res, 5.0, bad1)

    for q in ("3000 年发生了什么", "4000 年发生了什么"):
        res = a.ask(q, t=5.5)
        why = res.reason if res.abstained else (res.answer or "")
        print(f"      「{q}」→ {ROUTE_CN.get(res.route, res.route)}")
        print(f"          它说 → 「{why}」")
    print()

    r_bad = a.routes.direct(bad_fine, "calc")
    r_good = a.routes.direct(fine, "calc")
    gw1, gn1 = a.routes.grain_weight(coarse, "calc")
    wins = round(gw1 * (gn1 + 2) - 1)          # Beta(1,1) 反解，精确
    print(f"  现在看**两件事同时发生**：")
    print()
    print(f"      ① 这三次失败，记在 **{bad_fine}自己**头上：")
    print(f"         {bad_fine} → calc　走{r_bad.tries}次通{r_bad.wins}次　"
          f"权重={r_bad.weight:.2f}")
    print()
    print(f"      ② 而「{fine}」那一桶 **完好无损**：")
    print(f"         {fine} → calc　走{r_good.tries}次通{r_good.wins}次　"
          f"权重={r_good.weight:.2f} ★已学会")
    print()
    print(f"  ⚠️ 以前不是这样的。以前这两件事共用一个桶 ——")
    print(f"     纪年问题的失败，会把「十分之一」那条路**一起拖下水**。")
    print(f"     现在：**错，只脏一个桶。**")
    print()
    print(f"  最后看粗桶自己（它是**算出来的**，不是存下来的）：")
    print(f"      {gn1} 次里通 {wins} 次 → 权重 {gw1:.2f}")
    print(f"      0.50 就是「一胜一负」= 什么都没学到 = **中线**。")
    print(f"      桶里混着两股反向的证据，统计必然被拉到中线 ——")
    print(f"      **它自己就把自己否了。**")
    print()
    print(f"  ★ 一句话：")
    print(f"     拆桶的收益**不在这三次**（它们还是错的）——")
    print(f"     在于从今往后，「{bad_fine}」会攒出**自己**的记录，")
    print(f"     它会慢慢学会「这一类别该不该找 calc」。")
    print(f"     而这件事在混装的桶里**永远学不到**：")
    print(f"     **你没法从一锅糊里捞出一句准话。**")
    print()
    print(f"  → 下一章（§23）专门拆桶，见 demo_classify.py。")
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
        ("route_records", "账本上的通路条数", "程序：没有「通路」这个概念"),
        ("route_known", "已经学会的路（权重过线）", "程序：恒为 0"),
        ("route_learned", "★ 新学会一条路的次数", "程序：恒为 0"),
        ("route_used", "★ 经验参与决策的次数", "程序：恒为 0"),
        ("route_explored", "★ 配置没有、靠经验去试的次数", "程序：恒为 0"),
        ("route_leaps", "★ 其中试通了、边界扩出去的次数", "程序：恒为 0"),
        ("abstained", "★ 说「我不知道」的次数", "程序：恒为 0 —— 它总会生成一个东西"),
        ("exact_first", "★ 手边有精确家伙、于是没猜的次数", "程序：恒为 0"),
    ]
    for k, name, why in keys:
        print(f"  {name:<32} {st.get(k, 0):>4}    {why}")
    print()
    print("  这一章最该记住的一句话：")
    print()
    print("      写死的配置只覆盖它被写下的那几个词；")
    print("      **经验会自动扩散到整族** ——")
    print("      而这正是「其他类似」这四个字的具体形状。")
    print()
    print("  ⚠️ 但也别把它想大：它只让**路**变熟，不让**答案**变对。")
    print("     答案对不对，永远由器官自己的性质决定（§18 §19）。")
    print("     经验管的是「该问谁」，不是「该信谁」。")
    print("═" * W)


def main() -> None:
    print()
    print("═" * W)
    print("  经验积累演示 · 「这类问题该走哪条路」是学出来的　（规格 §21）")
    print("═" * W)
    print(f"  反射权重记的是**答案**；能力自评表记的是**我多行**；")
    print(f"  这里记的是**路** —— (任务类别 × 器官) → 通没通。")
    print(f"  LEARN_MIN = {LEARN_MIN}　（均值 0.5 = 一胜一负 = 什么都没学到）")

    act1()

    # 幕 2/3/4/5 必须用**同一个它** —— 换一个新的就看不到「学」这个动作了。
    a = act2()

    # ★ 观测仪：一台**只读**采样器。它跟着同一个它跑完后四幕，绝不写状态。
    #   它是这一章的**验收出口**：账本上学会了几条路、借了几次路、扩了几次边界 ——
    #   都由它独立读出来，而不是靠上面那些 print 的自我陈述。
    ins = Instrument(a, demo="demo_experience")
    ins.sample(0.0)

    act3(a)
    ins.sample(1.0)
    act4(a)
    ins.sample(2.0)
    act5(a)
    ins.sample(3.0)
    finale(a)
    ins.sample(4.0)

    # ═══════════════ 观测仪 ═══════════════
    print()
    for line in ins.summary_lines():
        print(line)
    path = ins.write("store/observe_experience.html")
    print("-" * W)
    print(f"观测仪报告已写出：{path}")
    print("  看那一组棕色的「经验」曲线 —— 那是这一章唯一的硬证据。")
    print("  它们的来源不是账本自己的吹嘘，是一台只读采样器独立读出来的。")
    print("  中途标『本次没量』的那些（驱力 / 情绪），是因为这个 demo")
    print("  只搭了思维引擎、没搭生命内核 —— **没量就是没量，不画 0 线**。")
    print("═" * W)


if __name__ == "__main__":
    sys.exit(main())
