# -*- coding: utf-8 -*-
"""通路 —— 从账里读出"该走哪条路"，再决定这一步往哪走。

★ 它**自己不记账**。账在 `ledger/`（可读、可归并、只追加），这里只读。
  分工这么切是为了让"账"是唯一真相来源：
  万一哪天想换一套决策规则（比如 S3 的反射快路径），换掉这个文件就行，
  账一个字都不用动。

决策依据的优先级（越具体越优先）：

    元经验（带条件的结论）  →  情境个案  →  无条件偏经验  →  探索

★ 一条刚性边界（上一轮实测钉死的）：
  **试过且不划算的路，彻底不再选。**
  留一线（比如 0.15 的底噪）会让它偶发尝到甜头、均值回升、自我强化 ——
  一票否决必须是刚性的。代价是"不再试探"，好处是学到的边界不再被丢掉。

⚠️ 它只决定"这一步往哪走"，**不判断对不对**。对不对要外部锚（S5）。
"""

from __future__ import annotations

from typing import NamedTuple

from core.tuning import BASE, DEAD, EXPLORE
from ledger import Experience, MetaLedger
from world.actions import ACTIONS

ALWAYS = "always"

# ★ S39（评审）：**策略池**（写死 —— 它是索引结构：池子里有哪几种「用」的做法）
#   · plain = **不用条件**（就是现在的基线）
#   · mix   = 混合（贝叶斯收缩）　　　· gate = 门控（否决器）
#   ★ 「**选哪个**」不写死 —— 交给策略层自己的账本与疼（那才是该长出来的内容）。
POLICIES = ("plain", "mix", "gate")
POLICY_COLD = 600      # 冷启动：前这么多拍**轮流用三种**（【拍的】）

# ★ S29 模式 B：**个案薄**的阈值 —— 与 `ledger/extract.py` **共用同一个常量**
#   （否则"拆条件的阈值"和"用条件的阈值"不匹配 —— 评审钉子一）
# ★ S33：决策侧用它 —— **`DECIDE_K`**（贝叶斯收缩强度 = DECIDE_MIN_SAMPLES）
#   ⚠️ 必须**实时**读（`ex.DECIDE_K`），不能用 `from ... import DECIDE_K` ——
#      后者拿的是**导入时的值（副本）**，台子改常量它看不到（实测踩过：五档扫描结果一模一样）。
import ledger.extract as ex                               # noqa: E402


class Choice(NamedTuple):
    action: str
    expected: float | None      # 这条路的期望收益；None = 从没走过
    source: str                 # **账的来源**：meta / cond / always / abstract / explore / 借:…
    explored: bool = False      # ★ S25：这一拍是不是**它自愿试的**（→ 证据无偏）


def _is_coarser_than_factor(key: str) -> bool:
    """阶梯给的这一级，是不是**比「因子层」更粗**？（S24 阶段一）

    ★ 为什么这么判（评审失败点 4：两层**不并列，是嵌套**）：
        字层 `rich+calm+兽*`（3 段）比因子层**更细** → 它说了算；
        天气层 `rich+calm`（2 段）比因子层**更粗**（因子含「状态 + 天气」）→ 让因子来争。
    """
    if key == ALWAYS:
        return True
    return len(key.split("#", 1)[0].split("+")) <= 2


class Nerves:
    def __init__(self, explore: float = EXPLORE, dead: float = DEAD,
                 base: float = BASE) -> None:
        self.explore = explore      # 没走过的路 → 给一个探索权重
        self.dead = dead            # 走过的、不划算的 → 0（刚性否决）
        self.base = base            # 正收益的底数
        # ★ S15：按情境分层（state → {action: 次数}）。
        #   原来是一张扁平表，`dominates()` 每次都要扫**整张表** ——
        #   而这张表随长跑一直长，于是慢拍越跑越慢（百万拍实测：它占掉 12%）。
        #   分层之后只扫当前情境那几项，**结果逐字相同**（连 tie-break 都一样）。
        self._picked: dict[str, dict[str, int]] = {}

    # -- 读账 ------------------------------------------------------------
    def look(self, state: str, action: str, exp: Experience,
             meta: MetaLedger | None = None, policy: str | None = None) -> tuple[float | None, str]:
        """读账。★ S39：`policy` 决定**这一拍用哪种「用」**（三种并列，选哪个由策略层学）。"""
        if meta is not None:
            got = meta.view(state, action)
            if got is not None:
                return got, "meta"
        v = exp.view(state, action)
        if v is not None:
            mean, n, key = v
            # ★ S39（评审）：**三种「用」并列** —— 选哪个由**策略层自己的账本**学。
            #   · `plain` = 不用条件（= 基线）　· `mix` = 混合　· `gate` = 门控
            #   ⚠️ 三条都不写死"什么时候用" —— 那正是要让疼裁决的东西。
            if policy == "gate" and meta is not None and meta.extract_on:
                g = meta.cond_gate(state, action)
                if g is not None:
                    return g, "gate"
            elif policy == "mix" and meta is not None and meta.extract_on:
                cv = meta.cond_view(state, action)
                if cv is not None:
                    return (n * mean + ex.DECIDE_K * cv) / (n + ex.DECIDE_K), "mix"
            # policy == "plain"（或 None）→ **条件不参与**，纯个案
            # ★ S24 阶段一：因子层该排在「**字层之后、天气层之前**」
            #   （评审失败点 4：字层比因子层更细，两层**不并列，是嵌套**）。
            #   所以：阶梯给的若是**比因子更粗**的那几级（天气 / 档位 / always），
            #   就让**因子抽象来争**；若给的是个案 / 同类词 / 字层（比因子细），就照用。
            #   ⚠️ 这条**不是兜底** —— 兜底（只在全空时才问）实测几乎不发生：`always` 永远有账。
            if meta is not None and _is_coarser_than_factor(key):
                got = meta.view_abstract(state, action)
                if got is not None:
                    return got, "abstract"
            if key == state:
                src = "cond"                    # 这个情境自己的经验
            elif key == ALWAYS:
                src = "always"                  # 跨所有情境的
            else:
                src = f"借:{key}"               # ★ 细的样本不够，退到粗的近亲那儿借的
            return mean, src
        if meta is not None:
            got = meta.view_abstract(state, action)
            if got is not None:
                return got, "abstract"
        return None, "explore"

    # -- 抉择 ------------------------------------------------------------
    def choose(self, state: str, exp: Experience, meta: MetaLedger | None, rng,
               pool=None, policy: str | None = None) -> Choice:
        """从一个池里挑一步。`pool` 默认是生存动作 —— 「说」也只是一种池。"""
        actions = list(pool if pool is not None else ACTIONS)
        weights = []
        for a in actions:
            mean, _src = self.look(state, a, exp, meta, policy)
            if mean is None:
                weights.append(self.explore)
            elif mean < 0.0:
                # ★ S25：**低置信时保留探索权** —— 若这个动作的「自愿试过的」（干净）
                #   与「全部证据」异号，说明这个"亏"很可能是**选择偏差**造成的
                #   （我避开它 → 还会去试的场合只剩"躲不掉的失败"）。
                #   那就不一票否决 —— 留一条试的路，否则**永远发现不了"原来还能这样做"**。
                if exp.doubtful(state, a):
                    weights.append(self.explore)
                else:
                    weights.append(self.dead)  # 明确亏 → 一票否决（刚性）
            elif mean == 0.0:
                # ★ “不好不坏”≠“被否决”：一半对一半错的路**还值得再试**。
                #   跟它并列的若全是明确亏的，它就必须能胜出。
                weights.append(self.explore)
            else:
                weights.append(self.base + mean)
            # ★ S25-B：**别人提过的候选**值得一试（"原来还能这样做"）。
            #   只抬到 `explore`：**候选不是结论** —— 它不直接改行为，只留一条试的路。
            #   ⚠️ 必须**直接盖**（不能 `max(weights[-1], explore)`）——
            #      因为"明确亏"的 `dead` 权重比 `explore` 大，`max` 抬不动它
            #      （实测：那样两臂输出**逐字相同**，候选等于没给）。
            if exp.is_hinted(state, a) and weights[-1] < self.explore:
                weights[-1] = self.explore
        action = rng.weighted(actions, weights)
        mean, src = self.look(state, action, exp, meta, policy)
        # ★ S25：这一拍是不是**它自愿试的**？
        #   ⚠️ 看 `src` **判不出来** —— `src` 说的是「账里有没有料」（"cond"/"meta"/…），
        #      不是「我怎么被选中的」。真正的判据是**选中它的那一刻算什么权重**：
        #      没料 / 恰好平 /（明确亏但"我可能错了"）→ 都算**自愿试**，那份证据是无偏的。
        explored = (mean is None or mean == 0.0
                    or (mean < 0.0 and exp.doubtful(state, action)))
        row = self._picked.get(state)
        if row is None:
            row = self._picked[state] = {}
        row[action] = row.get(action, 0) + 1
        return Choice(action=action, expected=mean, source=src, explored=explored)

    def dominates(self, state: str) -> str | None:
        """这个情境下它当下最常选什么（报告用，不参与决策）。"""
        row = self._picked.get(state)
        if not row:
            return None
        # ⚠️ tie-break 与原实现一致：先比次数、再比动作名（比的是 (n, a) 元组）
        return max((n, a) for a, n in row.items())[1]

    def snapshot(self) -> dict:
        return {f"{s}/{a}": n
                for s, row in sorted(self._picked.items())
                for a, n in sorted(row.items())}
