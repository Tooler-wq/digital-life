"""10 Hz tick 驱动，带漂移补偿与超时计数。

两个模式：
  realtime=False  尽快推进（用于演示 / 测试，45 秒模拟时间瞬间跑完）
  realtime=True   按真实节奏 sleep（用于长期运行）
"""
from __future__ import annotations

import time


class Clock:
    def __init__(self, hz: float = 10.0, realtime: bool = False):
        self.hz = hz
        self.dt = 1.0 / hz
        self.realtime = realtime

        self.tick = 0
        self.t0 = time.perf_counter()
        self.next_t = self.t0
        self.late_ticks = 0
        self.max_lag = 0.0

    def advance(self) -> None:
        if not self.realtime:
            self.tick += 1
            return

        self.next_t += self.dt
        now = time.perf_counter()
        lag = now - self.next_t
        if lag > 0:
            # 落后了就重新对齐，不做补偿性追赶 —— 与总线的 drop-oldest 同源
            self.late_ticks += 1
            self.max_lag = max(self.max_lag, lag)
            self.next_t = now
        else:
            time.sleep(-lag)
        self.tick += 1

    # ---------- 观测 ----------
    @property
    def t(self) -> float:
        """模拟时间（秒）。"""
        return self.tick / self.hz

    def stats(self) -> dict:
        return {
            "tick": self.tick,
            "sim_seconds": round(self.t, 1),
            "late_ticks": self.late_ticks,
            "max_lag_ms": round(self.max_lag * 1000, 2),
        }
