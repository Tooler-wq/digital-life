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
import ledger.experience as exp_mod                          # noqa: E402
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
                 base: float = BASE, inconsistent_on: bool = False,
                 unknown_equal_weight: bool = True,
                 sniff_base_boost: bool = True,
                 downgrade_unstable: bool = True) -> None:
        self.explore = explore      # 没走过的路 → 给一个探索权重
        self.dead = dead            # 走过的、不划算的 → 0（刚性否决）
        self.base = base            # 正收益的底数
        # ★ S89：三条**人工元认知**规则的开关（默认全开 = 现状逐字不变）。
        #   Group D 关掉它们，才可能观察到"监控行为是不是长出来的"。
        #   ⚠️ 关掉不是修 bug，是**做减法**：把人的判断撤走，看系统自己剩什么。
        self.unknown_equal_weight = unknown_equal_weight
        self.sniff_base_boost = sniff_base_boost
        self.downgrade_unstable = downgrade_unstable
        # ★ S74：**「不一致」要不要参与决策**（默认关 → 现有 14 台逐字不变）。
        #   开着时：`mean < 0` 但「这个串下后果自相矛盾」→ **不一票否决**，
        #   给一个探索权重（因为 `mean` 对双峰是**假期望值** —— S71 证的 38/38）。
        self.inconsistent_on = inconsistent_on
        self.inconsistent_hits = 0   # 「不一致」真的改过几次权重（只增；观测用）
        # ★ S74：**稀疏性**把关用的计数（每个动作：不一致的串数 / 总串数）。
        #   ⚠️ 必须**缓存**：`inconsistent()` 每次要扫全部情境，每拍扫会白烧。
        self._inc_stats: dict[str, tuple[int, int]] = {}
        self._inc_seen_at: dict[str, int] = {}
        # ★ S15：按情境分层（state → {action: 次数}）。
        #   原来是一张扁平表，`dominates()` 每次都要扫**整张表** ——
        #   而这张表随长跑一直长，于是慢拍越跑越慢（百万拍实测：它占掉 12%）。
        #   分层之后只扫当前情境那几项，**结果逐字相同**（连 tie-break 都一样）。
        self._picked: dict[str, dict[str, int]] = {}

    # -- 读账 ------------------------------------------------------------
    def _sparse_inconsistent(self, state: str, action: str, exp: Experience,
                             actions: list, key: str | None = None) -> bool:
        """★ S74：这个动作的「不一致」是否**稀疏**？（稀疏才值得复活）

        ### 为什么必须稀疏（S73 的第三条判据）
        实测（同一判据 θ=0.25，公平对比）：

            全局随机（每拍独立）  精确率 0.95  **拍比例 95.2%**  ← 到处都有 = **噪声**
            局部随机（1/5 串）    精确率 0.96  **拍比例 10.1%**  ← 稀疏   = **条件**

        → 「不一致」**不能一律复活** —— 否则全局噪声会让它一直探索（**学不动**）。
          **必须有稀疏性把关。**

        ### 判据
        `不一致的串数 / 该动作的活跃串数 <= INCONSISTENT_MAX_FRAC`

        ⚠️ **缓存**：扫全部情境是 O(情境数) 的重活，每拍扫会白烧。
          按「该动作的账变了没」（`exp.total_of(action)`）来决定要不要重算 ——
          与 `meta.try_merge` 用的是同一个 O(1) 计数器。
        """
        if not self.inconsistent_on:
            return False
        n_now = exp.total_of(action)
        cached = self._inc_stats.get(action)
        if cached is None or self._inc_seen_at.get(action) != n_now:
            inc = tot = 0
            for (k, a) in exp.live_keys():
                if a != action or k == ALWAYS:
                    continue
                tot += 1
                if exp.inconsistent(k, action):
                    inc += 1
            cached = (inc, tot)
            self._inc_stats[action] = cached
            self._inc_seen_at[action] = n_now
        inc, tot = cached
        if tot <= 0:
            return False
        if inc / tot > exp_mod.INCONSISTENT_MAX_FRAC:
            return False                       # 太普遍 → 是噪声，不是条件
        # ★ S82：查**答案实际来自的那一层**（`view` 的 key），而不是精确情境。
        #   借来的答案（`key != state`）在精确情境下没有账，查它永远是 False ——
        #   上一轮探针就是这么把「不一致」漏成 15 拍的。
        if not exp.inconsistent(key or state, action):
            return False
        self.inconsistent_hits += 1
        return True

    def _downgrade_if_unstable(self, state: str, action: str, mean: float | None,
                               exp: Experience, actions: list) -> float | None:
        """★ S82：**赚但不稳 → 把结论降级成「待验证」**（`mean = 0`）。

        ### 为什么（上一轮实测的 M3 = FAIL）
        元认知的三条判据里，「校准」和「自知」都过了，唯独「自调」不过：
        低置信时**没有**去试。查下来不是没机制，是机制只接了一半：

            mean < 0  → 不一致才复活（S74）
            mean == 0 → 探索
            mean > 0  → **直接当结论用** ← 缺口

        可 `mean` 对**双峰**是假期望值（S71 证过 38/38）：
        看起来赚，可能是两簇抵消。这时把它当结论，等于**把不确定当确定**。

        ### 做法（不是新机制）
        用的还是同一个判据（`_sparse_inconsistent`，θ=0.25、稀疏性把关），
        同一个探索权重（`mean == 0` 那条路）——只是**不再只在亏的时候用**。
        把「赚但不稳」降级成 0 → 走已有探索分支 → 这一拍变成**自愿试的干净证据**。

        ⚠️ 只在**稀疏**不一致时触发（全局噪声不会让每个动作都降级）——
           这是 S73 第三条判据，原样沿用。
        """
        if mean is None or mean <= 0.0:
            return mean
        v = exp.view(state, action)
        key = v[2] if v else None
        if self._sparse_inconsistent(state, action, exp, actions, key):
            return 0.0
        return mean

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
        # ★ S83：**已经看清了就别再嗅** —— `嗅:危`/`嗅:安` 下 `sniff` 没有信息可拿，
        #   而它常常是唯一还有权重的动作（其余全被 dead 掉）→ 会被反复选中空转
        #   （实测：一个已揭示状态白嗅 90+ 次，`?` 里只嗅了 11 次）。
        # ★ S85：`(推)` 也要留住 sniff —— **推断是可以被推翻的**。
        #   这正是元认知和「自信胡说」的分界：
        #   一个只会推断的系统会一直用推断（它以为自己知道）；
        #   一个会元认知的系统，在推断这条路上亏过之后，会**回去看**。
        if ("嗅:?" not in state) and ("(推)" not in state):
            actions = [a for a in actions if a != "sniff"]
        # ★ S84：`嗅:-` = **不知道，但查不了了**（预算耗尽）。
        #   它和 `?` 一样是「条件未知」，只是连查的选项都没了 ——
        #   所以同样不许把混合均值当结论，但动作表里已经没有 `sniff`。
        unknown = ("嗅:?" in state) or ("嗅:-" in state)
        weights = []
        for a in actions:
            mean, _src = self.look(state, a, exp, meta, policy)
            # ★★ S83：**条件未知时，任何经验都是借来的，不能当结论。**
            #   `嗅:?` 是**所有未揭示词共享的键**，它的均值必然是「安全词 + 危险词」的混合，
            #   而这个均值会**吃掉条件**（实测：混合均值 87%，拆开是 95.6% / 31.9%）。
            #   所以这条键下一律按探索权重走 —— 包括 `sniff` 自己（4 选 1）。
            if unknown and self.unknown_equal_weight:
                weights.append(self.explore)
                continue
            # ★ S82：赚但不稳 → 降级成「待验证」（走下面的 mean == 0 探索分支）
            if self.downgrade_unstable:
                mean = self._downgrade_if_unstable(state, a, mean, exp, actions)
            if mean is None:
                # ★★ S83：**「不知道」的时候，查一次和赌一次同权**。
                #
                # 为什么必须这样（S83 实测钉死的）：
                #   `嗅:?` 下 grab 的平均命中 93.2%，看着「挺好」→ 它不查；
                #   可拆开是 **安全词 98.7% / 危险词 29.1%** —— 平均值把条件吃干净了。
                #   而 `sniff` 的权重原来只有 `explore`（0.3），永远输给 `base+mean`（≈2.5），
                #   于是通道建好了却一次不用（实测嗅率 0.1%）。
                #
                # 语义：**条件未知时，「先看清楚」不是退而求其次，是和「直接干」同级的选择。**
                #   只抬到 `base`（不是更高）—— 信息不便宜，也不比行动贵。
                if a == "sniff" and self.sniff_base_boost:
                    weights.append(self.base)
                else:
                    weights.append(self.explore)
            elif mean < 0.0:
                # ★ S25：**低置信时保留探索权** —— 若这个动作的「自愿试过的」（干净）
                #   与「全部证据」异号，说明这个"亏"很可能是**选择偏差**造成的
                #   （我避开它 → 还会去试的场合只剩"躲不掉的失败"）。
                #   那就不一票否决 —— 留一条试的路，否则**永远发现不了"原来还能这样做"**。
                # ★★ S74：**再加一条复活路** —— 「这个串下后果自相矛盾」。
                #   为什么：`mean` 对**双峰**是**假期望值**（落在两簇之间，S71 证的 38/38）：
                #       rich+stranger+果火#full  低簇 −7.50  高簇 +2.50  mean −0.22
                #   ↑ `mean` 说"亏"，但 **69% 的时候是 +2.50** → 一票否决**错了**。
                #   ⚠️ 但必须**稀疏**才复活（S73 的第三条判据）：全局噪声会让每个串
                #      都不一致（拍比例 95%）→ 一律复活 = **放弃学习**。
                if exp.doubtful(state, a) or self._sparse_inconsistent(state, a, exp, actions):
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
        # ★ S82：选中之后也要再降级一次 —— 否则 `explored` 仍按原始 mean>0 判，
        #   这一拍就不会被记成「自愿试的干净证据」（探针上一轮就漏在这里）。
        if self.downgrade_unstable:
            mean = self._downgrade_if_unstable(state, action, mean, exp, actions)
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
