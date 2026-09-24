# -*- coding: utf-8 -*-
"""器官 —— **可拔的能力**。拔掉任何一个，个体照样活着，只是那一类问题答不了。

总纲公理 7：**能力可外挂，生命性不可外购。**

★ 器官与它自己长出来的东西，界限要清楚：

    器官（可以拔）    算得快、查得准 —— 但它说的**不算数**，要过锚
    账本（长出来的）  找哪个器官、信不信它 —— 这些**只有活过才知道**

★ 器官只做两件事：
    ① **只许查得到，不许想得出来**（纯查表 / 纯代入）
    ② **自报**能力与可靠性 —— 注意是"自称"，不是保证（嘴也自称挺有把握）

⚠️ 器官**不许碰内核状态**：它给说法，不给决定。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Organ:
    name: str
    kinds: tuple[str, ...]              # 它接哪类问题
    says_reliable: bool                 # 它**自称**可靠（不是真可靠）
    cost: float                         # 用它的代价
    fn: Callable[[dict], dict]          # 问题 → 说法 {"value":…, "why":…}
    calls: int = 0
    note: str = ""

    def fits(self, kind: str) -> bool:
        return kind in self.kinds

    def claim(self, q: dict) -> dict:
        self.calls += 1
        return self.fn(q)


@dataclass
class Toolbox:
    """身上挂着的家伙。**装上才存在，拔掉就没了** —— 但身体照样活着。"""
    organs: list[Organ] = field(default_factory=list)

    def attach(self, organ: Organ) -> None:
        self.organs.append(organ)

    def detach(self, name: str) -> Organ | None:
        for i, o in enumerate(self.organs):
            if o.name == name:
                return self.organs.pop(i)
        return None

    def get(self, name: str) -> Organ | None:
        return next((o for o in self.organs if o.name == name), None)

    def names(self) -> list[str]:
        return [o.name for o in self.organs]

    def fit_names(self, kind: str) -> list[str]:
        return [o.name for o in self.organs if o.fits(kind)]

    def snapshot(self) -> dict:
        return {o.name: {"kinds": list(o.kinds), "calls": o.calls,
                         "claims_reliable": o.says_reliable} for o in self.organs}
