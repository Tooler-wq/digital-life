# -*- coding: utf-8 -*-
"""驱力 —— 内生，会动，会饿。

总纲 §5.4 ①：**疼的来源是环境给的，不是我们写的目标函数。**
所以这里只有两件事：

    时间推着它漂（内生漂移，带不确定）
    后果改变它（吃到就涨，亏了就掉）

没有任何"目标"、没有"应该达到多少" —— 那样就变成外部 loss 了。

★ 漂移的不稳度 `noise` 是"生命内核熵"：同 seed 两次跑一样，
  seed=None 两次跑不一样。它决定"什么时候动"，不决定"动什么"。
"""

from __future__ import annotations


from core.tuning import DRIVE_HI, DRIVE_LEVEL, DRIVE_LO, DRIVE_NOISE


class Drive:
    def __init__(self, level: float = DRIVE_LEVEL, lo: float = DRIVE_LO,
                 hi: float = DRIVE_HI, noise: float = DRIVE_NOISE, rng=None) -> None:
        if not 0.0 <= level <= hi:
            raise ValueError("出生时的驱力水平必须落在 [0, hi]")
        if lo <= 0.0 or hi <= lo:
            raise ValueError("必须 0 < lo < hi，否则没有'越界'这回事")
        self.level = level
        self.lo = lo
        self.hi = hi
        self.noise = noise
        self.rng = rng

    def step(self) -> None:
        """一拍的内生漂移。活着本身就在消耗，不需要理由。"""
        drift = self.rng.gauss(0.0, self.noise) if (self.rng and self.noise > 0.0) else 0.0
        self.level = min(self.hi, max(0.0, self.level + drift))

    def feed(self, net: float) -> None:
        """后果改变驱力。净收益为正就涨，为负就掉 —— 就这么多。"""
        self.level = min(self.hi, max(0.0, self.level + net))

    @property
    def deficit(self) -> float:
        """越界程度（疼的原料）。它不是"目标差距"，是"已经越过了多少"。"""
        return max(0.0, self.lo - self.level)

    def snapshot(self) -> dict:
        return {"level": round(self.level, 2), "deficit": round(self.deficit, 2)}
