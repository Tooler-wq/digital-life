# -*- coding: utf-8 -*-
"""疼 —— 规则 A 的「不可逆后果」信号。不改参数，只改通路。

总纲 §5.4 的完整定义，落成四件事：

    分级   急疼（快路径，改反射）/ 慢疼（慢路径，改策略）—— 两者都要
    边界   上有顶（防 PTSD 崩溃）、下有底（防破罐破摔）
    控制律 **改了消退 / 没改持续 / 改错加剧**
    归因   归因精度决定进化精度（在 `being/attribution.py`）

★★ 最关键的一句（§5.4 结尾）：

    疼 = 对「过程（**改没改**）」的评价，**不是**对「结果（撞坑）」的评价。

    所以疼分两块：

        结果疼 base    —— 环境给的：你现在越界了多少（饿不饿）
        过程疼 grudge  —— **你自己攒的**：你在这个坑上待了多久

    「改了就不疼、不改就一直疼」是**过程疼**在管：
        又栽在同一个坑  → grudge 涨（没改 → 疼持续，越拖越疼）
        换了路          → grudge 乘性消退（改了 → 疼退）
        换到更糟的地方  → base 立刻上去（改错 → 疼加剧）

    ⚠️ 只有 base 的疼是"撞坑就疼"——那只说明"你疼了"，不说明"你改没改"。
       少了 grudge，个体饿的时候疼、吃饱就不疼，于是**它吃饱了就没有动力改**。
       这正是"止疼药式"的机制错误。

★★ 它**不写死任何目标函数** —— 疼的强度完全来自越界与赖着不走，
   是法则运行的产物。这是"自主"的来源：难受是它自己的内生状态，
   改是它自己的意愿，不是被外部拽着走。
"""

from __future__ import annotations

from core.tuning import (ACUTE_RATE, CHRONIC_AFTER, GRUDGE_CAP, GRUDGE_UP,
                         PAIN_CEILING, PAIN_FLOOR, RELIEF)
from dataclasses import dataclass


@dataclass(frozen=True)
class PainSignal:
    level: float        # 当下疼的强度（base + grudge，钳在 [floor, ceiling]）
    base: float         # 结果疼：环境给的（越界程度）
    grudge: float       # 过程疼：你在这个坑上待了多久
    crossing: float     # 本拍新增的越界量（"突然下坠"有多少）
    acute: bool         # 急疼：这一拍掉得太快
    chronic: bool       # 慢疼：已经赖在同一个坑里太久了


class Pain:
    def __init__(self, ceiling: float = PAIN_CEILING, floor: float = PAIN_FLOOR,
                 acute_rate: float = ACUTE_RATE, chronic_after: int = CHRONIC_AFTER,
                 grudge_up: float = GRUDGE_UP, grudge_cap: float = GRUDGE_CAP,
                 relief: float = RELIEF) -> None:
        if ceiling <= floor:
            raise ValueError("ceiling 必须大于 floor")
        self.ceiling = ceiling
        self.floor = floor
        self.acute_rate = acute_rate
        self.chronic_after = chronic_after
        self.grudge_up = grudge_up        # 又栽同一个坑，过程疼涨多少
        self.grudge_cap = grudge_cap      # 过程疼的上顶（防 PTSD）
        self.relief = relief              # 改了之后乘性消退的比例

        self._grudge = 0.0
        self._clung = 0                   # 在同一个坑上连续待了几拍
        self._prev_base = 0.0
        self.total = 0.0
        self.acute_count = 0
        self.chronic_count = 0

    def sense(self, drive, *, in_pit: bool = False, switched: bool = False) -> PainSignal:
        """一拍的感觉。

        `in_pit`   这一步又栽在同一个坑里（同一动作之前也亏过）—— 判据见 `being/self.py`
        `switched` 这一步换了路（动作与上一拍不同）
        """
        # -- 结果疼：环境给的（越高越难受，有顶有底）
        base = min(self.ceiling, max(self.floor, drive.deficit))

        # -- 过程疼：**你改没改**
        if in_pit:
            self._grudge = min(self.grudge_cap, self._grudge + self.grudge_up)
            self._clung += 1
        elif switched:
            self._grudge = max(0.0, self._grudge * self.relief)   # 改了 → 消退
            if self._grudge < 0.05:
                self._grudge = 0.0        # 疼退了就是退了（不让它永远吊着一丝）
            self._clung = 0

        crossing = max(0.0, base - self._prev_base)
        self._prev_base = base

        level = min(self.ceiling, max(self.floor, base + self._grudge))
        acute = crossing >= self.acute_rate
        chronic = self._clung >= self.chronic_after
        if acute:
            self.acute_count += 1
        if chronic:
            self.chronic_count += 1
        self.total += level
        return PainSignal(level=level, base=base, grudge=self._grudge,
                          crossing=crossing, acute=acute, chronic=chronic)

    # -- 外部后果（给答错 / 被骗这类事用）-------------------------------
    def blame(self, amount: float = 2.0) -> None:
        """把外部后果直接记在**过程疼**上。

        用它的地方要自己承担语义：它不是“饿”，是“**我搞错了**”。
        与“改了消退”相容 —— 下一步只要换了路（`switched`），它就会按 relief 消退。
        """
        self._grudge = min(self.grudge_cap, self._grudge + amount)

    def relieve(self) -> None:
        """走对了：过程疼消退（与 switched 同一条路）。"""
        self._grudge = max(0.0, self._grudge * self.relief)
        if self._grudge < 0.05:
            self._grudge = 0.0

    # -- 观测 ------------------------------------------------------------
    @property
    def grudge(self) -> float:
        return self._grudge

    @property
    def streak(self) -> int:
        return self._clung

    def snapshot(self) -> dict:
        return {"total": round(self.total, 1), "grudge": round(self._grudge, 2),
                "clung": self._clung, "acute": self.acute_count, "chronic": self.chronic_count}
