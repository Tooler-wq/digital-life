# -*- coding: utf-8 -*-
"""节拍器 —— 快慢双路径的分频器（总纲 §5.4 ②）。

    急疼：每拍都在看（快路径，改反射，延迟预算 < 10ms）
    慢疼：隔若干拍才回头想（慢路径，改策略，不赶时间）

★ 这里只管"什么时候该动"，不管"动了之后干什么"。
"""

from __future__ import annotations

from core.tuning import SLOW_EVERY
from dataclasses import dataclass


@dataclass(frozen=True)
class Tick:
    t: int
    slow: bool          # 本拍是否到了慢路径（回头想）的节拍


class Clock:
    def __init__(self, slow_every: int = SLOW_EVERY):
        if slow_every < 1:
            raise ValueError("slow_every 至少为 1")
        self.slow_every = slow_every
        self.t = 0

    def tick(self) -> Tick:
        """推进一拍。第 0 拍不算慢路径 —— 还没活过，没什么可回头想的。"""
        tick = Tick(t=self.t, slow=(self.t > 0 and self.t % self.slow_every == 0))
        self.t += 1
        return tick
