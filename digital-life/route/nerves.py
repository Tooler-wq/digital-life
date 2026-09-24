# -*- coding: utf-8 -*-
"""通路账 —— 找哪个（它自己长）。

一张稀疏的权重表：`(情境, 动作) → 这一步赚了还是亏了`。
疼来了就改它，改完就完 —— 没有全局参数，没有梯度，没有回头路。

两层键（这是"打脸"能存在的原因）：

    (state, action)     条件化的通路  ——「在富足时抢」
    ("always", action)  无条件的通路  ——「抢就是好」

★ 两条边界，都是上一轮实测钉死的：

  1. **记账用动作净收益，不是余额变化。**
     余额有上下限，吃饱封顶、饿到底，变化量都被钳成 0，负证据就停止累积了。
     （口径的唯一出处是 `world.actions.net_of`。）

  2. **试过且不划算的通路彻底不再选。**
     留一线（比如 0.15 的底噪）会让它偶发尝到甜头、均值回升、自我强化 ——
     一票否决必须是刚性的。代价是"不再试探"，好处是学到的边界不再被丢掉。

⚠️ 还没做的（S2 的事，别在这里长）：把个案**归并**成元经验（1 替 N）。
   这里只记通路，不做抽象。
"""

from __future__ import annotations

from typing import NamedTuple

ALWAYS = "always"


class Choice(NamedTuple):
    action: str
    expected: float | None      # 这条通路的期望收益；None = 从没试过
    source: str                 # cond / always / explore


class Nerves:
    def __init__(self, explore: float = 0.6, dead: float = 0.0, base: float = 0.6) -> None:
        self.explore = explore      # 没试过的 → 给一个探索权重
        self.dead = dead            # 试过且不划算的 → 0（刚性否决）
        self.base = base            # 正收益的底数
        self._book: dict[tuple[str, str], dict] = {}
        self._picked: dict[tuple[str, str], int] = {}

    # -- 读 --------------------------------------------------------------
    def _stat(self, state: str, action: str) -> dict | None:
        return self._book.get((state, action))

    def expected(self, state: str, action: str) -> tuple[float | None, str]:
        """更具体的通路优先：条件化 > 无条件。返回 (期望收益, 来源)。"""
        st = self._stat(state, action)
        if st is not None and st["n"] > 0:
            return st["net"] / st["n"], "cond"
        st = self._stat(ALWAYS, action)
        if st is not None and st["n"] > 0:
            return st["net"] / st["n"], "always"
        return None, "explore"

    def dominates(self, state: str) -> str | None:
        """这个情境下它当下最常选什么（报告用，不参与决策）。"""
        rows = [(n, a) for (s, a), n in self._picked.items() if s == state]
        if not rows:
            return None
        return max(rows)[1]

    # -- 抉择 ------------------------------------------------------------
    def choose(self, state: str, rng, actions) -> Choice:
        actions = list(actions)
        weights = []
        for a in actions:
            mean, _src = self.expected(state, a)
            if mean is None:
                weights.append(self.explore)
            elif mean <= 0.0:
                weights.append(self.dead)
            else:
                weights.append(self.base + mean)
        action = rng.weighted(actions, weights)
        mean, src = self.expected(state, action)
        self._picked[(state, action)] = self._picked.get((state, action), 0) + 1
        return Choice(action=action, expected=mean, source=src)

    # -- 写（唯一的写入口，只追加统计）-----------------------------------
    def reinforce(self, state: str, action: str, net: float) -> None:
        """把这一步的后果记进通路账（条件化 + 无条件各记一笔）。"""
        for key in ((state, action), (ALWAYS, action)):
            st = self._book.setdefault(key, {"n": 0, "net": 0.0})
            st["n"] += 1
            st["net"] += net

    # -- 观测 ------------------------------------------------------------
    def snapshot(self) -> dict:
        out = {}
        for (state, action), st in sorted(self._book.items()):
            out[f"{state}/{action}"] = {
                "n": st["n"],
                "mean": round(st["net"] / st["n"], 3) if st["n"] else 0.0,
            }
        return out

    def __len__(self) -> int:
        return len(self._book)
