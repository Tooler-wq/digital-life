"""自主推进器 —— 没人问它，它自己推进目标。（规格 §17）

═══════════════════════════════════════════════════════════════════
  §16 和 §17 只差一格
═══════════════════════════════════════════════════════════════════

      外部提问 → 缺口 → 找工具          §16   会求助的应答机
      自己惦记 → 缺口 → 找工具          §17   自己去找事做的活物
              ↑
        区别只在这一个箭头。前面的"缺口检测 → 查表 → 找工具"
        后面整条通路**完全一样，一行代码都不用改**。

  这就是为什么 §16 的四个铁律在这里原样成立：
    · "要不要用工具"仍是纯查表（<1 ms，一次模型都不碰）
    · 工具的成功仍不写进自评表
    · 缓存仍不写自评表
    · 缺口仍必须转化成驱力痛感

  变的只有**谁触发了那个缺口**。
═══════════════════════════════════════════════════════════════════

三次尝试的语义（和 §16 的三档决策一一对应）：

  conf ≥ 0.65   我有把握    → 本地推进，0 成本
  conf 未知区   先自己试    → 撞上边界 → **自己承认不会** → 记一笔
  conf ≤ 0.35   知道自己不行 → 找工具 → 成功则完成；器官缺失则挂起

第二档是这里最有意思的地方：它在**没有任何人纠正**的情况下，
自己往前走了一步、发现走不通、把这个发现写进了自评表。
下一轮同一件事再来，它就直接去查工具了。

  被纠正   = 外部给的信号   → 应答机也有
  自己承认 = 内部产生的信号 → 只有会自己动手的东西才有

═══════════════════════════════════════════════════════════════════
  §18 在这里插了两格（在档 1 之前，和档 2 之内）
═══════════════════════════════════════════════════════════════════

  档 0（新增，插在最前面）**前提未核实 → 拒绝作答**
      这个问题如果建立在某个还没核实的值上，就不许拿它当输入。
      见 mind/pending.py 里"真值传染"那一节。

  档 2 之内（改造）**独处时猜出来的答案 → 进待核实表，不是留在原地**
      §17 只说"不许当结论"，没说接下来怎么办 —— 结果是那个答案
      躺在 goal.resolution 里再也没人管。现在它有了出口：待核实账本。

  档 3 之内（新增）**器官可靠度不够 → 产出同样进待核实表**
      一个失手过的器官，它的产出只能算"有人这么说过"，不算事实。
      **0.5B 和 3B 的产出将来就走这条路。**

═══════════════════════════════════════════════════════════════════
  §19 又插了一格，并且改掉了一个顺序错误
═══════════════════════════════════════════════════════════════════

  档 1 之前（新增）**有"精确"器官能处理这一类 → 先用它，别靠直觉**

      这不是"两个选择里挑一个"，是**唯一正确的那条路 vs 一条原理上
      不可能对的路**。`local_guess` 算 546×852 只能给量级估计，
      它答对的唯一方式是碰巧。旁边摆着计算器还用直觉，不是省，是浪费。

      现实里没人会为了"测试自己心算能力"而拒绝用计算器 ——
      所以"先自己试一次"这一档，只保留给**没有专用工具**的类别。

  档 4（新增）**没有任何家伙能碰这一类 → 明确说"我不知道"**

      原来这种情况会掉进"挂起"（blocked）。但挂起是**目标的状态**，
      不是**说出口的话** —— 它心里惦记着，嘴上却一个字都没有。
      结果就是它永远在产出点什么，哪怕产出的东西自己都不信。

      现在多了一句能说的话："这一类我这儿没有任何家伙能碰。"
      目标照样挂起、照样惦记 —— 惦记和诚实不冲突。

  ⚠️ 另外档 0 也改了一处：**被拦下时不只是拒绝，顺手去把前提坐实。**
      拒绝了却什么都不做，只是把问题推后；拒绝了并且当场去查前提，
      才叫"知道该干嘛"。而它现在往往真有这个手段（计算器就在那儿）。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from mind.facts import card_shown, is_related, related_shown
from mind.gap import CERTAIN, HELPLESS, signature
from mind.judge import (ANCHOR_EXACT, HESITATE_BUDGET, Claim, Judge,
                        same_claim)
from mind.loop import UNSURE, local_guess
from mind.pending import WEAK_ORGAN, PendingLedger
from mind.routes import RouteLedger, borrow_where, via_of
from mind import classify


@dataclass
class Act:
    """一次自主行动的结果。"""
    kind: str                     # solo / memory / admit / tentative / tool /
                                  # weak / blocked / failed / human / tainted /
                                  # abstain / none
    goal_id: str = ""
    intent: str = ""
    query: str = ""
    sig: str = ""
    conf: float = 0.0
    detail: str = ""
    answer: str = ""
    cost_ms: int = 0
    tool: str = ""
    attempt: int = 0
    aimless: bool = False         # 无目标、纯驱力驱动的自发行为
    tentative: bool = False       # 独处时试出来的答案 —— 没人能验证
    cand_id: str = ""             # §18：这条不确定的信念的编号
    settled: list = field(default_factory=list)   # §18：顺带结掉的候选
    # ---- §19 ----
    exact: bool = False           # 这一次是靠"精确"的路拿到的，不是估的
    via: str = ""                 # 怎么走到工具的：exact / reliable / delegate
    reason: str = ""              # 弃答时：为什么不知道（要说出来，不是不吭声）
    # ---- §22 犹豫与判断 ----
    decision: str = ""            # adopt（判了、定了）/ hold（判了、仍存疑）/ discard
    anchor: str = ""              # 定案用的锚：exact / reliable / agree / none

    @property
    def self_initiated(self) -> bool:
        """是不是"没人要求它"干的。"""
        return self.kind in ("solo", "memory", "admit", "tentative", "tool",
                             "weak", "blocked", "failed", "tainted", "abstain")

    @property
    def abstained(self) -> bool:
        """§19：这一次它说的是"我不知道"，不是答案。

        `admit` 也算 —— "自己试了一下答不上来"就是一句"我不知道"。
        只不过它比 `abstain` 多知道一件事：**为什么**不知道
        （"我试过了，不行" vs "我手上根本没这个东西"）。
        """
        return self.kind in ("abstain", "admit")


def queryize(term: str) -> str:
    """把一个"没搞懂的东西"变成一句可执行的问题。

    目标是给活物用的，不是给人看的标签。
    没有这一层转换，"惦记"永远只是一个字符串。
    """
    t = term.strip()
    if any(op in t for op in ("乘", "×", "*", "加", "+", "减", "除", "÷", "/")):
        return f"{t}等于多少"
    if t.startswith("几"):
        return t
    return f"{t}是什么意思"


def _verify_value(sig: str) -> float:
    """这条不确定的答案，值不值得花力气去坐实。

    判据不是"它有多重要"（那个谁也说不清），而是一个很具体的性质：
    **这个答案会不会被下游拿去用。**

        数值类的答案（乘法、加法）→ 会被拿去继续算 → 0.65
        定义类的答案（"这是什么"）→ 一般就停在这儿 → 0.35

    为什么数值更危险？因为它会**沿推论链向下传播**。
    一个错的定义最多让人多问一句；一个错的数会被反复代进去算，
    而下游看起来全都自洽 —— 这就是 §18.3 说的"事后无法定位"。
    """
    return 0.65 if any(k in sig for k in ("乘", "加", "减", "除", "数字")) else 0.35


class Agency:
    """所有"没人要求它做"的行为的唯一入口。

    它不处理数据，只决定：现在该不该动、动哪个目标、动不了怎么办。
    """

    def __init__(self, goals, efficacy, toolbox, pending=None,
                 cooldown: float = 2.0, routes=None, judge=None,
                 lessons=None, facts=None):
        self.goals = goals
        self.efficacy = efficacy
        self.toolbox = toolbox
        self.pending = pending if pending is not None else PendingLedger()
        # §21 通路账本。默认自己建一本 —— 因为**经验是默认该有的**：
        # 忘传一个参数就退化成"每次都从零开始"，这个降级太隐蔽了。
        # 要关掉请显式 `routes.detach()`，那是一个看得见的动作。
        self.routes = routes if routes is not None else RouteLedger()
        # §22 犹豫与判断。同样默认自建、两条通路共用一本（见 loop.AnswerEngine）。
        self.judge = judge if judge is not None else Judge()
        # ★ §22：结案 → 回头学"当时谁对"（共用那本已有回调就不动）
        if self.pending.on_settle is None:
            self.pending.on_settle = self.judge.settle
        # ★ §22：判错来源 → 也回到器官账上记一次失手（§18.2）
        self.judge.watch_organs(self.toolbox)
        self.cooldown = cooldown           # 同一目标两次尝试的最小间隔（秒）

        # ---- 惦记的出口要有回压（§17.4：执着和絮叨的区别）----
        # RECALL_COOLDOWN  提过一次之后，多久之内不许对同一个人重复提
        # RECALL_RELIEF    说出口那一刻松一口气 —— urgency 打这个折扣
        # MAX_RECALLS      提了这么多次没人接 → 它认了，先搁着；
        #                  等器官纪元变了（有了新本事）才重新敢开口
        RECALL_COOLDOWN = 30.0
        RECALL_RELIEF = 0.55
        MAX_RECALLS = 3
        self.recall_cooldown = RECALL_COOLDOWN
        self.recall_relief = RECALL_RELIEF
        self.max_recalls = MAX_RECALLS
        self.recalls_made = 0              # 观测：一共主动提起过几次
        self.recalls_given_up = 0          # ★ 提了没人理、先搁置的次数

        # ---- 观测（§17.5 / §18.7）----
        self.acts = 0                      # 自主行动总次数
        self.self_initiated_tools = 0      # ★ 由目标驱动而非提问驱动的工具调用
        self.self_admitted = 0             # 自己承认不会的次数
        self.blocked_acts = 0              # 撞上器官缺失的次数
        self.asked_human = 0               # 工具试过了不行、转去问人的次数
        self.completed = 0                 # 没人提醒，自己办完的目标数
        self.tentative_kept = 0            # §18：留档待核实的次数（没当结论）
        self.weak_trusted = 0              # §18：低可靠器官的产出、没敢直接信
        self.taint_blocks = 0              # §18：★ 拦下"拿未核实值当前提"的次数
        # ---- §19 ----
        self.exact_first = 0               # ★ 本来要猜，因为知道有家伙而没猜
        self.self_abstained = 0            # ★ 明确说"我不知道"的次数
        self.premises_settled = 0          # ★ 被拦下之后顺手把前提坐实的次数
        self._last_attempt: dict[str, float] = {}
        # ---- §25 自主学习 ----
        # lessons（撞墙台账）/ facts（事实卡）—— 与应答通路**共用同一套**：
        # 被问出来不会的和自己琢磨不会的，是同一份"不会"，记进同一本账。
        self.lessons = lessons
        self.facts = facts

    def _note_miss(self, sig: str, query: str) -> None:
        """撞墙记一笔（§25.3）。复盘的原料；lessons 缺席时静默跳过。"""
        if self.lessons is not None:
            self.lessons.note_miss(sig, query)

    # ═══════════════ 一、目标的诞生 ═══════════════
    def genesis_from_memory(self, t: float, memory, terms: list[str],
                            urgency: float = 0.55, max_new: int = 1) -> list:
        """空闲时翻记忆，发现"没搞懂的东西" → 长出目标。

        这是「自主」两个字的真正落点。目标不是外部注入的，
        是它在无事可做时翻自己的记忆翻出来的。

        urgency 起步就给得高（0.55）：好奇心的默认强度应该足以让它
        当场动起来，否则目标会积压而永不执行。

        max_new=1 —— **一次只惦记一件事。** 这是注意力稀缺（§9.5）的落地：
        一口气生成 10 个目标然后全都推不动，是待办清单，不是活着。

        而且这个限制是**跨 tick** 的：手上还有没结的内生目标时，
        不会再生出新的。人不会在上一件没想明白的时候又惦记下一件。

        ⚠️ 但"没想明白"有个例外，这一条例外很重要（§18.4）：

            **待核实 ≠ 占用注意力。**

            一个有答案、只是还没验证的事，不会一直堵着脑子 ——
            它已经把问题想出一个说法了，脑子腾出来了，可以去想下一件。
            真正堵着脑子的是"完全没头绪"和"想去查又没有器官"。

            程序没有这个区别：state=open 就是 open，永远占位。
            这个区别不写出来，系统一次只能惦记一件事，永远长不出第二条线。
        """
        busy = [g for g in self.goals.goals.values()
                if g.is_open() and g.origin == "endogenous"
                and not g.blocked and not g.resolution]
        if busy:
            return []

        born = []
        for term in terms:
            if len(born) >= max_new:
                break
            intent = f"搞清楚「{term}」"
            if self.goals.known(intent):
                continue
            # 只对那些"记忆里确实出现过"的东西产生好奇 —— 有依据的惦记
            if not self._seen_in_memory(memory, term):
                continue
            g = self.goals.add(intent, urgency=urgency, rate=0.020,
                               origin="endogenous", query=queryize(term),
                               source=term)
            born.append(g)
        return born

    @staticmethod
    def _seen_in_memory(memory, term: str) -> bool:
        for it in memory.items:
            if term in str(it.get("text", "")):
                return True
        return False

    # ═══════════════ 二、推进 ═══════════════
    def due(self, threshold: float = 0.55, now: float = 0.0):
        """挑一个该动、而且现在能动的目标。

        ⚠️ 这里必须**按急迫程度逐个往下试**，不能只看最急的那一个：

            最急的目标很可能正是"已经有个候选在等验证"的那个 ——
            它现在不该动（再猜一次只是多一个候选）。
            如果因为最急的那条不该动就整体放弃，后面那些真正该推的
            目标会被永远挡住。这是我自己写的时候踩到的坑。

        排序仍然按 urgency：急的先考虑；挂起的目标 urgency 涨得快，
        所以卡住的事会先浮上来。
        """
        cands = [g for g in self.goals.open_goals() if g.urgency >= threshold]
        cands.sort(key=lambda g: -g.urgency)
        for g in cands:
            if self._ready(g, now):
                return g
        return None

    def _ready(self, goal, now: float) -> bool:
        """现在能不能动手。

        三条规则，前两条其实是同一条：

        1. 冷却期 —— 同一个目标不要每 tick 都撞一次。

        2. **撞过一次墙就够。** 如果目标因为没有任何器官能处理而卡住了，
           而器官情况没有变化，那就不要再撞 —— 再撞也是白撞。
           它心里仍然惦记着（urgency 一直在涨），但不做无用功。

           这一条很容易写错：直觉上会觉得"多试几次显得更执着"，
           实际效果是每两秒刷一条失败日志，噪音淹掉信号。
           真正的执着体现在 urgency 上，不体现在重试频率上。

        3. **§18 加的一条同型规则：已经有一个待核实的候选了，也别重复推进。**

           它已经把这个问题想出一个说法了，只是还没验证。这时候
           在同样的手段条件下再猜一次 —— 只会多产生一个候选，
           不会让任何一个变得更可信。**再猜一次不叫努力，叫原地打转。**

        ② 和 ③ 的判断都用同一个量：**器官纪元**。
        条件没变就别重复劳动，条件变了才值得重开（器官纪元见 toolbox.py）。
        """
        if goal.blocked and goal.blocked_epoch == self.toolbox.epoch:
            return False
        if self.pending.stale_for_goal(goal.goal_id, self.toolbox.epoch):
            return False
        last = self._last_attempt.get(goal.goal_id, -999.0)
        return (now - last) >= self.cooldown

    def attempt(self, goal, mono: float, supervised: bool = False) -> Act:
        """推进一个目标。全程查表，一次模型都不碰。

        supervised —— 旁边有没有人能纠正它。这一栏决定了"先自己试一次"
        这一档该不该走：见下面档 2 的注释。
        """
        self._last_attempt[goal.goal_id] = mono
        goal.attempts += 1
        goal.last_touched = time.time()
        self.acts += 1

        sig = signature(goal.query)
        conf = self.efficacy.confidence(sig)
        n = goal.attempts

        def mk(kind: str, **kw) -> Act:
            return Act(kind=kind, goal_id=goal.goal_id, intent=goal.intent,
                       query=goal.query, sig=sig, conf=round(conf, 2),
                       attempt=n, **kw)

        # ---- 档 0：⚠️ 前提未核实 → 拒绝作答（§18.3 真值传染）----
        #
        # 这是本章最硬的一条，也是程序永远做不对的一条。
        #
        # 如果这个问题建立在某个还没核实的值上（比如"400000 的一半是多少"，
        # 而 400000 正是它自己猜的、没人验证过），那么**不许拿它当输入**。
        #
        #   程序：值就在变量里，拿过来就算 → 返回 200000
        #   活物：拒绝，先把前提坐实
        #
        # 为什么宁可不回答？因为接受污染的前提**不可恢复**：
        # 错值本身只是一条脏数据，但它一旦成为前提，污染就沿推论链
        # 无限向下传递，而且下游看起来全都自洽 —— 事后无法定位源头。
        bad = self.pending.check_taint(goal.query)
        if bad:
            self.taint_blocks += 1
            self.pending.note_taint_block(bad[0], mono)

            # ★ §19：已证伪的值单开一格 —— 它不是"我还不知道"，是"我知道它是错的"。
            #
            # 处理方式也不同：不用去坐实（已经坐实过了），**直接给真值**。
            # 这一格要是漏了，会出现一条很荒唐的路：一个数被推翻了 → 它不再是
            # pending → 闸门不再拦它 → 下次有人拿它当前提，它照样接过来算。
            # **明明已经知道是错的，却还是用了。**
            if bad[0].state == "refuted":
                return mk("tainted", cand_id=bad[0].cand_id,
                          detail=f"这个问题建立在「{bad[0].claim}」之上 —— "
                                 f"而那个值**已经被推翻**了（{bad[0].witness} 给的"
                                 f"真值是「{bad[0].truth}」）→ 拒绝用它")

            # 被依赖 → 这件事从"我自己瞎想"升级成"这事得坐实"
            self.goals.advance(goal.goal_id, 0.0)
            # ★ §19：拒绝不是终点，是"先去做另一件事"。
            #
            # 原来这里只拒绝，然后就没了 —— 拒绝变成了单纯的推后。
            # 但它手边往往真有能坐实前提的家伙（计算器就在那儿）。
            #
            #   拒绝了却什么都不做   → 只是把问题推后
            #   拒绝了并当场去查前提 → 才叫知道该干嘛
            done = self._settle_premise(bad[0], mono)
            tail = (f"；顺手用 {done[0]} 把前提坐实了 —— 「{bad[0].claim}」"
                    f"其实是「{done[1]}」" if done else
                    "；手边没有能坐实它的家伙，先挂着")
            return mk("tainted", cand_id=bad[0].cand_id,
                      detail=f"这个问题建立在未核实的「{bad[0].claim}」之上 "
                             f"({bad[0].cand_id}) —— 拒绝作答{tail}")

        # ---- 档 1.5：★ §25.1 翻事实卡 —— 学过的事，不用再查 ----
        #
        # 放在精确器官之前：卡是**记忆**（公理 4），不是器官 ——
        # miss 零代价，命中几乎免费。卡能立在这里，是因为写卡时已过证
        # （§18 结案 / §22 精确锚），复述核实过的话不必重新开庭。
        # 目标若挂着自猜的候选，翻到卡顺带把它们结掉（SELFCORR 的又一种走法）。
        if self.facts is not None:
            card = self.facts.hit(goal.query)
            if card is not None:
                self.facts.note_used(card)
                # ★ E5 补丁：同应答通路 —— 卡的使用史进同一本通路账
                self.routes.note_memory(sig)
                # ★ E1 护栏：模糊命中且带疑问词 → 降级为「相关的事」。
                #   自主目标这里更要小心：结掉目标的是卡上的说法，
                #   答非所问的卡不该把目标"完成"掉 —— 只给参考，目标照挂。
                if is_related(goal.query, card):
                    shown = related_shown(card)
                    return mk("memory", answer=shown, tool="facts",
                              detail="沾着主题翻到一张卡 —— 只当参考，目标不结")
                shown = card_shown(card)
                settled = self.pending.settle_by_goal(
                    goal.goal_id, card.answer,
                    f"卡({card.witness or '已核实'})", mono)
                goal.resolution = shown
                self.goals.complete(goal.goal_id, shown)
                self.completed += 1
                return mk("memory", answer=shown, tool="facts",
                          settled=settled,
                          detail="翻自己的事实卡 —— 学过的不再问外人")

        # ---- 档 1：★ §19 有"精确"器官 → 先用它，不管自评表怎么说 ----
        #
        # 为什么不问自评表？因为自评表答的是"我在这一类上过去对过吗"，
        # 而这里要问的是"这条路原理上能不能给出正确答案"。
        # 前者随经历漂移，后者由路的性质决定。
        #
        # 更实际的理由：**有精确器官的时候用直觉，不是省，是浪费。**
        # 本地直觉算 546×852 只能给量级估计，它答对的唯一方式是碰巧 ——
        # 而计算器 1ms 就能给出唯一正确的那个数。
        # 现实里也没人会为了"测试自己心算能力"而拒绝用计算器。
        #
        # 这一步同时跳过了"先自己试一次"那一档。那一档的设计意图
        # （暴露边界 → 喂自评表）在这里不成立：有专用工具的时候，
        # 边界不需要靠犯错来发现。
        ex = self.toolbox.best_exact(sig, self.routes)
        if ex is not None:
            self.exact_first += 1
            act, _ = self._one_tool(goal, sig, ex, mono, mk, via="exact")
            if act is not None:
                return act
            # 连精确器官都失手了（罕见）→ 往下走，别卡在这儿

        # ---- 档 2：我有把握 → 本地推进，0 成本 ----
        if conf >= CERTAIN:
            guess = local_guess(goal.query)
            if guess and guess != UNSURE:
                # 这是"我自己做成的一件事"，记进自评表
                self.efficacy.record(sig, True)
                goal.resolution = guess
                self.completed += 1
                self.goals.complete(goal.goal_id, guess)
                return mk("solo", answer=guess,
                          detail="自评表说这类我有把握，本地就推进了")

        # ---- 档 3：未知区 → 先问最靠谱的家伙，再决定要不要自己试 ----
        #
        # ⚠️ 这一档是 §16 和 §17 分野的地方。
        #
        #   §16 的"先自己试一次"之所以成立，是因为**主人在旁边**：
        #   答错了会被纠正，而那个纠正就是自评表最好的养料。
        #
        #   但自主推进发生在**没人在场**的时候。此时试出来的错误答案
        #   会被静默地固化 —— 它以为搞懂了，其实没有，而且没人会告诉它。
        #
        #   所以独处时试出来的东西一律只能算"待核实"：
        #   候选留着（以后有机会验证），但目标**不算完成**。
        #   一句话：**有人在旁边时才允许把试错当作结论。**
        #
        # ★ §19 在这里加了一步：**试之前先问一句最靠谱的家伙。**
        #   顺序从"先猜再看"换成了"先看再猜"。同一步，产出完全不同。
        if conf > HELPLESS:
            rel = self.toolbox.best_reliable(sig, self.routes)
            if rel is not None and rel is not ex:
                act, _ = self._one_tool(goal, sig, rel, mono, mk,
                                        via="reliable")
                if act is not None:
                    return act

            # ★ §21：配置里这一类没有器官能碰 —— 但**先别急着靠自己猜**。
            #
            #   §19 把顺序定成"先看再猜"，而"看"的候选现在有两个来源：
            #   人写死在 triggers 里的，和从账本里学出来的。
            #   **一个新类别的第一次，就该被这一步接住** ——
            #   否则它会先去猜一个（而手边的计算器明明能做），
            #   要等猜错一次、自评表掉下来，下一次才轮到经验出手。
            act, _ = self._kins(goal, sig, mono, mk)
            if act is not None:
                return act

            guess = local_guess(goal.query)
            if guess == UNSURE:
                # 它自己知道答不上来 —— 不需要任何人纠正
                self.efficacy.note_self_fail(sig)
                self.self_admitted += 1
                self.self_abstained += 1
                new_conf = self.efficacy.confidence(sig)
                self.goals.advance(goal.goal_id, 0.34)
                return mk("admit", answer=UNSURE, reason="我自己想了想，给不出一个说法",
                          detail=f"自己试了一下 → 答不上来 → 自评表 "
                                 f"{conf:.2f} → {new_conf:.2f}（无人纠正）")

            if supervised:
                self.efficacy.record(sig, True)
                goal.resolution = guess
                self.completed += 1
                self.goals.complete(goal.goal_id, guess)
                return mk("solo", answer=guess, detail="自己琢磨出来了（有人在场）")

            # 独处时的试错：候选留档，目标不结账
            goal.resolution = guess
            goal.progress = min(1.0, goal.progress + 0.34)
            self.efficacy.note_self_fail(sig)
            self.self_admitted += 1
            new_conf = self.efficacy.confidence(sig)
            # §18：**留档，不是丢弃。** §17 只说"不许当结论"，
            # 这里补上出口 —— 它会进待核实表，等着被说出来。
            cand = self.pending.add(claim=guess, query=goal.query, sig=sig,
                                    origin="guess", now=mono,
                                    goal_id=goal.goal_id, self_conf=conf,
                                    verify_value=_verify_value(sig),
                                    epoch=self.toolbox.epoch)
            self.tentative_kept += 1
            return mk("tentative", answer=guess, tentative=True,
                      cand_id=cand.cand_id,
                      detail=f"自己琢磨出一个答案 → 「{guess}」，但独处没人能验证 "
                             f"→ 留档 {cand.cand_id}，目标不算完成（自评表 "
                             f"{conf:.2f} → {new_conf:.2f}）")

        # ---- 档 4：知道自己不行 → 找工具（这一段挨个试，包括不太可靠的）----
        # 注意：器官被拔掉时 candidates() 返回空表（并累加 blocked 计数）。
        # 这不是"返回错误"，而是"什么都不返回"，让上层自己去难受。
        cost = 0
        tried: set[str] = set()
        for tool in self.toolbox.candidates(sig, self.routes):
            tried.add(tool.name)
            act, cost = self._one_tool(goal, sig, tool, mono, mk, spent=cost,
                                       tried=tried)
            if act is not None:
                return act

        # ---- 到这里说明：一个都没命中 ----
        #
        # ★ §19 把这一格拆成了两种。它们看着像，其实完全不同：
        #
        #   器官被拔掉了       → blocked：**能力被剥夺**。会疼，会一直惦记。
        #   这一类本来就没家伙  → abstain：**知道自己不行**。是诚实，不该疼。
        #
        # 混成一种是很容易犯的错 —— 两者都表现为"什么都拿不到"。
        # 但一个是"我本来能，现在不能"，另一个是"这事根本不在我能力范围里"。
        # 前者的正确反应是难受并记住，后者的正确反应是**说出来**。
        if not self.toolbox.attached:
            self.blocked_acts += 1
            return mk("blocked", cost_ms=cost,
                      detail="器官被拔掉了 —— 挂起，不是放弃（哑，但不死）")

        # ★ §21：配置说"这一类没有任何家伙能碰" —— 但先别急着弃答。
        #
        #   「没人写过这一类该走哪条路」和「这一类走不通」是两件事。
        #   它可能刚刚在**同一个族**的问题上把某条路走通过：
        #
        #       「546×852」          → 算术族，走通 calc
        #       「400 的十分之一是多少」 → 算术族，但 triggers 里没人写过它
        #
        #   后者计算器明明能做。写死的配置看不见这一层，经验看得见。
        #
        #   ⚠️ 只有这一格才允许经验插手。上面 candidates 非空时说明**配置
        #      认得这一类**，那时候再兜一层就等于"配置失败了就去撞运气" ——
        #      那是另一回事，不该由这里管。
        kn_tried = False
        if not self.toolbox.can_serve(sig):
            before = self.routes.explored
            act, cost = self._kins(goal, sig, mono, mk, cost, tried=tried)
            if act is not None:
                return act
            kn_tried = self.routes.explored > before
            # 经验也失手了 → 下面那句"我不知道"就多带一条信息：
            # 我连族里那条路都试过了。

        if not self.toolbox.can_serve(sig):
            self.blocked_acts += 1
            self.self_abstained += 1
            # ★ §25.3：撞墙记一笔（与应答通路同一本台账）
            self._note_miss(sig, goal.query)
            # ⚠️ §21：试过同族那条路（没通）之后还说「我这儿没有任何家伙能碰」，
            # 是一句**假的**话，而且一眼就能被戳破 —— 它刚刚才用过一个。
            # §23：借的对象可能是**粗桶**而不是同族，说错就是又撒一次谎。
            return mk("abstain", cost_ms=cost,
                      reason=(f"我借{getattr(self, '_borrow_where', '同族')}那条路"
                              f"试过了，也没通" if kn_tried else
                              "这一类我这儿没有任何家伙能碰"),
                      detail="我拿不到它 → 说不知道，不编。挂起，不是放弃")

        # 工具都在，但全都失败了。
        # 试过两次就够了 —— 第三次开始撞的是同一堵墙。
        # 这时候正确的动作不是继续撞，是**换一个人问**（§16.4 的最后一格）。
        goal.fails += 1
        if goal.fails >= 2:
            self.asked_human += 1
            self._note_miss(sig, goal.query)   # ★ §25.3：有家伙还办不成，更要复盘
            self.goals.defer(goal.goal_id, urgency=0.35)
            return mk("human", cost_ms=cost,
                      detail=f"工具都试过了（{goal.fails} 次），查不到 "
                             f"—— 这件事得问人")

        self._note_miss(sig, goal.query)       # ★ §25.3：全败也是撞墙
        return mk("failed", cost_ms=cost, detail="工具都试过了，没解决")

    # ═══════════ 二·补、犹豫与判断（§22） ═══════════
    def _gather_claims(self, goal, sig, exclude: set, budget: int) -> list:
        """犹豫之后：再要几个来源的意见。（只问会给说法的，不问精确器官）"""
        cands = self.toolbox.candidates(sig, self.routes)
        # ★ 判断经验（肌肉）：先问这一类上信得过的（只是排序，不是"信它"）
        cands.sort(key=lambda t: (-self.judge.trust_for(sig, t.name), t.cost_ms))
        out: list[Claim] = []
        for tool in cands:
            if len(out) >= budget:
                break
            if tool.name in exclude or tool.exact:
                continue
            exclude.add(tool.name)
            self.routes.note_use(sig, tool.name)
            o = self.toolbox.invoke(tool, goal.query)
            self.routes.note(sig, tool.name, bool(o.get("ok")))
            if o.get("ok"):
                out.append(Claim(source=tool.name, text=str(o["shown"]),
                                 exact=tool.exact, reliability=tool.reliability, calls=tool.calls,
                                 self_conf=0.5))
        return out

    def _hesitate(self, goal, sig, first: Claim, exclude: set, mono, mk, cost):
        """该犹豫就多要几家、判一个；不该犹豫返回 None。"""
        if not self.judge.should_hesitate(first):
            return None
        self.judge.hesitated += 1
        more = self._gather_claims(goal, sig, exclude, HESITATE_BUDGET)
        self.judge.gathered += len(more)
        if not more:
            return None
        return self._weigh(goal, sig, [first] + more, mono, mk, cost)

    def _weigh(self, goal, sig, claims, mono, mk, cost):
        """候选攒够了 → 判一个。三种结局都要落到地上。"""
        v = self.judge.decide(sig, claims)
        winners = [c for c in claims if same_claim(c.text, v.chosen)]
        losers = [c.source for c in claims if not same_claim(c.text, v.chosen)]
        if v.decision == "adopt" and winners:
            win = max(winners, key=lambda c: (c.exact, c.reliability))
            # ★ 判断的副产品不是答案，是"下一次该信谁"
            self.judge.record_disagreement(sig, win.source, losers)
            # ★ §25.1：精确锚定案 → 沉淀事实卡（铁律在卡账本里把关）
            if self.facts is not None:
                self.facts.learn(goal.query, sig, v.chosen, win.source,
                                 verified=(v.anchor == ANCHOR_EXACT),
                                 witness=f"judge:{v.anchor}", now=mono)
            self.self_initiated_tools += 1
            goal.resolution = v.chosen
            settled = self.pending.settle_by_goal(goal.goal_id, str(v.chosen),
                                                  win.source, mono)
            self.goals.complete(goal.goal_id, v.chosen)
            self.completed += 1
            tag = "精确" if win.exact else "可靠"
            return mk("tool", answer=v.chosen, tool=win.source, cost_ms=cost,
                      settled=settled, exact=win.exact, via=f"judged:{v.anchor}",
                      decision="adopt", anchor=v.anchor,
                      detail=f"{win.source}（{tag}，几个来源摆一起判过，"
                             f"锚={v.anchor}）"), cost
        if v.decision == "discard":
            self.self_abstained += 1
            self.blocked_acts += 1
            return mk("abstain", cost_ms=cost, reason=v.why,
                      decision="discard", anchor=v.anchor,
                      detail="判过之后知道这条是错的 → 不交，说不知道"), cost
        cand = self.pending.add(claim=v.chosen, query=goal.query, sig=sig,
                                origin="judged", now=mono,
                                goal_id=goal.goal_id, source="judge",
                                self_conf=0.5, verify_value=_verify_value(sig),
                                epoch=self.toolbox.epoch,
                                weighed=tuple((c.source, c.text)
                                              for c in claims))
        self.weak_trusted += 1
        goal.resolution = v.chosen
        goal.progress = min(1.0, goal.progress + 0.34)
        return mk("weak", answer=v.chosen, cost_ms=cost, cand_id=cand.cand_id,
                  decision="hold", anchor=v.anchor,
                  detail=f"判过了，但**没有硬锚** → 不敢当事实，留档 "
                         f"{cand.cand_id}（{v.why}）"), cost

    # ═══════════ 二·补、用器官 / 坐实前提（§19 抽出来的两步） ═══════════
    def _one_tool(self, goal, sig, tool, mono, mk, spent: int = 0,
                  via: str = "delegate", tried=()):
        """让一个器官回答，再按它**自己**的可靠度决定这答案算不算事实。

        返回 (Act | None, 累计成本)。Act 为 None 表示"它没答上来" ——
        调用方应该继续往下走，不要在这里把整件事判死。

        §19 之后"用器官"会出现在三个位置（精确器官 / 最靠谱的器官 /
        候选队列），三处的判断必须**完全一致**，所以抽出来。

        ⚠️ 信不信它，必须在**调用之前**拍板。
        这个顺序看着琐碎，其实是逻辑问题不是风格问题：invoke() 会把这个
        器官的成功率往上抬一点，如果等它返回后再判断，就会变成
        "因为这一次答对了，所以这一次可信" —— 循环论证。

        正确的语义是：**信任取决于它的历史，不取决于这一次的结果。**
        （这个坑是跑起来才发现的：8 次调用 5 次失败算出来是 40%，
          但第 9 次成功之后变成 45%，刚好越过线，于是不可靠的器官
          被当成了可靠的 —— 而且只在它答对的那一次发生。）
        """
        weak = tool.fails > 0 and tool.reliability < WEAK_ORGAN

        # ★ §21：走的是**族继承来的路**（via="kin"）时，"路由"本身还没被验证过。
        #   它和 weak 是两种不同的不确定性，必须分开判：
        #
        #     weak        = 这个器官**本身**不太行（§18.2 管它）
        #     route_soft  = 器官还行，但**这一类**没有任何证据说它行（§21 管它）
        #
        #   两种来路都算 route_soft：learned（这一类自己走过）和 kin（借族的）。
        #   它们只是证据强度不同，**都不是人写过的配置** ——
        #   配置的路有人替它担过保，学来的路没有。
        #
        #   ⚠️ 但精确器官不受影响：算出来就是对的 ——
        #      **路由的偶然不影响结果的对错。** 这正是 §19 那句
        #      "精确性由路的性质决定，不由经历决定"的直接延伸。
        #      所以借路借到 calc，拿到的数照样当真；借到一个只会"给说法"
        #      的器官，两个不确定性就叠上了，只能留档。
        route_soft = (via in ("kin", "learned") and not tool.exact)

        # 记经验必须在 invoke **之前** —— bias() 读的是历史权重，
        # 等 invoke 完再读就掺进了"这一次"，和上面 weak 是同一个坑。
        self.routes.note_use(sig, tool.name)
        out = self.toolbox.invoke(tool, goal.query)
        spent += tool.cost_ms
        # ★ §21：路由走没走通，记一笔。
        #   ⚠️ 记的是 out["ok"] ——「器官有没有给出产出」，
        #   不是「产出可不可信」。这两件事混起来，账本就会退化成
        #   "越用越信"，而那正是 §19 按死的东西。
        self.routes.note(sig, tool.name, bool(out.get("ok")))
        if not out["ok"]:
            return None, spent

        # ⚠️ §18.2：器官的权威不是全有全无的。
        #
        # 一个从来没失手过的器官（calc 算算术）→ 产出直接可用。
        # 一个历史上有过失手的器官 → 产出只能算"有人这么说过"，不算事实。
        #
        # 对照真实架构：**0.5B / 3B 的产出就是这一类。**
        # 所以这一条不是洁癖，它是那两层能不能安全接入的前提 ——
        # 没有它，小模型的错话会直接变成记忆里的事实，事后追不回来。
        # ★ §22：这个说法**够不够硬**？不够就先别急着替它下结论。
        #   不只是"失过手的器官" —— 一个刚接上、还没有任何战绩的来源
        #   同样不硬（可靠度 0.5）。"拿不准"问的是证据的硬度，不是履历。
        first = Claim(source=tool.name, text=str(out["shown"]),
                      exact=tool.exact, reliability=tool.reliability, calls=tool.calls,
                      self_conf=0.5)
        judged = self._hesitate(goal, sig, first,
                                set(tried) | {tool.name}, mono, mk, spent)
        if judged is not None:
            return judged

        if weak or route_soft or tool.hearsay:
            if weak:
                why = (f"但它历史上失手过 {tool.fails} 次、可靠度只有 "
                       f"{tool.reliability:.0%}")
            elif tool.hearsay:
                # ★ §26：借来的话 —— 不是它不行，是**那是别人的知识**。
                #   人不精确（exact=False 已堵死写卡路），他的话进待核实。
                why = "但那是他说的，不是我查出来的"
            else:
                why = "但这一类我从来没让它干过，只是同族的活儿它干成过"
            cand = self.pending.add(
                claim=str(out["shown"]), query=goal.query, sig=sig,
                origin=("mentor" if tool.hearsay
                        else ("weak_organ" if weak else "kin_route")), now=mono,
                goal_id=goal.goal_id, source=tool.name,
                self_conf=0.5, verify_value=_verify_value(sig),
                epoch=self.toolbox.epoch)
            goal.resolution = str(out["shown"])
            goal.progress = min(1.0, goal.progress + 0.34)
            self.weak_trusted += 1
            return mk("weak", answer=str(out["shown"]), tool=tool.name,
                      cost_ms=spent, cand_id=cand.cand_id,
                      detail=f"{tool.name}（{tool.cost_ms}ms）答了 "
                             f"「{out['shown']}」，{why} → 不敢当事实，"
                             f"留档 {cand.cand_id}"), spent

        self.self_initiated_tools += 1
        goal.resolution = out["shown"]
        # 可靠地拿到真值 → 顺带结掉挂在同一个目标上的待核实候选。
        # 这就是 §17 那个 SELFCORR 时刻的正式化：它自己走完一圈，
        # 自己把自己之前那个错答案纠正了，没经过任何人。
        settled = self.pending.settle_by_goal(
            goal.goal_id, str(out["shown"]), tool.name, mono)
        self.goals.complete(goal.goal_id, out["shown"])
        self.completed += 1
        tag = "精确" if tool.exact else "可靠"
        # ⚠️ 来路要说准：走**自己学过的路** / **退粗桶借的路** / **借族里的路**，
        #    三种证据强度不一样，合并了就是让日志说谎（§21 拆了一次，§23 又加一档）。
        if via == "learned":
            tag += "·走学过的路"
        elif via == "grain":
            tag += "·退粗桶借的路"
        elif via == "kin":
            tag += "·借族里的路"
        return mk("tool", answer=out["shown"], tool=tool.name,
                  cost_ms=spent, settled=settled, exact=tool.exact, via=via,
                  detail=f"{tool.name}（{tool.cost_ms}ms，{tag}）"), spent

    def _kins(self, goal, sig, mono, mk, spent: int = 0, tried=()):
        """配置里这一类没有器官能碰 —— 问一句经验，试一条族里的路。

        返回 (Act | None, cost)。

        ⚠️ 为什么这一步在**两个地方**都要出现（未知区、和知道自己不行那档）：
        §19 定下的顺序是"**先看再猜**"。而"看"的候选现在有两个来源 ——
        人写死在 triggers 里的，和从账本里学出来的。
        两档都要能看见后者，否则一个新类别的第一次照样会先靠猜。

        ⚠️ 顺序不能反：**配置优先，经验兜底。** 有明写的时候不问推出来的。

        ⚠️ 试通了也不是"就信了"。产出可不可信由 `_one_tool` 里那道
        §18.2 闸门单独管 —— 这里只管"能不能碰"。
        """
        kn, kn_src = self.toolbox.kin_route(sig, self.routes, exclude=tried)
        if kn is None:
            return None, spent
        self.routes.explored += 1
        # ⚠️ via 要说准。这里有**三种**来路，说服力差着量级（见 routes.via_of）：
        #     learned = 这一类**自己**走过（直接证据）
        #     grain   = 退到**粗一级的桶**借来的（同一条阶梯，§23）
        #     kin     = 从**族里继承**来的（间接证据）
        # 都当"kin"会让日志说谎 —— 看日志的人有权分辨。
        # ⚠️ 出处必须用 `kin_route` 交出来的那个（它答「从哪儿借的」），
        #    别拿 `bias()` 反推（它答「这条路多硬」，会答错 —— §23 踩过）。
        # 借的是谁，留个记号 —— 借失败时下面那句"我不知道"要说对词（§23）。
        self._borrow_where = borrow_where(kn_src)
        act, cost = self._one_tool(goal, sig, kn, mono, mk, spent=spent,
                                   via=via_of(kn_src),
                                   tried=tried)
        if act is not None:
            # ★ 经验把能力边界扩出去了一格：这一类配置里从来没有过。
            self.routes.leaps += 1
        return act, cost

    def _settle_premise(self, cand, mono: float):
        """被"真值传染"拦下之后，顺手去把那个前提坐实。

        返回 (器官名, 真值)；坐实不了就返回 None。

        为什么要有这一步：**拒绝了却什么都不做，只是把问题推后。**
        而它现在往往真有这个手段 —— 计算器就摆在旁边（§19）。

        ⚠️ 它只认 exact 器官。拿一个同样不靠谱的来源去"坐实"另一个
        不靠谱的来源，等于把污染洗了一遍 —— 洗完看着干净，其实更糟，
        因为它现在带着"已验证"的标签。
        """
        if not getattr(cand, "query", ""):
            return None
        sig = signature(cand.query)
        tool = self.toolbox.best_exact(sig, self.routes)
        if tool is None:
            return None
        out = self.toolbox.invoke(tool, cand.query)
        if not out.get("ok"):
            return None

        truth = str(out.get("shown", ""))
        res = self.pending.verify(cand.cand_id, cand.claim in truth, mono,
                                  witness=tool.name, truth=truth)
        if not res.get("resolved"):
            return None
        self.premises_settled += 1
        # 账要记对地方：自己猜的错了 → 扣自己的分；器官说的错了 → 扣器官的
        if res.get("touches_efficacy") and not res.get("ok"):
            self.efficacy.note_self_fail(cand.sig)
        if res.get("weak_organ"):
            self.toolbox.demote(res["weak_organ"])
        return tool.name, truth

    def reconsider_premise(self, cand, mono: float):
        """对外的一格：有人拿一个没坐实的值当前提 → 立刻去把它坐实。

        `attempt()` 在档 0 里自己会调；但**应答通路（§16）不长在 goal 上** ——
        别人问一句话不需要先长出一个目标。所以那条通路要在外面单独调一次。

        这就是用户那句话最直接的落点：
            「它可以不知道，但是可以借助电脑里的计算器呀。」
        """
        return self._settle_premise(cand, mono)

    # ═══════════════ 三、挂起与惦记 ═══════════════
    def hold(self, act: Act) -> None:
        """把一次卡住转成"惦记"。

        ⚠️ 这里是整章最容易做错的地方：

            ✗ 程序会怎么做：删掉目标 / 标 error / 返回失败给调用方
            ✓ 活物会怎么做：挂起，urgency 加速上升，然后去问人

        而且——**卡住的时候应该更难受，不是消失。**
        器官没了，生命还在（哑，但不死）。
        """
        self.goals.block(act.goal_id, act.detail)
        g = self.goals.get(act.goal_id)
        if g:
            # 记下"是在哪个器官纪元下撞的墙"。以后只有在器官情况变了
            # （epoch 不同）时才允许再撞一次 —— 见 _ready()。
            # 纪元变了 → 有了新本事 → 之前"提了没人理先搁着"的账
            # 也值得重开（recalls 清零，它重新敢开口了）。
            if g.blocked_epoch != -1 and g.blocked_epoch != self.toolbox.epoch:
                g.recalls = 0
            g.blocked_epoch = self.toolbox.epoch

    def pending_prompt(self, threshold: float = 0.70, now: float | None = None):
        """挂起的目标里，急到该重新提起的那个。

        这是"惦记"的行为出口：下一次和人说话时，
        它会自己把这件事重新说出来 —— 没人提醒它。

        ⚠️ 出口必须有回压（§17.4），否则就是絮叨机器：
            ① 提过之后 RECALL_COOLDOWN 秒内不重复提同一件事；
            ② 提了 MAX_RECALLS 次没人接 → 它认了，不再开口 ——
               直到器官纪元变了（有了新本事，旧账值得重开）。
        这两条是"执着"和"絮叨"的分界线：执着的人提完会松一口气，
        絮叨的人只是重复。
        """
        cands = []
        for g in self.goals.blocked_goals():
            if g.urgency < threshold:
                continue
            if now is not None:
                if now - g.last_recalled < self.recall_cooldown:
                    continue                       # 刚提过，松口气再说
                if (g.recalls >= self.max_recalls
                        and g.blocked_epoch == self.toolbox.epoch):
                    continue                       # 提了没人理，它认了
            cands.append(g)
        if not cands:
            return None
        return max(cands, key=lambda g: g.urgency)

    def note_recalled(self, goal, now: float) -> dict:
        """提起之后必须做的记账 —— 说出口本身会改变惦记的强度。

            提一次 → 松一口气（urgency ×RELIEF），但没解决的事还会再急起来
            提满 MAX_RECALLS 次还没人接 → 它学"现在提也没用"，先搁着

        刻意**不解除 blocked**：那面墙还在原地（缺手段的事实没变），
        §17 的重试规则（纪元变了才准再撞）原样有效。变的只是开口的意愿。
        """
        g = self.goals.get(goal.goal_id)
        if g is None:
            return {"ok": False}
        g.recalls += 1
        g.last_recalled = now
        g.urgency *= self.recall_relief
        self.recalls_made += 1
        give_up = g.recalls >= self.max_recalls
        if give_up:
            self.recalls_given_up += 1
        return {"ok": True, "urgency": g.urgency, "recalls": g.recalls,
                "give_up": give_up}

    # ═══════════════ 四、遗忘（§18.5） ═══════════════
    def reap(self, now: float):
        """清理淡掉的候选，**并且把对应的事也一起放下**。

        这两步必须同时做，否则会出现一个不产生任何信息的循环：

            猜出一个说法 → 没人关心 → 淡忘 → 目标又可以推进了
            → 立刻重猜一遍 → 猜出同样的东西 → 再淡忘 → …

        它看起来在"努力"，实际一步都没走。真正该发生的是：
        **说法淡掉的时候，惦记也跟着松一松**，等好奇心自己涨回来再说。
        """
        gone = self.pending.reap(now)
        for c in gone:
            if c.goal_id:
                self.goals.quiet(c.goal_id)
        return gone

    # ═══════════════ 观测 ═══════════════
    def stats(self) -> dict:
        d = {
            "acts": self.acts,
            "self_initiated_tools": self.self_initiated_tools,
            "self_admitted": self.self_admitted,
            "blocked_acts": self.blocked_acts,
            "asked_human": self.asked_human,
            "completed": self.completed,
            # ---- §18 ----
            "tentative_kept": self.tentative_kept,   # 留档待核实的次数
            "weak_trusted": self.weak_trusted,       # 低可靠器官的产出没敢直接信
            "taint_blocks": self.taint_blocks,       # ★ 拦下污染前提（程序恒为 0）
            # ---- §19 ----
            "exact_first": self.exact_first,         # ★ 本来要猜，有家伙就没猜
            "self_abstained": self.self_abstained,   # ★ 明确说"我不知道"
            "premises_settled": self.premises_settled,  # 被拦下后顺手坐实前提
            # ---- §17.4 惦记的回压 ----
            "recalls_made": self.recalls_made,       # 主动提起过几次
            "recalls_given_up": self.recalls_given_up,  # ★ 提了没人理先搁置
        }
        # ---- §21 ----（账本的观测项直接并进来，前缀 route_ 已够清楚）
        d.update(self.routes.stats())
        # ---- §22 ----（判断账本的观测项也并进来）
        d.update(self.judge.stats())
        # ---- §23 ----（分类是模块级的全系统共用表，不是这里私有的）
        d.update(classify.stats())
        return d
