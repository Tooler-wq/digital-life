"""犹豫与判断 —— 拿不准时先多问几家，再按"证据的硬度"判一个。（规格 §22）

═══════════════════════════════════════════════════════════════════
  这一章补的是答题阶梯上缺失的**中间态**
═══════════════════════════════════════════════════════════════════

到 §21 为止，它面对"一个不太靠谱的来源给了个说法"时只有两个出口：

    交出去（当事实 / 当猜测）      —— §19 之前全是这个
    说不知道（弃答）               —— §19 加的
    先挂着（留档待核实）           —— §18 加的，但是**被动的**：等人来结案

三个里头**没有一个**是"我现在就去多要一个"。

    待核实（pending）= 我已经把它搁下了，等**别人**来判。
    犹豫（hesitate）= 我还没交出去，**现在**就去多问几家，**自己**先判一个。

一句话：**pending 是"先挂着"，犹豫是"再问几家"。** 前者被动等待，后者主动行动。

═══════════════════════════════════════════════════════════════════
  于是这里有两个东西：犹豫（什么时候该多要）＋ 判断（多要来的怎么判）
═══════════════════════════════════════════════════════════════════

**犹豫**只回答一个问题：这个候选够不够硬？不够，就别急着交出去。
**判断**把攒来的几个候选摆在一起，判出一个结果，而且结果只有三种：

    adopt   采纳  —— 有硬锚支持，而且没有硬锚反对
    discard 丢弃  —— **有硬锚明确否定**（"知道这个是错的"）
    hold    存疑  —— 只有弱证据（几个来源都说，但都不够硬）→ 留档，不许当事实

═══════════════════════════════════════════════════════════════════
  两条边界（骨头）—— 这两条不许学，学了就退化成"张嘴就来"
═══════════════════════════════════════════════════════════════════

**边界一：犹豫的阈值不许学。**

  什么时候该犹豫，写死（`HESITATE_CONF`），不许被经验调低。
  为什么？因为**犹豫是有成本的**（多问一家 = 多花时间 / 多花钱）。
  如果"该不该犹豫"也能学，它一定会学到"少犹豫" —— 短期总是更省。
  然后它会**逐渐忘记犹豫**，退回 §19 之前那个"张口就给"的状态。
  这和 §21 的边界正好互为镜像：§21 说"分类不学、路由学"，
  §22 说"**该不该犹豫不学；拿哪几条证据去判、学**"。

**边界二：判断的锚不许自己造。**

  一个判断要能**定案**，必须有一个外部锚：
  精确器官 / 更可靠的来源 / 人。它**不许**"凭自己觉得对"就定案 ——
  那就是 §18.3 的"自洽地错"。
  推论：**投票不是锚。** 三个不可靠来源一致 ≠ 事实。一致只降低
  "这是噪声"的概率，**不提升来源本身的可靠度**。
  所以本章有一条专门的判据：`voted_but_held` —— 多来源一致、但**仍然不敢当事实**。

═══════════════════════════════════════════════════════════════════
  三条约束
═══════════════════════════════════════════════════════════════════

① **犹豫有预算**（`HESITATE_BUDGET`）：不能无限"再问几家"。
   预算用完 → 转 pending 或 abstain。无限犹豫 = 永远不出结果 = 另一种死。
② **判断的产物必须三分家**：
     判出来的**答案**        → 反射权重（具体知识）
     判出来的**"该信谁"**    → 判断经验 `exp`（本章的肌肉）
     没判出来的              → pending，不许当事实
   三者混 = §18 的真值隔离白做。
③ **判断经验只改排序，不改锚的硬度**：
   经验可以学"这一类上 A 比 B 更常对" → 这改变**排序**。
   但经验**不能**把不可靠来源升格成可靠来源（那是 §18.2 的 `reliability`，
   只由失手率决定），也不能把精确变不精确。
   —— 和 §21 的"经验只改排序、不改信任"是同一条规矩。
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

# §23：颗粒度阶梯。判断经验也是按 (类别, 来源) 记的 ——
# 所以它撞的是**同一个**粗桶问题：桶混着，"这一类该信谁"就没有唯一答案。
from mind.classify import GRAIN_DECAY, grain

# ═══════════════════ 阈值（骨头） ═══════════════════
HESITATE_CONF = 0.55        # 信心低于此 → 该犹豫（不许学）
HESITATE_BUDGET = 3         # 犹豫时最多再要几个来源（防无限犹豫）
TRUST_ENOUGH = 0.80         # 来源可靠度到这儿……
HARD_MIN_CALLS = 5          # ……**而且得真干过 5 回**，才算"够硬"（见 Claim.hard）

# ═══════════════════ 判断经验（肌肉） ═══════════════════
JUDGE_MIN = 0.60            # 判断经验过线（与 §21 的 LEARN_MIN 同源）

# 锚的名字 —— 由硬到软
ANCHOR_EXACT = "exact"          # 精确器官：一锤定音
ANCHOR_RELIABLE = "reliable"    # 可靠来源：够硬
ANCHOR_AGREE = "agree"          # 多来源一致（**弱锚**，单独不够定案）
ANCHOR_NONE = "none"


def _norm(text: str) -> str:
    """两个说法算不算"同一个" —— 去空白、去标点、统一小写。"""
    return re.sub(r"[\s，。、,.!！?？;；:：\"'「」『』（）()\[\]【】]+", "",
                  str(text)).lower()


def same_claim(a: str, b: str) -> bool:
    """外部用：两个说法算不算同一个（供两条通路挑"赢家"用）。"""
    return _norm(a) == _norm(b)


@dataclass
class Claim:
    """一个候选说法 + 它的来路。"""
    source: str
    text: str
    exact: bool = False             # 来源是不是精确器官
    reliability: float = 0.5        # 来源的可靠度（§18.2，只由失手率决定）
    calls: int = 0                  # 它一共被问过几回（用来区分"战绩"和"没输过"）
    self_conf: float = 0.5          # 产生时它自己的信心
    refutes: bool = False           # 这条是"明确否定"（如：记忆里没有这回事）

    @property
    def hard(self) -> bool:
        """这个来源**本身**够不够硬 —— 与"有几个来源这么说"无关。

        ⚠️ 为什么可靠度够还不够、还要 `calls >= HARD_MIN_CALLS`？

            Beta(1,1) 平滑下，"连答 3 次都没被推翻"算出来就是 0.80 ——
            可那只是**没输过**，不是**有战绩**。一个刚接上、答过两三次的
            家伙，和一台上千次没失手的计算器，不是一回事。

            少了这一条，任何器官都会在答过三四次之后自动"够硬"，
            犹豫很快就不再触发 —— 判断机制会**悄悄失效**，
            而且失效得毫无痕迹（表面上一切正常，只是它越来越敢下结论）。
        """
        if self.exact:
            return True
        return (self.reliability >= TRUST_ENOUGH
                and self.calls >= HARD_MIN_CALLS)

    def __str__(self) -> str:
        kind = "精确" if self.exact else f"可靠{self.reliability:.0%}"
        return f"[{self.source}·{kind}] 「{self.text}」"


@dataclass
class Verdict:
    """判断的结果。只有三种：采纳 / 丢弃 / 存疑。"""
    decision: str                   # adopt / discard / hold
    chosen: str = ""
    anchor: str = ANCHOR_NONE
    agree: int = 0
    why: str = ""

    @property
    def adopted(self) -> bool:
        return self.decision == "adopt"

    @property
    def discarded(self) -> bool:
        return self.decision == "discard"

    def __str__(self) -> str:
        tag = {"adopt": "✓ 采纳", "discard": "✗ 丢弃", "hold": "? 存疑"}[self.decision]
        return f"{tag}（锚={self.anchor} 一致={self.agree}）{self.why}"


class Judge:
    """犹豫 + 判断。两块共用一本"判断经验"。

    它**没有**返回值以外的权力：不直接改反射权重、不直接动自评表 ——
    那些是别的层的职责（和 `PendingLedger.verify` 一样的分工）。
    """

    def __init__(self, seed: int | None = None):
        # 判断经验：(sig, source) → [对, 错]。这是**肌肉** —— 学出来的。
        self.exp: dict[tuple[str, str], list[int]] = {}
        self._off = False          # 被拔掉时：不再犹豫
        self._organs = None        # `watch_organs()` 之后才接上（见那里的注释）
        # ★ 真熵源（决策层·平局择一）：只在**排序键真正打平**时临场择一。
        #   seed=None → 系统熵；显式传 → 可复现。key 不平时仍取确定极值，
        #   所以不改变任何既有判定 —— 只让"本来就无差别"的择一不再恒取第一个。
        self._rng = random.Random(seed)

        # ---- 观测（§22）---- 带 ★ 的是"程序在结构上不可能产出"的
        self.hesitated = 0        # ★ 拿不准 → 没急着交出去的次数
        self.gathered = 0         # ★ 犹豫后**多要来的**来源个数
        self.adopted = 0          # 判断定了案（有硬锚）
        self.discarded = 0        # ★ 判断把某个说法**判成了错的**
        self.held = 0             # 判断后仍不敢当事实
        self.voted_but_held = 0   # ★ 多来源一致、但无硬锚 → 仍然 hold（边界二）
        self.learned = 0          # ★ 判断经验攒过线："这一类该信谁"
        self.exact_refused = 0    # ★ 硬锚没到场时，它没有拿投票当事实
        self.settled = 0          # ★ 结案后回头结算过的次数（学习真正发生的地方）

    # ═══════════════ 拔掉开关（§15.2） ═══════════════
    def detach(self) -> None:
        """拔掉判断 —— 退化成"第一个说话的就当真"。

        ⚠️ 拔掉之后它**还在**，只是不再犹豫（对照实验用）。
        这就是为什么判断是可以拔掉的：有它 / 没它的差别，
        只是"要不要再问一家"，不是"还能不能答"。
        """
        self._off = True

    def attach(self) -> None:
        self._off = False

    # ═══════════════ 一、犹豫（骨头） ═══════════════
    def should_hesitate(self, claim: Claim) -> bool:
        """这个候选够不够硬？不够 → 别急着交出去。

        ⚠️ 阈值写死，**不许学** —— 理由见文件头边界一。
        学它 = 学会"少犹豫" = 退回张嘴就来。
        """
        if self._off or claim.hard:
            return False
        return claim.self_conf < HESITATE_CONF

    # ═══════════════ 二、判断经验（肌肉） ═══════════════
    def _grain_rec(self, coarse: str, source: str) -> list[int] | None:
        """粗桶底下**所有细桶合并**后，这个来源的战绩。（§23）

        ⚠️ 和 `RouteLedger.grain_weight()` 同一套做法：**算出来，不存下来**。
        判断账本只往**细桶**里记（结案时 `cand.sig` 就是细的），
        所以粗桶本身永远是空的 —— 硬存一份镜像，等于把同一份证据
        摆在两个地方，迟早会被别处的遍历重复算进去（§21 那个坑）。
        """
        right = wrong = 0
        for (s, src), rec in self.exp.items():
            if src != source:
                continue
            if s == coarse or coarse in grain(s):
                right += rec[0]
                wrong += rec[1]
        if right + wrong == 0:
            return None
        return [right, wrong]

    def trust_for(self, sig: str, source: str) -> float:
        """这一类问题上，这个来源值不值得信 —— 学出来的。

        Beta(1,1) 平滑，和 §16.2 / §21 同一个口径。
        ⚠️ 它只用于**在同样硬的锚之间**排序，绝不把弱锚升格成强锚。

        §23：这一类自己还没攒下经验时，退到**粗一级的桶**去问，并打 GRAIN_DECAY 折。
        """
        rec = self.exp.get((sig, source))
        if rec:
            right, wrong = rec
            return (right + 1) / (right + wrong + 2)
        best = 0.0
        for anc in grain(sig):
            g = self._grain_rec(anc, source)
            if not g:
                continue
            right, wrong = g
            v = (right + 1) / (right + wrong + 2) * GRAIN_DECAY
            if v > best:
                best = v
        return best

    def knows_source(self, sig: str, source: str) -> bool:
        """这一类上，它已经对某个来源攒出过线的经验了吗？（= 不用再犹豫）"""
        rec = self.exp.get((sig, source))
        if not rec or (rec[0] + rec[1]) == 0:
            return False
        return self.trust_for(sig, source) >= JUDGE_MIN

    def watch_organs(self, toolbox) -> None:
        """把"谁被推翻了"记到**器官自己**头上（§18.2 的 note_overturned）。

        ⚠️ 没有这一步会出一个人命关天的 bug，而且它非常隐蔽：

            器官每答一次，`calls` 就 +1；只要它"答得出来"（返回 ok），
            `fails` 就不动。于是**一个总在胡说、但从不报错的器官，
            可靠度会一路涨到 1.0** —— 然后它就"够硬"了，
            从此不用再犹豫，说什么都算。

            这正是 §19 按死的"越用越信"，只不过换了个入口溜进来。

        正确的语义是：**它的产出被更可靠的来源推翻了，就是一次失手。**
        所以判断每判错一个来源，都要回到那个器官的账上记一笔。
        """
        self._organs = toolbox

    def _overturn(self, source: str) -> None:
        tb = getattr(self, "_organs", None)
        if tb is None:
            return
        t = tb.get(source)
        if t is not None:
            t.note_overturned()

    def note_outcome(self, sig: str, source: str, right: bool) -> None:
        """判断**事后被证实**了 → 记一笔到那个来源头上。

        这就是"通过经验与判断机制学新知识"里**经验**那一半：
        不是记住答案，是记住"这一类问题上该信谁"。

        ⚠️ 判错时要**同时**动两本账，它们不是一回事：
            判断经验（`exp`）  —— "这一类上它准不准"  ← 本章学的东西
            器官可靠度（§18.2）—— "它整体靠不靠得住"   ← 由失手率决定
        只动前者，器官的可靠度会继续虚高（见 `watch_organs`）。
        """
        was = self.knows_source(sig, source)
        rec = self.exp.setdefault((sig, source), [0, 0])
        rec[0 if right else 1] += 1
        if not right:
            self._overturn(source)
        # 只在**刚跨过线**的那一次记一笔 —— 否则每添一次都算"学会"，
        # 一条早就学会的经验会一直往上涨，那个数就没了意义。
        if not was and self.knows_source(sig, source):
            self.learned += 1

    def settle(self, cand, ok: bool, truth: str) -> int:
        """⚠️ 本章"学习"真正发生的地方 —— 案子结了，回头结算当时的几张嘴里谁对谁错。

        为什么学习发生在这里、而不在犹豫那一刻？

          犹豫的时候它**只敢暂挂**，不敢定案（没有锚）——
          那一刻它其实**还不知道谁对**，所以那一刻学不到东西。
          硬学就是"自己觉得谁对就记谁对"，那是 §18.3 的自洽地错。

          等真正的锚（人 / 更可靠的器官 / 时间）到了、案子结了，
          才有资格回头算这笔账。**判断产生待验证的结论，
          结案时才把结论变成经验。**

        这正好解释了"通过经验与判断机制学新知识"的因果次序：
        **先判断 → 再验证 → 才学习。** 三步缺一不可，顺序也不能换。
        """
        weighed = getattr(cand, "weighed", ()) or ()
        if not weighed:
            return 0
        for src, text in weighed:
            # ⚠️ 结算的是**每个来源各自的说法**，不是"当时挂上去的那一条"。
            #   这两个很容易混：当时挂的可能正是因为票数多而挑错的那条，
            #   而少数派里可能有一个说对了 —— 混起来就会**奖错人**。
            #   （这个坑跑起来才发现：cloud 明明说对了，却因为整条案子被否
            #     而一起被记成错的。）
            if truth:
                right = same_claim(text, truth)
            else:
                right = not ok        # 没有真值可对，只能按"整个说法被否"来算
            self.note_outcome(cand.sig, src, right)
        self.settled += 1
        return len(weighed)

    def record_disagreement(self, sig: str, winner: str,
                            losers: list[str]) -> None:
        """定案之后：赢的那个记一份功，说错了的那些各记一笔过。

        这一格是本章"学习新知识"最要紧的地方 ——
        **判断的副产品不是答案，是"下一次该信谁"。**
        """
        self.note_outcome(sig, winner, True)
        for src in losers:
            self.note_outcome(sig, src, False)

    # ═══════════════ 三、判断（骨头定案 + 肌肉排序） ═══════════════
    def _max_tiebreak(self, items, key):
        """max + 平局临场择一。

        排序键完全相同的多个元素（真·平局），不再恒取第一个，而是用
        可 seed 的随机源择一 —— 这是"像人一样临场发挥"最安全的一处：
        它只影响"本来就无差别"的选择，key 一旦分得出高下就仍取确定极值。
        """
        items = list(items)          # 兼容 dict_values / 生成器
        best_val = key(items[0])
        best = [items[0]]
        for it in items[1:]:
            v = key(it)
            if v > best_val:
                best_val, best = v, [it]
            elif v == best_val:
                best.append(it)
        return self._rng.choice(best) if len(best) > 1 else best[0]

    def decide(self, sig: str, claims: list[Claim]) -> Verdict:
        """把攒来的几个候选摆在一起，判一个。

        判序：
          ① 有硬锚 → 硬锚是锚，**不看票数**（可能 adopt，也可能 discard）
          ② 硬锚之间打架 → 谁更硬听谁的；一样硬 → hold
          ③ 没有硬锚 → **票数只是弱证据** → 一律 hold

        记账在这里统一做（理由：判完才知道是三种里的哪一种）。
        """
        v = self._judge(sig, claims)
        if v.decision == "adopt":
            self.adopted += 1
        elif v.decision == "discard":
            self.discarded += 1
        else:
            self.held += 1
        return v

    def _judge(self, sig: str, claims: list[Claim]) -> Verdict:
        # ⚠️ "明确否定"那种候选**没有说法**（它说的是"没这回事"），
        #    所以不能按"文本为空"过滤掉 —— 那样恰好会把唯一的硬锚扔掉。
        claims = [c for c in claims
                  if c is not None and (c.refutes or str(c.text).strip())]
        if not claims:
            return Verdict("hold", why="一个来源都没有")

        # ---- ① 硬锚优先 ----
        hard = [c for c in claims if c.hard]
        if hard:
            # 明确否定且够硬 → 判"错"
            refuters = [c for c in hard if c.refutes]
            if refuters:
                r = refuters[0]
                others = [c for c in claims if not c.refutes]
                return Verdict("discard", chosen="", anchor=_anchor_of(r),
                               agree=len(others),
                               why=f"「{r.source}」明确说没有这回事 —— 其余说法判错")

            # 硬锚之间排序：精确 > 更可靠 > 判断经验（肌肉只在这里起作用）
            # ★ 真熵源：平局时临场择一，不再恒取第一个（见 _max_tiebreak）
            best = self._max_tiebreak(
                hard, key=lambda c: (c.exact, c.reliability,
                                     self.trust_for(sig, c.source)))
            rivals = [c for c in hard if _norm(c.text) != _norm(best.text)]
            if rivals:
                # 有没有和 best 一样硬、却说法相反的？
                tied = [c for c in rivals
                        if (c.exact, c.reliability) == (best.exact, best.reliability)]
                if tied:
                    return Verdict("hold", chosen=best.text, anchor=ANCHOR_NONE,
                                   agree=1,
                                   why="两个一样硬的来源说法相反 —— 谁都定不了案")
            agree = sum(1 for c in claims if _norm(c.text) == _norm(best.text))
            return Verdict("adopt", chosen=best.text, anchor=_anchor_of(best),
                           agree=agree,
                           why=f"「{best.source}」本身够硬（{'精确' if best.exact else '可靠'}）")

        # ---- ③ 没有硬锚：票数只是弱证据，绝不定案 ----
        groups: dict[str, list[Claim]] = {}
        for c in claims:
            groups.setdefault(_norm(c.text), []).append(c)

        def rank(g: list):
            """排序键：**这一类上最可信的那个来源**优先，其次才是票数。

            ⚠️ 它只决定"先把哪条挂上去"（chosen），
            **不决定定不定案** —— 没有硬锚，一律 hold。
            这就是"经验只改排序、不改锚的硬度"在本方法里的落点。
            """
            return (max(self.trust_for(sig, c.source) for c in g), len(g))

        top = self._max_tiebreak(groups.values(), key=rank)   # 按经验挑"先挂哪条"（平局临场择一）
        loudest = max(groups.values(), key=len)     # 票数最多的那一组
        agree = len(top)
        majority = len(loudest)

        tilt = ""
        if majority >= 2 and _norm(top[0].text) != _norm(loudest[0].text):
            # 经验压过了票数 —— 这一句必须说出来，否则看日志的人会以为它数错了
            tilt = (f"（票数最多的是「{loudest[0].text}」{majority}票，"
                    f"但按判断经验挑了「{top[0].text}」）")

        if majority >= 2:
            # 有"多数一致"这个诱人的表象 → 这里正是边界二最吃紧的地方
            self.voted_but_held += 1
            return Verdict("hold", chosen=top[0].text, anchor=ANCHOR_AGREE,
                           agree=agree,
                           why=(f"{majority} 个来源说法一致，但它们**都不够硬** —— "
                                f"一致只说明不像噪声，不说明它是事实{tilt}"))
        self.exact_refused += 1
        return Verdict("hold", chosen=top[0].text, anchor=ANCHOR_NONE, agree=agree,
                       why=f"只有一个来源，而且不够硬{tilt}")

    # ═══════════════ 四、观测 ═══════════════
    def stats(self) -> dict:
        return {
            "hesitated": self.hesitated,          # ★
            "gathered": self.gathered,            # ★
            "judged": self.adopted + self.discarded,   # 定案次数
            "adopted": self.adopted,
            "discarded": self.discarded,          # ★
            "held": self.held,
            "voted_but_held": self.voted_but_held,  # ★ 边界二
            "judge_learned": self.learned,        # ★ 判断经验**过线**次数（刚跨过线那次）
            "judge_exp": len(self.exp),           # ★ 判断经验**条数**（(类,来源) 对数）
            "exact_refused": self.exact_refused,  # ★
            "judge_settled": self.settled,        # ★ 结案结算（学习发生处）
        }

    def dump(self) -> list[str]:
        out = []
        for (sig, src), (right, wrong) in sorted(self.exp.items()):
            out.append(f"{sig:<14} {src:<8} 对{right} 错{wrong} "
                       f"→ 可信={self.trust_for(sig, src):.2f}"
                       f"{'  ★已学会' if self.knows_source(sig, src) else ''}")
        return out


def _anchor_of(c: Claim) -> str:
    return ANCHOR_EXACT if c.exact else ANCHOR_RELIABLE
