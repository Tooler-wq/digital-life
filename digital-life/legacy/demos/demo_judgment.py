#!/usr/bin/env python
"""犹豫与判断演示 —— 「拿不准就先多问几家，再判一个」。（规格 §22）

跑法：
    python demo_judgment.py

═══════════════════════════════════════════════════════════════════
  这一章要回答的，是那句很自然的追问：
      「会不会还需要犹豫机制 —— 拿不准的时候、或者感觉不太对的时候，
        谋求更多的答案。还有判断机制，知道哪个是对的、哪个是错的，
        可以通过经验与判断机制学习新的知识。」
═══════════════════════════════════════════════════════════════════

先说清楚它到 §21 为止**缺的是什么**。

面对"一个不太靠谱的来源给了个说法"，它原来只有三个出口：

    交出去（当事实 / 当猜测）    —— 第一个说话的就被当真
    说不知道（弃答）             —— §19 加的
    先挂着（留档待核实）         —— §18 加的，但**是被动的**

三个里没有一个叫「我现在就去多要一个」。

    pending  = 我已经把它搁下了，等**别人**来判（被动）
    犹豫     = 我还没交出去，**现在**就多问几家，**自己**先判（主动）

本章补的就是这个中间态。它由两半组成：

    犹豫  ── 什么时候该多要？   答案：证据不够硬的时候（阈值**写死**）
    判断  ── 多要来的怎么判？   答案：看**锚**，不看**票数**

判完只有三种结果：**采纳 / 丢弃 / 存疑**。

═══════════════════════════════════════════════════════════════════
  ★★ 本演示最要紧的一件事：学习的**次序**
═══════════════════════════════════════════════════════════════════

     先判断  →  再验证  →  才学习

犹豫那一刻**学不到东西** —— 因为没有锚，它根本不知道谁对。
那一刻能做的只有一件事：**把当时几张嘴都说了什么记下来**。

等真正的锚到了（人 / 更可靠的器官 / 时间）、案子结了，
才回头结算："当时那几张嘴里，谁对、谁错。"

这就是"通过经验与判断机制学习新的知识"的完整形状：
    **判断产生待验证的结论，结案时才把结论变成经验。**
硬要在犹豫那一刻学，就是"自己觉得谁对就记谁对" —— §18.3 的自洽地错。

五幕各自的看点：
  幕 1  拿不准            对照组（拔掉判断）= 第一个说法就被交了出去
                          实验组 = **犹豫**，多要两家，然后不敢定案，挂起来
  幕 2  结案之后才学得到   主人一句话结了案 → **回头结算谁对谁错** ★★
  幕 3  经验改变了什么     同类问题再犹豫时，它**先问信得过的那个**，
                          留档的也是那条 —— 不是票数多的那条 ★
  幕 4  同一份经验，两条通路  自己惦记的目标走同一本判断账
  幕 5  票数再高也不是锚    三张嘴全说对了，它**仍然不敢当事实** ★★ 边界二

两条边界（骨头）：
    边界一  该不该犹豫 —— 写死。能学的话它会学到"少犹豫"（因为犹豫有成本），
            于是逐渐退回"张嘴就来"。
    边界二  判断的锚 —— 只能来自外部（精确器官 / 更可靠的来源 / 人）。
            **投票不是锚**：几个不可靠来源一致，只是"不像噪声"，不等于"是事实"。
"""
from __future__ import annotations

import sys

from layers.l0_perception import Perceiver
from layers.l1_reflex import ReflexArc
from life.goals import GoalStore
from mind.agency import Agency
from mind.efficacy import EfficacyLedger
from mind.judge import HESITATE_CONF, Judge, same_claim
from mind.loop import AnswerEngine
from mind.pending import PendingLedger
from mind.routes import RouteLedger
from observe import Instrument
from organs.toolbox import Tool, Toolbox

W = 84
PERCEIVE = Perceiver()

# ═══════════════════════════════════════════════════════════════════
#  三个"不太硬的来源" + 一个"精确锚"
#
#  真实系统里它们就是 0.5B / 3B / 云端 —— 三张不同的嘴，各有各的错法。
#  这里用脚本模拟：同一个问题，不同来源可以给出**不同**的说法。
# ═══════════════════════════════════════════════════════════════════

# 真值表（lookup 精确查证）—— 这就是"锚"
TRUTH = {
    "渡渡鸟": "渡渡鸟不会飞",
    "企鹅": "企鹅不会飞",
    "鲸鱼": "鲸鱼是哺乳动物",
    "鸵鸟": "鸵鸟不会飞",
    "几维鸟": "几维鸟不会飞",
}

# hunch（直觉）—— 半吊子：有的对、有的错
HUNCH = {
    "渡渡鸟": "渡渡鸟会飞",      # 错
    "企鹅": "企鹅会飞",          # 错
    "鲸鱼": "鲸鱼是鱼",          # 错
    "鸵鸟": "鸵鸟不会飞",        # 对
    "几维鸟": "几维鸟不会飞",    # 对
}

# gossip（道听途说）—— 常和 hunch 一个来源，一起错
GOSSIP = {
    "渡渡鸟": "渡渡鸟会飞",
    "企鹅": "企鹅会飞",
    "鲸鱼": "鲸鱼是鱼",
    "鸵鸟": "鸵鸟不会飞",
    "几维鸟": "几维鸟不会飞",
}

# cloud（云端）—— 第三种说法，恰好常常是对的
CLOUD = {
    "渡渡鸟": "渡渡鸟不会飞",
    "企鹅": "企鹅不会飞",
    "鲸鱼": "鲸鱼是哺乳动物",
    "几维鸟": "几维鸟不会飞",
}


def scripted(answers: dict):
    """按脚本回答的器官。同一个问题，不同来源可以给不同说法。"""
    def fn(args: dict) -> dict:
        q = str(args.get("query", ""))
        for k, v in answers.items():
            if k in q:
                return {"ok": True, "value": v, "shown": v}
        return {"ok": False, "err": "没有说法"}
    return fn


# ═══════════════════════════════════════════════════════════════════
#  一个「它」
# ═══════════════════════════════════════════════════════════════════

class Brain:
    """`judge=False` 是**把判断机制拔掉**的那一个 —— 对照组。

    ⚠️ 拔掉的只是"要不要再问一家"这件事，它的器官一件没少。
    这就是 §15.2 的拔掉测试：拔掉之后它还在 —— 只是**第一个说话的就当真**。
    """

    def __init__(self, judge: bool = True):
        self.reflex = ReflexArc()
        self.efficacy = EfficacyLedger()
        # auto=False：**先不装标准器官组**，只手挂三张嘴。
        # 精确查证（锚）要等到幕 3 才接上 —— 这是本章的核心对照。
        self.toolbox = Toolbox(auto=False)
        self.toolbox.register(Tool("hunch", "直觉说法", ("事实",), 5,
                                   scripted(HUNCH)))
        self.toolbox.register(Tool("gossip", "道听途说", ("事实",), 6,
                                   scripted(GOSSIP)))
        self.toolbox.register(Tool("cloud", "云端说法", ("事实",), 900,
                                   scripted(CLOUD)))
        self.pending = PendingLedger()
        self.routes = RouteLedger()
        self.judge = Judge()
        if not judge:
            self.judge.detach()
        # ⚠️ 两条通路**共用同一本判断账** —— 被问到和自己在想，交的是同一份学费。
        self.engine = AnswerEngine(self.reflex, self.efficacy, self.toolbox,
                                   pending=self.pending, routes=self.routes,
                                   judge=self.judge)
        self.goals = GoalStore()
        self.agency = Agency(self.goals, self.efficacy, self.toolbox,
                             pending=self.pending, routes=self.routes,
                             judge=self.judge)

    def install_anchor(self) -> None:
        """接上精确查证 —— 一个**锚**到了。"""
        self.toolbox.register(Tool("lookup", "精确查证", ("事实",), 8,
                                   scripted(TRUTH), exact=True))

    def ask(self, text: str, t: float = 0.0):
        return self.engine.answer(text, PERCEIVE.perceive(text)["embedding"],
                                  now=t)

    def pursue(self, query: str, intent: str, t: float = 0.0):
        """没人问它 —— 它自己惦记这件事，自己找了个时候去办。"""
        g = self.goals.add(intent, urgency=0.70, origin="endogenous",
                           query=query)
        return self.agency.attempt(g, mono=t)

    def owner_settles(self, cand, truth: str, t: float, who: str = "主人"):
        """★ 案子的真正锚到了 —— 人开了口（也可以是更可靠的器官 / 时间）。

        ⚠️ 注意这一格**不在判断机制里**。判断机制自己永远结不了这种案 ——
        它只能把当时的说法挂起来。**结案必须靠外部**，这正是边界二。
        """
        ok = same_claim(cand.claim, truth)
        return self.pending.verify(cand.cand_id, ok, t, witness=who,
                                   truth=truth)


def say(t: float, kind: str, msg: str) -> None:
    print(f"  [t={t:4.1f}s] {kind:<10} {msg}")


def head(n: int, title: str, sub: str) -> None:
    print()
    print("─" * W)
    print(f"  幕 {n}　{title}")
    print(f"        {sub}")
    print("─" * W)


DECISION_CN = {"adopt": "采纳", "hold": "存疑（留档）", "discard": "判错"}
ANCHOR_CN = {"exact": "精确器官", "reliable": "可靠来源",
             "agree": "只有一致（弱锚）", "none": "没有"}


def report(res, question: str) -> None:
    """把"它怎么答的"和"它为什么这么答"一起打出来。"""
    ok = bool(res.answer) and not res.abstained
    print(f"  问：{question}")
    print(f"      结果 → {'✓' if ok else '✗'} {res.route}　"
          f"工具={res.tool_used or '—'}")
    if res.decision:
        print(f"      判断 → {DECISION_CN.get(res.decision, res.decision)}"
              f"　锚={ANCHOR_CN.get(res.anchor, res.anchor)}")
    if res.abstained:
        print(f"      它说 → 「我不知道 —— {res.reason}」")
    else:
        tag = "　（不敢当事实，已留档）" if res.route == "weak" else ""
        print(f"      它说 → 「{res.answer}」{tag}")
    print()


def judge_ledger(j: Judge, title: str = "判断账本") -> None:
    d = j.dump()
    if not d:
        print(f"      {title}：（空 —— 还没结过案）")
        return
    print(f"      {title}（哪一类该信谁）：")
    for line in d:
        print(f"        · {line}")


def pending_ledger(p: PendingLedger, title: str = "待核实账本") -> None:
    op = p.open()
    if not op:
        print(f"      {title}：（空）")
        return
    print(f"      {title}：")
    for c in op:
        print(f"        · {c}")
        if getattr(c, "weighed", ()):
            guts = "、".join(f"{s}「{t}」" for s, t in c.weighed)
            print(f"          当时几张嘴：{guts}")


Q_DODO = "渡渡鸟是什么鸟"
Q_PENGUIN = "企鹅是什么鸟"
Q_WHALE = "鲸鱼是什么动物"
Q_KIWI = "几维鸟是什么鸟"


# ═══════════════════════════════════════════════════════════════════
#  幕 1：拿不准的时候 —— 对照组 vs 实验组
# ═══════════════════════════════════════════════════════════════════

def act1() -> Brain:
    head(1, "拿不准的时候", "第一个说话的就当真，还是先多问一家？")

    print("  它手上只有三张**不太硬**的嘴（直觉 / 道听途说 / 云端），")
    print("  一张精确查证的家伙都还没有。")
    print()

    print("  【对照组】把判断机制拔掉（= 老版本的行为）：")
    c = Brain(judge=False)
    r = c.ask(Q_DODO, t=1.0)
    say(1.0, "GUESS", f"「{Q_DODO}」→ hunch（直觉）先开口：「{r.answer}」")
    say(1.0, "COMMIT", "★ 它就这么交出去了 —— 第一个说话的就被当真")
    print("      注意：这不是它「信」了直觉，是它根本没有「信不信」这一步。")
    print()

    print("  【实验组】判断机制在（账本与两条通路共用）：")
    a = Brain(judge=True)
    r = a.ask(Q_DODO, t=2.0)
    say(2.0, "HESITATE", "hunch 说「渡渡鸟会飞」—— 可靠度只有 0.5，不算硬")
    say(2.0, "GATHER", "于是再要两家：gossip 说「渡渡鸟会飞」，"
                       "cloud 说「渡渡鸟不会飞」")
    say(2.0, "JUDGE", "两票说会飞、一票说不会飞 —— 但三张嘴**都不够硬**")
    say(2.0, "HOLD", "★ 判：存疑。一致只说明不像噪声，不说明它是事实")
    print()
    report(r, Q_DODO)
    print(f"      它多要了 {a.judge.gathered} 家；"
          f"三种结果：推测定案 {a.judge.adopted} 次 / 判错 {a.judge.discarded} 次 "
          f"/ 挂起 {a.judge.held} 次")
    pending_ledger(a.pending)
    print()
    print("  ★ 同一句话，两种行为：")
    print("     对照组把它**交了出去**；实验组把它**挂了起来**。")
    print("     差别不在器官，在于有没有那一步「等一下，再来一家」。")
    print()
    print("  ⚠️ 但请注意实验组**还没有学会任何东西** ——")
    print("     账本上是空的。原因下一幕就看得见。")
    return a


# ═══════════════════════════════════════════════════════════════════
#  幕 2：结案之后才学得到 ★★
# ═══════════════════════════════════════════════════════════════════

def act2(a: Brain) -> None:
    head(2, "结案之后才学得到", "人一开口，案子结了 —— 这时才回头算「当时谁对」★★")
    print("  它把那句话挂在那儿，等着一个**锚**。")
    print("  锚来了：主人说「渡渡鸟不会飞」。")
    print()
    cand = a.pending.open()[0]
    say(3.0, "WITNESS", "主人：「渡渡鸟不会飞」—— 案子结")
    a.owner_settles(cand, "渡渡鸟不会飞", t=3.0)
    say(3.0, "SETTLE", "★ 回头结算**当时那三张嘴**：谁对、谁错")
    say(3.0, "LEARN", "cloud「渡渡鸟不会飞」→ 对；hunch / gossip → 错")
    print()
    judge_ledger(a.judge)
    print()
    print("  ★★ 这就是本章「学习」真正发生的地方 —— 注意它发生在**结案之后**，")
    print("     不在犹豫那一刻。")
    print()
    print("     犹豫的时候它**只敢挂**，因为手上没有锚 —— 那一刻它其实")
    print("     **还不知道谁对**。硬在那儿学，就是「自己觉得谁对就记谁对」，")
    print("     那正是 §18.3 那个「自洽地错」。")
    print()
    print("     所以次序是死的：**先判断 → 再验证 → 才学习。**")
    print("     判断产生**待验证的结论**；结案时才把结论变成**经验**。")
    print()


# ═══════════════════════════════════════════════════════════════════
#  幕 3：经验改变了什么
# ═══════════════════════════════════════════════════════════════════

def act3(a: Brain) -> None:
    head(3, "经验改变了什么", "同类问题再犹豫时，它先问信得过的那个 ★")
    print("  攒下的判断经验不会让答案变对（那是器官的事），")
    print("  但它改变了两件事 —— 都用同一句话来看：")
    print(f"      「{Q_PENGUIN}」")
    print()
    print("  ① 多要一家时，**先问谁** —— 账本说 cloud 可信、hunch 不可信")
    print("  ② 挂上去的是**哪一条** —— 按可信度挑，不按票数挑")
    print()
    r = a.ask(Q_PENGUIN, t=4.0)
    say(4.0, "HESITATE", "hunch 先说「企鹅会飞」→ 不可信，再要")
    say(4.0, "GATHER", "这次**先问 cloud**（可信度高）→「企鹅不会飞」")
    say(4.0, "JUDGE", "票数仍然是 2:1，但**这一票来自信不过的人**")
    say(4.0, "HOLD", "★ 挂上去的是 cloud 那条 —— **不是票数多的那条**")
    print()
    report(r, Q_PENGUIN)
    pending_ledger(a.pending)
    print("      ⚠️ 注意两件不变的事：")
    print("         ① 结论仍然是**存疑** —— 经验只改排序，**不改锚的硬度**；")
    print("         ② 它没有任何时候「自己认定」了什么。")
    print()

    # 再结一次案，经验更硬
    print("  主人再开一次口，同一类问题又结一案：")
    cands = [c for c in a.pending.open() if "企鹅" in c.query]
    if cands:
        a.owner_settles(cands[0], "企鹅不会飞", t=4.6)
        say(4.6, "SETTLE", "cloud 又对一次；hunch / gossip 又错一次")
    judge_ledger(a.judge)
    print()
    print("  这笔账还会**换个方向**用：判断经验里 cloud 的可信度上去了，")
    print("  于是下一次「多问一家」的预算，会优先花在它身上 ——")
    print("  **不是花在一条已经证明不靠谱的路上。**")


# ═══════════════════════════════════════════════════════════════════
#  幕 4：同一份经验，两条通路
# ═══════════════════════════════════════════════════════════════════

def act4(a: Brain) -> None:
    head(4, "同一份经验，两条通路", "没人问它的时候，它自己惦记、自己判 ★")
    print("  前面三幕都是**被人问到**。现在没人问了 —— 它自己惦记一件事。")
    print()
    before = len(a.pending.open())
    r = a.pursue(Q_WHALE, "搞清楚「鲸鱼是什么动物」", t=5.5)
    say(5.5, "SELF", "目标：鲸鱼是什么动物（origin=endogenous —— 拐点自己挑的）")
    say(5.5, "JUDGE", f"走的是**同一本判断账** → "
                      f"{DECISION_CN.get(getattr(r, 'decision', ''), '—')}")
    print()
    print(f"      结果 → {getattr(r, 'kind', '?')}　"
          f"它说 → 「{getattr(r, 'answer', '')}」")
    print(f"      留档新增：{len(a.pending.open()) - before} 条")
    print()
    print("  ⚠️ 重点是：这一条判断发生在**自主推进**通路上，")
    print("     但它读的是**同一本账** —— 被问出来的判断和")
    print("     自己琢磨出来的判断，标准是同一套。")
    print("     各建一本的话，它就分裂成了两个它。")
    print()
    print("  ⚠️ 还有一件事：**判断是可拔掉的。**")
    print("     拔掉之后这条通路照样能走 —— 它只是不再犹豫，")
    print("     第一个说法就被当真。这就是判断力 ≠ 生命力。")
    print()


# ═══════════════════════════════════════════════════════════════════
#  幕 5：票数再高也不是锚 ★★
# ═══════════════════════════════════════════════════════════════════

def act5(a: Brain) -> None:
    head(5, "票数再高也不是锚", "三张嘴全说对了，它仍然不敢当事实 ★★ 边界二")
    print("  这一次让三张嘴**说法完全一致**。而且它们碰巧说对了。")
    print()
    r = a.ask(Q_KIWI, t=6.5)
    print("      hunch「几维鸟不会飞」/ gossip「几维鸟不会飞」"
          "/ cloud「几维鸟不会飞」")
    print("      → 三个来源一致，而且（事后才知道）都对")
    print()
    report(r, Q_KIWI)
    print("  ★★ 三个都这么说，**它还是挂了起来，不敢当事实。**")
    print("     它甚至会把这条也**挂进待核实**，等一个锚。")
    print()
    print("  为什么？因为「够不够硬」判的是**来源本身的可靠度** ——")
    print("  那由它的失手率决定（§18.2），**不由票数决定，也不由判断经验决定**。")
    print()
    print("  这就是边界二：**「我信它」和「它有资格定案」是两件事。**")
    print("     几张不可靠的嘴一致，只降低「这是噪声」的概率；")
    print("     它**不提升任何一张嘴本身的可靠度**。投票不是锚。")
    print()
    print("  ⚠️ 反过来想想放开这条边界的后果：")
    print("     一旦「多数一致」能当事实，系统就会**自己把自己说服**。")
    print("     这种错比单个器官出错**更隐蔽** —— 它自洽、可复现、")
    print("     而且看起来还「经过了交叉验证」。")
    print()
    print("     注意这一条和上游的关系：它**没有**让系统变聪明，")
    print("     只是让它**在不该确定的时候别确定**。")
    print()


# ═══════════════════════════════════════════════════════════════════
#  收尾
# ═══════════════════════════════════════════════════════════════════

def finale(a: Brain) -> None:
    print()
    print("═" * W)
    print("  收尾 · 那些「程序恒为 0」的数")
    print("═" * W)
    st = a.judge.stats()
    rows = [
        ("拿不准而没有急着交出去的次数", st["hesitated"],
         "程序：第一个说法就当真"),
        ("犹豫后多要来的来源个数", st["gathered"],
         "程序：没有「再要一家」这个动作"),
        ("判断定案的次数", st["judged"], "程序：没有「判断」这一步"),
        ("判成错的次数", st["discarded"], "程序：只会采纳，不会否定"),
        ("一致但仍不敢当事实的次数", st["voted_but_held"],
         "★ 恒为 0 —— 投票早就变成事实了"),
        ("结案后回头结算的次数", st["judge_settled"],
         "★ 程序：没有「当时谁对」这本账"),
        ("判断经验的条数（哪一类该信谁）", len(a.judge.exp),
         "程序：没有「谁值得信」这个概念"),
    ]
    for name, val, note in rows:
        print(f"  {name:<26} {val:>4}    {note}")
    print()
    print("  这一章最该记住的一句话：")
    print()
    print("      犹豫，是**证据不够硬**时就地再要一家；")
    print("      判断，是**只认锚、不认票**。")
    print("      学习的次序是死的：**先判断 → 再验证 → 才学习。**")
    print()
    print("  ⚠️ 别把它想大：判断只决定**采不采纳、先挂哪条**，不生产答案。")
    print("═" * W)


def main() -> None:
    print()
    print("═" * W)
    print("  犹豫与判断演示 · 「拿不准就先多问几家，再判一个」　（规格 §22）")
    print("═" * W)
    print("  反射权重记的是**答案**；能力自评表记的是**我多行**；")
    print("  通路账本记的是**该走哪条路**；")
    print("  这里记的是**该信谁** —— 犹豫（要不要再要）+ 判断（信哪一条）。")
    print(f"  HESITATE_CONF = {HESITATE_CONF}　（信心低于此就该犹豫，阈值**写死**）")
    print("  判断的三个结果：采纳 / 丢弃 / 存疑")

    a = act1()
    act2(a)
    act3(a)
    act4(a)
    act5(a)

    # ★ 观测仪：一台只读采样器。它独立读出账本，不靠上面那些 print 的自我陈述。
    ins = Instrument(a, demo="demo_judgment")
    for i in range(6):
        ins.sample(float(i))
    finale(a)

    print()
    for line in ins.summary_lines():
        print(line)
    path = ins.write("store/observe_judgment.html")
    print("-" * W)
    print(f"观测仪报告已写出：{path}")
    print("  看那一组「判断」曲线 —— 那是这一章唯一的硬证据。")
    print("  中途标『本次没量』的那些（驱力 / 情绪），是因为这个 demo")
    print("  只搭了思维引擎、没搭生命内核 —— **没量就是没量，不画 0 线**。")
    print("═" * W)


if __name__ == "__main__":
    sys.exit(main())
