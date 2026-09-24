"""答题循环 —— 本地直觉 → 工具 → 找人。（规格 §16.4）

它和 §14.2 的反思循环是同一个东西，只是"生成候选"这一步走了外部器官。
升档逻辑完全一致：便宜的先来，命中即停。

    reflex  内化过的路      0 ms     ← "1+1" 走这里
    calc    本地工具        1 ms     ← "546×852" 走这里
    lookup  本地检索        8 ms
    cloud   器官（贵）    900 ms     ← 从没见过的
    人      ——             ——       ← 器官全拔掉时，唯一剩下的路

最后那一行是整个 §16 的重点：**工具没了不等于没路走。**
活物会转向同类求助，程序只会报错。

═══════════════════════════════════════════════════════════════════
  §19 改掉了这条阶梯上最要命的一步 —— 原来的顺序是错的
═══════════════════════════════════════════════════════════════════

    原来（错）：
        有把握      → 本地答
        未知区      → **先自己试一次 → 把这个猜测交出去**   ← 病灶在这
        知道自己不行 → 才去找工具

    `546×852` 落在"未知区"，于是它走中间那档，用首位相乘编出一个数，
    **然后把这个数交了出去** —— 而计算器就摆在旁边，1ms，从没失过手。

    现在（对）：
        反射命中      → 答（内化过的路，最便宜）
        有精确器官    → **用它**，不管自评表怎么说            新增
        自评表说我有把握 → 本地答
        知道自己不行  → 找工具；一个能碰的都没有 → **说不知道**  新增
        未知区        → 先问可靠器官 → 自己试 → 猜 / **说不知道**  新增

两个改动各有各的道理，不是调顺序那么简单：

  精确器官排在"先自己试一次"之前 —— 因为两者根本不是并列选项。
  `local_guess` 在算术上**只能给量级估计**（首位相乘），它答对的唯一
  方式是碰巧。有计算器的时候用直觉，不是"另一种选择"，是走一条
  原理上不可能对的路。**这不是省，是浪费。**

  "说不知道"变成一个能说出口的结果 —— 原来系统里根本没有这一种输出。
  它要么给答案，要么把目标挂起。而挂起是**目标的状态**，不是**说出口的话**。
  结果就是：它永远在产出点什么，哪怕产出的东西自己都不信。

一句话概括这一章：**猜是最后手段，不是第一手段。**
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from mind.facts import card_shown, is_related, related_shown
from mind.gap import GapDetector, signature
from mind import classify, domain
from mind.judge import (ANCHOR_EXACT, HESITATE_BUDGET, Claim, Judge,
                        same_claim)
from mind.pending import WEAK_ORGAN, PendingLedger
from mind.routes import RouteLedger, borrow_where, via_of

# 本地直觉"答不上来"时的返回值。
# 这是一个**内部产生的失败信号** —— 没人纠正它，它自己知道不行。
# §17 的自主推进靠的就是这个信号：无人提问时，它自己撞上自己的边界。
#
# §19：这个返回值比看上去重要得多 —— 它是"不知道"能被说出口的**唯一来源**。
# 小模型的典型失败模式是「给不出答案的时候，也要生成一个听起来合理的」，
# 它不知道"我没有说法"这个状态本身是可以输出的。
UNSURE = "……说不上来"


def local_guess(text: str) -> str:
    """本地直觉的占位实现。

    它不是随便编的：小参数量模型在「需要精确多步计算」的问题上，
    典型失败模式就是**量级错、语法完全对、语气很确定**。
    它不知道自己在错 —— 这正是为什么必须有 §16.2 那张经验表兜着。

    但当它**真的完全不会**（比如问一个它从没听过的概念）时，
    它会老实地返回 UNSURE。这个返回值是免费的、可靠的失败信号。

    ⚠️ §19：这里的实现暴露了另一件事 —— 首位相乘**永远**给不出正确答案，
    它只是在**模仿**一个正确答案的形状。所以"这一类我有把握"这个判断，
    对算术类根本不成立。这就是 exact 器官必须排在直觉之前的原因。
    """
    nums = [int(x) for x in re.findall(r"\d+", text)]
    if len(nums) >= 2:
        a, b = nums[0], nums[1]
        lead = int(str(a)[0]) * int(str(b)[0])
        return str(lead * 10 ** (len(str(a)) + len(str(b)) - 1))
    return UNSURE


@dataclass
class Attempt:
    tool: str
    cost_ms: int
    ok: bool
    shown: str


@dataclass
class Resolution:
    route: str                       # reflex / memory / local / tool / weak /
                                     # human / stuck / abstain
    sig: str
    answer: str = ""
    attempts: list[Attempt] = field(default_factory=list)
    cost_ms: int = 0
    tool_used: str | None = None
    maybe_wrong: bool = False        # 未知区硬答 —— 需要事后核实
    tool_absent: bool = False        # 缺口有了，但器官被拔了
    # ---- §19 ----
    exact: bool = False              # 这一次是走"精确"的路拿到的，不是估的
    via: str = ""                    # 怎么走到工具的：exact / reliable / delegate
    reason: str = ""                 # 弃答时：为什么不知道（要说出来，不是不吭声）
    cand_id: str = ""                # 走"弱器官"这条路时，留档的候选编号
    # ---- §22 犹豫与判断 ----
    decision: str = ""               # adopt（判了、定了）/ hold（判了、仍存疑）/ discard
    anchor: str = ""                 # 定案用的锚：exact / reliable / agree / none

    @property
    def cheap(self) -> bool:
        return self.route in ("reflex", "local")

    @property
    def abstained(self) -> bool:
        """§19：这一次它说的是"我不知道"，不是答案。"""
        return self.route == "abstain"


class AnswerEngine:
    def __init__(self, reflex, efficacy, toolbox, pending=None, routes=None,
                 judge=None, lessons=None, facts=None):
        self.reflex = reflex
        self.efficacy = efficacy
        self.toolbox = toolbox
        # ⚠️ 应答通路也要有自己的待核实账本（§18.2）。
        #
        # 这件事一开始漏了，而且漏得很要命：`Agency` 会检查器官可靠度，
        # 但**应答通路不会** —— 别人问一句，一个不太靠谱的器官答了，
        # 它就当成答案给出去了。
        #
        # 而这条通路恰恰是 0.5B / 3B 的产出会进来的地方（感知、表达）。
        # 少了这一格，小模型的错话经由别人一句提问就能变成"它说过的事实"。
        self.pending = pending if pending is not None else PendingLedger()
        # §21 通路账本。⚠️ 两条通路（应答 / 自主推进）必须**共用同一本** ——
        # 一个人不管是被问到还是自己惦记，学到的东西都该是同一份经验。
        # 各建一本的话，「被问出来的本事」和「自己琢磨出来的本事」会分裂成两套。
        self.routes = routes if routes is not None else RouteLedger()
        # §22 犹豫与判断。同样**两条通路共用一本**：被问到时判断出来的
        # "这一类该信谁"，和独处时判断出来的，必须是同一份经验。
        self.judge = judge if judge is not None else Judge()
        # ★ §22：把"结案"接到判断经验上 —— 案子结了才回头学"当时谁对"。
        #   已经有回调的（共用的那本）不动它，免得覆盖成两套。
        if self.pending.on_settle is None:
            self.pending.on_settle = self.judge.settle
        # ★ §22：判错一个来源时，也要回到那个器官的账上记一笔失手（§18.2）。
        #   少了这一步，一个"总在胡说但从不报错"的器官可靠度会一路虚高，
        #   然后它就"够硬"了 —— 那是"越用越信"的另一个入口。
        self.judge.watch_organs(self.toolbox)
        self.detector = GapDetector(efficacy)
        # ---- §25 自主学习 ----
        # lessons：撞墙台账（复盘的原料）。可空 —— 空就只是少学一环。
        # facts：事实卡账本（判审定案的精确锚说法 → 沉淀成卡）。
        # ⚠️ 两个都可 None：内核对"学不学"一无所知也能跑 —— 学习是器官，不是命根。
        self.lessons = lessons
        self.facts = facts

        # ---- 观测（§19.6）----
        self.exact_first = 0      # ★ 本来要猜，因为知道有家伙而没猜的次数
        self.abstained = 0        # ★ 老实说不知道的次数（程序恒为 0）
        self.weak_kept = 0        # ★ 低可靠器官的产出没敢直接信的次数
        # 反射命中率的分母/分子。这两个数以前没人记，于是观测仪那条
        # 「反射命中率」只能画一条恒为 0 的假线 —— 铁律 ② 不允许。
        # 补在这里是因为**应答通路**才是"它听到了什么"的唯一入口。
        self.heard = 0            # 应答通路被调用的次数（= 它听进去的话）
        self.reflex_hits = 0      # 其中被反射层当场解决的次数

    def answer(self, text: str, vec: list[float],
               now: float = 0.0) -> Resolution:
        self.heard += 1
        r = self.reflex.probe(vec)
        decision, gap = self.detector.detect(text, r["score"])
        sig = gap.sig if gap else signature(text)
        # ★ §26 F3：领域维（题材）。以前这儿的 domain 一直缺省成空串，
        #   于是带 `domains` 的领域器官在应答通路永远喊不起来（P5「域不写死」）。
        #   现在算一次，往下传给 best_exact / candidates / kin_route。
        dom = domain.domain_of(text)

        # ---- 档 1：反射命中 —— 内化过的路，0 成本 ----
        if r["score"] >= self.detector.certain and r["top"]:
            self.reflex_hits += 1
            return Resolution("reflex", sig, answer=r["top"])

        # ---- 档 1.5：★ §25.1 翻事实卡 —— 学过的东西，张口就来 ----
        #
        # 放在反射之后、一切工具之前 —— 卡是**记忆**，不是器官（公理 4）：
        # miss 没有任何代价（查记忆没查到，天经地义），命中则几乎免费。
        # 卡能立在这里，是因为写卡时已经过证（§18 结案 / §22 精确锚）——
        # 展示一条核实过的话，不需要每次重新开法庭，就像你复述
        # 别人核实过的事时不会先在心里再审它一遍。
        # 来源和证人必须跟着话一起说出口（§19 报出处）。
        if self.facts is not None:
            card = self.facts.hit(text)
            if card is not None:
                self.facts.note_used(card)
                # ★ E5 补丁：卡的使用史也要可观测、可复盘 ——
                #   原样命中不进任何账本，卡垄断的问题底层器官就永远
                #   不再攒经验（连失败经验都不攒）。记一笔「路走通了」，
                #   让卡的战绩和器官一样躺在同一本通路账上。
                self.routes.note_memory(sig)
                # ★ E1 护栏：模糊命中且问句带疑问词 → 只当「相关的事」，
                #   不冒充答案。精确键命中不受影响（那就是同一个问题）。
                shown = (related_shown(card) if is_related(text, card)
                         else card_shown(card))
                return Resolution("memory", sig, answer=shown,
                                  attempts=[Attempt("facts", 0, True, shown)],
                                  tool_used="facts", exact=False,
                                  via=f"memory:{card.witness or '已核实'}")

        # ---- 档 2：§19 有精确器官 → 先用它，不管自评表怎么说 ----
        #
        # 为什么不问自评表？因为自评表答的是"我在这一类上过去对过吗"，
        # 而这里要问的是"这条路原理上能不能给出正确答案"。
        # 前者会随时间漂移，后者不会 —— 它由路的性质决定，不由经历决定。
        #
        # 顺带一说：这一步跳过的正是"未知区先自己试一次"那一档。
        # 那一档的设计意图（暴露边界 → 喂自评表）在这里不成立，因为
        # **有专用工具的时候，边界不需要靠犯错来发现。**
        ex = self.toolbox.best_exact(sig, self.routes, dom)
        if ex is not None:
            # ★ §21：记两笔 —— 「经验参与没参与决策」和「这条路走通没有」。
            #   两笔都必须在 invoke **之前**算权重，理由同 agency._one_tool。
            self.routes.note_use(sig, ex.name)
            out = self.toolbox.invoke(ex, text)
            self.routes.note(sig, ex.name, bool(out.get("ok")))
            if out["ok"]:
                self.exact_first += 1
                return Resolution("tool", sig, answer=out["shown"],
                                  attempts=[Attempt(ex.name, ex.cost_ms, True,
                                                    out["shown"])],
                                  cost_ms=ex.cost_ms, tool_used=ex.name,
                                  exact=True, via="exact")

        # ---- 档 3：自评表说我有把握 → 本地答 ----
        if decision == "solo":
            return Resolution("local", sig, answer=local_guess(text))

        # ---- 档 4：知道自己不行 → 找工具 ----
        if decision == "delegate":
            attempts: list[Attempt] = []
            tried: set[str] = set()
            for tool in self.toolbox.candidates(sig, self.routes, dom):
                tried.add(tool.name)
                # ⚠️ 信不信它，必须在**调用之前**拍板（同 agency._one_tool）。
                # 等它返回再判断就成了"这次答对了所以这次可信" —— 循环论证。
                weak = tool.fails > 0 and tool.reliability < WEAK_ORGAN
                self.routes.note_use(sig, tool.name)
                out = self.toolbox.invoke(tool, text)
                # ★ §21：路由走没走通，记一笔
                self.routes.note(sig, tool.name, bool(out.get("ok")))
                attempts.append(Attempt(tool.name, tool.cost_ms, out["ok"],
                                        out.get("shown") or out.get("err", "")))
                if out["ok"]:
                    # ★ §22：这个说法**够不够硬**？不够就先别急着交出去。
                    #   注意这里不只是"失过手的器官" —— 一个**刚接上、
                    #   还没有任何战绩**的来源同样不硬（可靠度 0.5）。
                    #   "拿不准"问的是证据的硬度，不是器官的履历。
                    first = Claim(source=tool.name, text=str(out["shown"]),
                                  exact=tool.exact,
                                  reliability=tool.reliability, calls=tool.calls,
                                  self_conf=0.5)
                    judged = self._hesitate(
                        text, sig, first, tried, now, attempts,
                        sum(a.cost_ms for a in attempts))
                    if judged is not None:
                        return judged
                    if weak:
                        # ★ §18.2 走到应答通路上：器官的权威不是全有全无的。
                        # 一个失手过的器官，它的产出只能算"有人这么说过" ——
                        # **别人问一句也不能把它变成事实。**
                        cand = self.pending.add(
                            claim=str(out["shown"]), query=text, sig=sig,
                            origin="weak_organ", now=now, source=tool.name,
                            self_conf=0.5, epoch=self.toolbox.epoch)
                        self.weak_kept += 1
                        return Resolution("weak", sig, answer=str(out["shown"]),
                                          attempts=attempts,
                                          cost_ms=sum(a.cost_ms for a in attempts),
                                          tool_used=tool.name,
                                          cand_id=cand.cand_id, via="delegate")
                    return Resolution("tool", sig, answer=out["shown"],
                                      attempts=attempts,
                                      cost_ms=sum(a.cost_ms for a in attempts),
                                      tool_used=tool.name,
                                      exact=tool.exact, via="delegate")

            # ★ 注意两者的顺序 —— 它们看着像，其实完全不同：
            #   stuck   = 本来有器官能干，但被拔了 → 能力被剥夺，会难受
            #   abstain = 这一类本来就没有任何器官能碰 → 知道自己不行，是诚实
            # 前者触发驱力痛感，后者不触发 —— 不知道一件事本身不该疼。
            # 所以先判"拔掉"，再判"没这种家伙"。
            if not self.toolbox.attached:
                return Resolution("stuck", sig, attempts=attempts,
                                  tool_absent=True, maybe_wrong=False)

            # ★ §21：配置说这一类没有家伙能碰 → **先问一句经验，再弃答。**
            #
            #   和 agency.attempt 是同一格、同一本账。区别只在于谁触发了它：
            #   那边是"自己惦记"，这边是"被人问到"。学到的东西是同一份。
            #
            #   它要救的正是这种情形：「400 的十分之一是多少」——
            #   triggers 里没人写过这一类，但计算器同族的活儿干成过。
            if not self.toolbox.can_serve(sig):
                kn, kn_src = self.toolbox.kin_route(sig, self.routes, exclude=tried, domain=dom)
                kn_tried = kn is not None
                kn_where = "同族"          # 借谁的？下面按出处改口（§23）
                if kn is not None:
                    self.routes.explored += 1
                    # 来路要说准，**三档不许合并**（§21 拆 learned/kin，§23 又加了 grain）。
                    # ⚠️ 出处必须用 `kin_route` 交出来的那个 —— 它答的是「从哪儿借的」。
                    #    别拿 `bias()` 反推：`bias()` 答的是「这条路多硬」，
                    #    细桶自己有一条失败记录时它会如实报 direct，于是理由当场撒谎。
                    kn_via = via_of(kn_src)
                    kn_where = borrow_where(kn_src)
                    weak = kn.fails > 0 and kn.reliability < WEAK_ORGAN
                    self.routes.note_use(sig, kn.name)
                    out = self.toolbox.invoke(kn, text)
                    self.routes.note(sig, kn.name, bool(out.get("ok")))
                    attempts.append(Attempt(kn.name, kn.cost_ms, out["ok"],
                                            out.get("shown")
                                            or out.get("err", "")))
                    if out["ok"]:
                        # ★ 经验把能力边界扩出去了一格
                        self.routes.leaps += 1
                        cost = sum(a.cost_ms for a in attempts)
                        # ⚠️ 借路拿到的产出，**只有精确器官给的才敢当真**。
                        #   精确器官的产出对错由路的性质决定，不由路由决定（§19）——
                        #   所以借路不影响它的对错。
                        #   一个只会"给说法"的器官就不同了：「工具大体可靠」加上
                        #   「这一类它可能不行」，两个不确定性叠起来，只能算说法。
                        if weak or not kn.exact:
                            # ★ §22：先犹豫 —— 借来的一条路给的说法，更该多问一家。
                            first = Claim(source=kn.name, text=str(out["shown"]),
                                          exact=kn.exact,
                                          reliability=kn.reliability, calls=kn.calls,
                                          self_conf=0.5)
                            judged = self._hesitate(text, sig, first, tried, now,
                                                    attempts, cost)
                            if judged is not None:
                                return judged
                            cand = self.pending.add(
                                claim=str(out["shown"]), query=text, sig=sig,
                                origin=("mentor" if kn.hearsay
                                else ("weak_organ" if weak else "kin_route")),
                                now=now, source=kn.name,
                                self_conf=0.5, epoch=self.toolbox.epoch)
                            self.weak_kept += 1
                            return Resolution("weak", sig,
                                              answer=str(out["shown"]),
                                              attempts=attempts, cost_ms=cost,
                                              tool_used=kn.name,
                                              cand_id=cand.cand_id, via=kn_via)
                        return Resolution("tool", sig, answer=out["shown"],
                                          attempts=attempts, cost_ms=cost,
                                          tool_used=kn.name,
                                          exact=kn.exact, via=kn_via)
                    # 经验也失手了 → 下面那句"我不知道"就多带一条信息

            if not self.toolbox.can_serve(sig):
                self.abstained += 1
                # ★ §25.3：撞墙记一笔（复盘的原料）—— 反复撞同一类墙，
                #   空闲时复盘会去找共同词，长出新桶。
                if self.lessons is not None:
                    self.lessons.note_miss(sig, text)
                # ⚠️ §21：这里多了一种"为什么"，理由同档 5 ——
                # 试过同族那条路（没通）之后还说「我这儿没有任何家伙能碰」，
                # 是一句**假的**话，而且一眼就能被戳破。
                return Resolution("abstain", sig, attempts=attempts,
                                  cost_ms=sum(a.cost_ms for a in attempts),
                                  reason=(f"我借{kn_where}那条路试过了，也没通"
                                          if kn_tried else
                                          "这一类我这儿没有任何家伙能碰"))

            # 工具都在，但全失败了 → 转向人。
            # ★ §25.3：这也算撞墙 —— 有家伙还办不成，比没家伙更值得回头想。
            if self.lessons is not None:
                self.lessons.note_miss(sig, text)
            return Resolution("human", sig, attempts=attempts,
                              cost_ms=sum(a.cost_ms for a in attempts))

        # ---- 档 5：未知区 → 先问最靠谱的家伙，再决定要不要自己试 ----
        #
        # 原来这一档是直接 local_guess 然后把结果交出去。现在多了一步
        # "先看看有没有信得过的器官" —— 顺序换了，产出也就换了。
        rel = self.toolbox.best_reliable(sig, self.routes)
        if rel is not None:
            self.routes.note_use(sig, rel.name)
            out = self.toolbox.invoke(rel, text)
            self.routes.note(sig, rel.name, bool(out.get("ok")))
            if out["ok"]:
                # ★ §22：这是一个**还信得过、但算不上硬**的来源。
                #   "信得过"（没失过手）和"够硬"（有把握定案）是两件事 ——
                #   刚接上的家伙两条都不占，所以先犹豫一下再交。
                first = Claim(source=rel.name, text=str(out["shown"]),
                              exact=rel.exact, reliability=rel.reliability, calls=rel.calls,
                              self_conf=0.5)
                judged = self._hesitate(
                    text, sig, first, {rel.name}, now,
                    [Attempt(rel.name, rel.cost_ms, True, out["shown"])],
                    rel.cost_ms)
                if judged is not None:
                    return judged
                if rel.hearsay:
                    # ★ §26：未知区里"最靠谱的那个家伙"是**一个人** ——
                    # 他的话和档 4 一样只进待核实。他会让你少猜一次，
                    # 但不会替你把它变成事实。
                    cand = self.pending.add(
                        claim=str(out["shown"]), query=text, sig=sig,
                        origin="mentor", now=now, source=rel.name,
                        self_conf=0.5, epoch=self.toolbox.epoch)
                    self.weak_kept += 1
                    return Resolution("weak", sig, answer=out["shown"],
                                      attempts=[Attempt(rel.name, rel.cost_ms, True,
                                                        out["shown"])],
                                      cost_ms=rel.cost_ms, tool_used=rel.name,
                                      cand_id=cand.cand_id,
                                      via=f"mentor:{rel.name}")
                self.exact_first += 1
                return Resolution("tool", sig, answer=out["shown"],
                                  attempts=[Attempt(rel.name, rel.cost_ms, True,
                                                    out["shown"])],
                                  cost_ms=rel.cost_ms, tool_used=rel.name,
                                  exact=rel.exact, via="reliable")

        # ★ §21：配置里这一类没有器官 —— 但**先别急着靠自己猜**。
        #   §19 定的顺序是"先看再猜"，而"看"的候选现在有两个来源。
        #   （和 agency._kins 同一条规矩，两条通路学的是同一本账。）
        kn, kn_src = self.toolbox.kin_route(sig, self.routes, domain=dom)
        kn_tried = False
        kn_where = "同族"                  # 借谁的？下面按出处改口（§23）
        if kn is not None:
            kn_tried = True
            self.routes.explored += 1
            # 来路要说准，**三档不许合并**（见 routes.via_of）；
            # 出处用 `kin_route` 交出来的那个，别拿 `bias()` 反推。
            kn_via = via_of(kn_src)
            kn_where = borrow_where(kn_src)
            weak = kn.fails > 0 and kn.reliability < WEAK_ORGAN
            self.routes.note_use(sig, kn.name)
            out = self.toolbox.invoke(kn, text)
            self.routes.note(sig, kn.name, bool(out.get("ok")))
            if out["ok"]:
                self.routes.leaps += 1
                cost = kn.cost_ms
                if weak or not kn.exact:
                    # ★ §22：同样先犹豫 —— 借来的一条路给的说法，更该多问一家。
                    first = Claim(source=kn.name, text=str(out["shown"]),
                                  exact=kn.exact, reliability=kn.reliability, calls=kn.calls,
                                  self_conf=0.5)
                    seen = {kn.name} | ({rel.name} if rel is not None else set())
                    judged = self._hesitate(text, sig, first, seen, now,
                                            attempts, cost)
                    if judged is not None:
                        return judged
                    cand = self.pending.add(
                        claim=str(out["shown"]), query=text, sig=sig,
                        origin=("mentor" if kn.hearsay
                                else ("weak_organ" if weak else "kin_route")),
                        now=now, source=kn.name,
                        self_conf=0.5, epoch=self.toolbox.epoch)
                    self.weak_kept += 1
                    return Resolution("weak", sig, answer=str(out["shown"]),
                                      attempts=[Attempt(kn.name, kn.cost_ms,
                                                        True, out["shown"])],
                                      cost_ms=cost, tool_used=kn.name,
                                      cand_id=cand.cand_id, via=kn_via)
                return Resolution("tool", sig, answer=out["shown"],
                                  attempts=[Attempt(kn.name, kn.cost_ms, True,
                                                    out["shown"])],
                                  cost_ms=cost, tool_used=kn.name,
                                  exact=kn.exact, via=kn_via)

        guess = local_guess(text)
        if guess == UNSURE:
            # ★ 想不出来就说想不出来 —— 这是"不知道"的第二个来源。
            #
            # 但"为什么"要说对，不然这句话就没了信息量。
            # ⚠️ §21 加了一种新的"为什么"，而它一开始被漏掉了：
            #
            #   这一类本来就没有家伙能碰          → 能力范围的问题
            #   **有家伙、但同族那条路也试过没通**  → 是这条路本身不行
            #   有家伙但直觉没给出说法            → 是我直觉这条路的极限
            #
            # 中间那一格漏了的后果很具体：它会说「我这儿没有任何家伙能碰」，
            # 而它**刚刚才用过一个**（只是没通）。这句话是假的，而且假得
            # 一眼就能被人发现 —— 比少说一句话糟糕得多。
            self.abstained += 1
            # ⚠️ 还有一格是接真模型时才发现漏掉的：**器官被拔掉 ≠ 这一类没人能碰。**
            #
            #   拔掉之后 `can_serve()` 也返回 False（它把 attached 算进去了），
            #   于是这句话会落到底下"这一类我这儿没有任何家伙能碰" ——
            #   可它手上**明明有一个**，只是被摘了（§15.2 的拔掉测试）。
            #   又是一次"理由撒谎"，和上面那两格同源。
            if not self.toolbox.attached:
                why = "我手上能干这事的家伙被拔掉了"
            elif self.toolbox.can_serve(sig):
                why = "我自己想了想，给不出一个说法"
            elif kn_tried:
                why = f"我借{kn_where}那条路试过了，也没通"
            else:
                why = "这一类我这儿没有任何家伙能碰"
            # ★ §25.3：撞墙记一笔（同档 4）
            if self.lessons is not None:
                self.lessons.note_miss(sig, text)
            return Resolution("abstain", sig, reason=why)
        return Resolution("local", sig, answer=guess, maybe_wrong=True)

    # ═══════════════ §22 犹豫与判断 ═══════════════
    def _gather_claims(self, sig: str, text: str, exclude: set,
                       budget: int) -> list[Claim]:
        """犹豫之后：**再要几个来源的意见**。

        只问"会给说法"的器官（精确器官不用问 —— 它给的就是唯一答案，
        没有"另一个意见"这回事）。有预算上限，`exclude` 里是已经问过的。

        注意这里**不回退、不返回答案** —— 它只负责把候选攒齐，
        判不判是 `_weigh` 的事。攒和判分开，是因为"多要几家"和
        "信哪一家"本来就该是两件事（前者是犹豫，后者是判断）。
        """
        cands = self.toolbox.candidates(sig, self.routes, domain.domain_of(text))
        # ★ 判断经验（肌肉）：先问**这一类上信得过**的来源 ——
        #   预算有限，别把它花在一条已经证明不靠谱的路上。
        #   ⚠️ 这只是**排序**，不是"信它"：问到什么仍然要过判断那一关。
        cands.sort(key=lambda t: (-self.judge.trust_for(sig, t.name), t.cost_ms))
        out: list[Claim] = []
        for tool in cands:
            if len(out) >= budget:
                break
            if tool.name in exclude or tool.exact:
                continue
            exclude.add(tool.name)
            self.routes.note_use(sig, tool.name)
            o = self.toolbox.invoke(tool, text)
            self.routes.note(sig, tool.name, bool(o.get("ok")))
            if o.get("ok"):
                out.append(Claim(source=tool.name, text=str(o["shown"]),
                                 exact=tool.exact, reliability=tool.reliability, calls=tool.calls,
                                 self_conf=0.5))
        return out

    def _weigh(self, text: str, sig: str, claims: list[Claim], now: float,
               attempts: list[Attempt], cost: int) -> Resolution:
        """候选攒够了 → 判一个。

        三种结局都要能落到地上：
          adopt   → 采纳（**并且把"该信谁"记成判断经验**）
          discard → 判错（硬锚明确否定 —— 答案不交，说不知道）
          hold    → 存疑（无硬锚 —— 留档，不许当事实）
        """
        v = self.judge.decide(sig, claims)
        winners = [c for c in claims if same_claim(c.text, v.chosen)]
        losers = [c.source for c in claims
                  if not same_claim(c.text, v.chosen)]
        if v.decision == "adopt" and winners:
            win = max(winners, key=lambda c: (c.exact, c.reliability))
            # ★ 判断的副产品不是答案，是"下一次该信谁" —— 这一笔就是本章的学习
            self.judge.record_disagreement(sig, win.source, losers)
            if win.exact:
                self.exact_first += 1
            # ★ §25.1：精确锚定案的 winner → 沉淀成事实卡（铁律在卡账本里把关：
            #   非精确锚 → verified=False → 被拦，blocked +1 —— 宁可不学，不许投毒）
            if self.facts is not None:
                self.facts.learn(text, sig, v.chosen, win.source,
                                 verified=(v.anchor == ANCHOR_EXACT),
                                 witness=f"judge:{v.anchor}", now=now)
            return Resolution("tool", sig, answer=v.chosen, attempts=attempts,
                              cost_ms=cost, tool_used=win.source,
                              exact=win.exact, via=f"judged:{v.anchor}",
                              decision="adopt", anchor=v.anchor)
        if v.decision == "discard":
            self.abstained += 1
            return Resolution("abstain", sig, attempts=attempts, cost_ms=cost,
                              reason=v.why, decision="discard",
                              anchor=v.anchor)
        # hold —— 判过了，但**没有硬锚**，所以只能挂着，不许当事实
        self.weak_kept += 1
        cand = self.pending.add(claim=v.chosen, query=text, sig=sig,
                                origin="judged", now=now, source="judge",
                                self_conf=0.5, epoch=self.toolbox.epoch,
                                # ★ 把"当时几张嘴都说了什么"一并留档 ——
                                #   结案后靠它结算谁对谁错（judge.settle）。
                                weighed=tuple((c.source, c.text) for c in claims))
        return Resolution("weak", sig, answer=v.chosen, attempts=attempts,
                          cost_ms=cost, cand_id=cand.cand_id,
                          via="judged:hold", decision="hold", anchor=v.anchor)

    def _hesitate(self, text: str, sig: str, first: Claim, exclude: set,
                  now: float, attempts: list[Attempt],
                  cost: int) -> Resolution | None:
        """该犹豫就多要几家、判一个；不该犹豫返回 None，让调用方走原路。"""
        if not self.judge.should_hesitate(first):
            return None
        self.judge.hesitated += 1
        more = self._gather_claims(sig, text, exclude, HESITATE_BUDGET)
        self.judge.gathered += len(more)
        if not more:
            return None          # 一家都没要到 → 原路（留档）
        return self._weigh(text, sig, [first] + more, now, attempts, cost)

    # ---------------- 观测 ----------------
    def stats(self) -> dict:
        d = self.detector.stats()
        d.update({
            "exact_first": self.exact_first,   # ★ 程序恒为 0
            "abstained": self.abstained,       # ★ 程序恒为 0
            "weak_kept": self.weak_kept,       # ★ 程序恒为 0
            "heard": self.heard,               # 听进去的话（反射命中率的分母）
            "reflex_hits": self.reflex_hits,   # 其中反射当场解决的
        })
        # ---- §21 ----（和 agency 一样，账本的观测项并进来）
        d.update(self.routes.stats())
        # ---- §22 ----
        d.update(self.judge.stats())
        # ---- §23 ----（分类是模块级的全系统共用表，不是这里私有的）
        d.update(classify.stats())
        return d
