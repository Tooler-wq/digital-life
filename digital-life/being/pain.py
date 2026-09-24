# -*- coding: utf-8 -*-
"""疼 —— 规则 A 的「不可逆后果」信号。不改参数，只改通路。

总纲 §5.4 的完整定义，落成三件事：

    分级   急疼（快路径，改反射）/ 慢疼（慢路径，改策略）—— 两者都要
    边界   上有顶（防 PTSD 崩溃）、下有底（防破罐破摔）
    控制律 改了消退 / 没改持续 / 改错加剧

★★ 它**不写死任何目标函数** —— 疼的强度完全来自"越界了多少"，
   是法则运行的产物。这是"自主"的来源：
   难受是它自己的内生状态，改是它自己的意愿，不是被外部拽着走。

「改了消退」怎么实现：越界归零时，持续计数清零 —— 疼就不再累积。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PainSignal:
    level: float        # 当下疼的强度（已钳在 [floor, ceiling]）
    crossing: float     # 本拍新增的越界量（"突然下坠"有多少）
    acute: bool         # 急疼：这一拍掉得太快
    chronic: bool       # 慢疼：已经连续越界太久了


class Pain:
    def __init__(self, ceiling: float = 30.0, floor: float = 0.0,
                 acute_rate: float = 3.0, chronic_after: int = 8) -> None:
        if ceiling <= floor:
            raise ValueError("ceiling 必须大于 floor")
        self.ceiling = ceiling
        self.floor = floor
        self.acute_rate = acute_rate
        self.chronic_after = chronic_after
        self._prev = 0.0
        self._streak = 0        # 连续越界的拍数（"没改"的度量）
        self.total = 0.0
        self.acute_count = 0
        self.chronic_count = 0

    def sense(self, drive) -> PainSignal:
        raw = drive.deficit
        level = min(self.ceiling, max(self.floor, raw))     # 有顶有底
        crossing = max(0.0, level - self._prev)
        self._prev = level

        if level > 0.0:
            self._streak += 1
        else:
            self._streak = 0            # 改了 → 消退（疼不再累积）

        acute = crossing >= self.acute_rate
        chronic = self._streak >= self.chronic_after
        if acute:
            self.acute_count += 1
        if chronic:
            self.chronic_count += 1

        self.total += level
        return PainSignal(level=level, crossing=crossing, acute=acute, chronic=chronic)

    def snapshot(self) -> dict:
        return {"total": round(self.total, 1), "streak": self._streak,
                "acute": self.acute_count, "chronic": self.chronic_count}
