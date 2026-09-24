"""驱力场 —— 自发行为的唯一来源。（规格 §9.1）

机制朴素得出人意料：
  每个驱力变量有舒适区间 [lo, hi]，无输入时按自己的 drift 单调漂移。
  越界即产生痛感 pain_i = max(0, lo - v) + max(0, v - hi)。
  total_pain 驱动行动；行动成功则 satisfy() 把变量拉回舒适区。

铁律：drift 必须是内生的时间常数，绝不能由外部设置。
一旦驱力可被外部注入，系统立刻退化成"带情绪面板的应答机"。
"""
from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass
class Drive:
    name: str
    value: float          # 当前值 0..1
    lo: float             # 舒适区下界
    hi: float             # 舒适区上界
    drift: float          # 每秒漂移量（内生的！）
    weight: float = 1.0   # 痛感权重 —— 决定系统"在乎"什么
    noise: float = 0.0    # ★ 漂移噪声幅度（内生！不是外部 seed）——
                          #   每个驱力"漂得多不稳"，决定它多像活物。
                          #   0 = 死板地匀速漂（复读机）；>0 = 漂移带抖。

    def pain(self) -> float:
        return (max(0.0, self.lo - self.value)
                + max(0.0, self.value - self.hi))

    def in_comfort(self) -> bool:
        return self.lo <= self.value <= self.hi

    def deviation(self) -> float:
        """带符号的偏离度，供绘图用。"""
        if self.value < self.lo:
            return self.value - self.lo
        if self.value > self.hi:
            return self.value - self.hi
        return 0.0


class DriveField:
    def __init__(self, drives: list[Drive], tick_hz: float = 10.0,
                 seed: int | None = None):
        self.drives: dict[str, Drive] = {d.name: d for d in drives}
        self.hz = tick_hz
        self.pain_events = 0          # 痛感越界次数
        self._was_in_pain = False
        # ★ 真熵源：随机源。seed=None → 用系统熵（每跑必分歧）；
        #   显式传 seed → 该次运行可复现（CI / 调试用）。
        #   噪声幅度由每个 Drive.noise 决定，不是由 seed 决定 ——
        #   seed 只决定"这一世怎么抖"，不决定"抖多大"。
        self._rng = random.Random(seed)

    # ---------- 每个 tick 必须调用 ----------
    def step(self) -> float:
        for d in self.drives.values():
            # 标称漂移 + 内生高斯噪声（均值为 0，幅度=该驱力的 noise）。
            # noise=0 时退化为原来的确定漂移 —— 向后兼容。
            jitter = 0.0
            if d.noise > 0:
                jitter = self._rng.gauss(0.0, d.noise)
            d.value = min(1.0, max(0.0, d.value + (d.drift + jitter) / self.hz))

        p = self.pain()
        if p > 0 and not self._was_in_pain:
            self.pain_events += 1
        self._was_in_pain = p > 0
        return p

    # ---------- 痛感 ----------
    def pain(self) -> float:
        return sum(d.weight * d.pain() for d in self.drives.values())

    def dominant(self) -> tuple[str, float]:
        """痛感最强的驱力 —— 决定自发行为的方向。"""
        best, best_p = "", 0.0
        for d in self.drives.values():
            p = d.weight * d.pain()
            if p > best_p:
                best, best_p = d.name, p
        return best, best_p

    # ---------- 行动结果反馈 ----------
    def satisfy(self, name: str, amount: float = 0.6) -> None:
        """一次成功行动把该驱力往舒适区中心拉。"""
        d = self.drives.get(name)
        if not d:
            return
        target = (d.lo + d.hi) / 2.0
        d.value += (target - d.value) * amount

    def nudge(self, name: str, delta: float) -> None:
        d = self.drives.get(name)
        if d:
            d.value = min(1.0, max(0.0, d.value + delta))

    # ---------- 观测 ----------
    def snapshot(self) -> dict:
        return {n: round(d.value, 3) for n, d in self.drives.items()}

    def report(self, t: float) -> dict:
        return {
            "t": round(t, 1),
            "drives": self.snapshot(),
            "pain": round(self.pain(), 3),
            "dominant": self.dominant()[0],
        }
