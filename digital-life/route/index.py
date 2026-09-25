# -*- coding: utf-8 -*-
"""检索引擎 —— 写死的"怎么找"（总纲 §5.3）。

    「怎么找」（检索引擎）→ **你写死**      ← 本文件
    「找哪个」（刺激→反应的映射）→ 它自己长  （ledger + reflex）

它对着总纲 §5.2 的两个坑：

    坑一「规则每次从头跑」→ **增量更新**：账变了才重建索引，不是每拍重建
    坑二「规则多了越来越慢」→ **索引 + 分派**：按情境跳转，
        与当前情境无关的通路**不进候选集**（没触发的规则零成本）

★★ 它**不改变任何决策结果** —— 只改变"查找成本"和"候选怎么组织"。
   "该选哪个"是 `route/nerves.py` 的事。这条边界必须守住，
   否则它就从"神经系统硬件"变成了"又一个决策者"（旧架构的病）。

⚠️ 它不含任何"学"的成分。它只会照表跳转。
"""

from __future__ import annotations

from typing import NamedTuple

from ledger import Experience
from route.reflex import ReflexArc


class Lookup(NamedTuple):
    direct: str | None                  # 已凝固的反射动作（O(1) 直取）
    candidates: tuple[str, ...]         # 这个情境下有历史的动作（慢路径的比较范围）
    bypassed: int                       # 被索引挡掉的外情境通路数（"零成本"的度量）


class Index:
    def __init__(self) -> None:
        self._sig: tuple | None = None
        self._by_state: dict[str, set[str]] = {}
        self.rebuilds = 0                   # 重建了几次（增量更新的度量）

    def _refresh(self, exp: Experience, arc: ReflexArc) -> None:
        """只在账真的变了时更新（坑一：别每拍从头跑）。

        ★ S15：`by_state` 现在由账本**增量维护**（`Experience.by_state()`），
          这里不再每拍重算一遍 O(全账) 的映射 —— 长跑里"账每拍都在变"，
          原来那句 `for ... in exp.live_items()` 就是**越跑越慢**的来源之一
          （百万拍实测：它占掉 7%）。
          映射内容与原来那条重建路径**逐字相同**，只是不再重算。
        """
        sig = (exp.live_count, exp.archived_count, arc.count)
        if sig == self._sig:
            return
        self._by_state = exp.by_state()
        self._sig = sig
        self.rebuilds += 1

    def lookup(self, state: str, exp: Experience, arc: ReflexArc) -> Lookup:
        self._refresh(exp, arc)

        ref = arc.fire(state)
        if ref is not None:
            # 反射命中：这条路已经熟了，不必再比较 —— 其余通路全部被挡掉
            return Lookup(direct=ref.action, candidates=(),
                          bypassed=max(0, exp.live_count - 1))

        mine = tuple(sorted(self._by_state.get(state, ())))
        return Lookup(direct=None, candidates=mine,
                      bypassed=max(0, exp.live_count - len(mine)))

    def snapshot(self) -> dict:
        return {
            "states": {s: sorted(a) for s, a in sorted(self._by_state.items())},
            "rebuilds": self.rebuilds,
        }
