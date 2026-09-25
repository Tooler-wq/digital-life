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


class Choice(NamedTuple):
    action: str
    expected: float | None      # 这条路的期望收益；None = 从没走过
    source: str                 # meta / cond / always / explore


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
             meta: MetaLedger | None = None) -> tuple[float | None, str]:
        if meta is not None:
            got = meta.view(state, action)
            if got is not None:
                return got, "meta"
        v = exp.view(state, action)
        if v is not None:
            mean, _n, key = v
            if key == state:
                src = "cond"                    # 这个情境自己的经验
            elif key == ALWAYS:
                src = "always"                  # 跨所有情境的
            else:
                src = f"借:{key}"               # ★ 细的样本不够，退到粗的近亲那儿借的
            return mean, src
        # ★ S24 阶段一：**模式 C —— 抽象独立作答**。
        #   ⚠️ 位置是写死的：**只在下层（个案 / 阶梯 / 字层）全空之后**才问它
        #      （评审原话："模式 C 只在下层完全空白时触发"）。
        #      放到前面过一次 —— meta 总有值 → 字层被绕过 → 基线 80% 掉到 40%。
        if meta is not None:
            got = meta.view_abstract(state, action)
            if got is not None:
                return got, "abstract"
        return None, "explore"

    # -- 抉择 ------------------------------------------------------------
    def choose(self, state: str, exp: Experience, meta: MetaLedger | None, rng,
               pool=None) -> Choice:
        """从一个池里挑一步。`pool` 默认是生存动作 —— 「说」也只是一种池。"""
        actions = list(pool if pool is not None else ACTIONS)
        weights = []
        for a in actions:
            mean, _src = self.look(state, a, exp, meta)
            if mean is None:
                weights.append(self.explore)
            elif mean < 0.0:
                weights.append(self.dead)      # 明确亏 → 一票否决（刚性）
            elif mean == 0.0:
                # ★ “不好不坏”≠“被否决”：一半对一半错的路**还值得再试**。
                #   跟它并列的若全是明确亏的，它就必须能胜出。
                weights.append(self.explore)
            else:
                weights.append(self.base + mean)
        action = rng.weighted(actions, weights)
        mean, src = self.look(state, action, exp, meta)
        row = self._picked.get(state)
        if row is None:
            row = self._picked[state] = {}
        row[action] = row.get(action, 0) + 1
        return Choice(action=action, expected=mean, source=src)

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
