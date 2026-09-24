"""情绪场 —— 带惯性的慢变量，全局调制认知层参数。（规格 §9.2）

关键区别：情绪不是"被记录的数据"，是"拧旋钮的手"。
同一句话在高唤醒 vs 低唤醒下会得到完全不同的反应 —— 这是性格与状态的共同来源。

惯性公式： v(t+1) = λ·v(t) + (1−λ)·v_instant
λ=0.95 在 10 Hz 下时间常数约 2 秒，这就是"心情"。
"""
from __future__ import annotations

import random


class AffectField:
    def __init__(self, lam: float = 0.95, tick_hz: float = 10.0,
                 valence: float = 0.0, arousal: float = 0.30,
                 seed: int | None = None, noise: float = 0.0):
        self.lam = lam                 # 惯性系数
        self.hz = tick_hz
        self.valence = valence         # −1 痛苦 .. +1 愉悦
        self.arousal = arousal         # 0 平静 .. 1 激动
        self.peak_valence = 0.0
        self.trough_valence = 0.0
        # ★ 真熵源：内生抖动。noise=0 时退化为原来的确定性惯性（向后兼容）。
        #   同一句话两次引发的情绪轨迹不再逐字相同 —— 这是"人味"最直观处。
        self.noise = noise
        self._rng = random.Random(seed)

    def step(self, instant_valence: float = 0.0,
             instant_arousal: float | None = None) -> None:
        # 即时输入叠一个内生抖动：均值 0、幅度 noise。noise=0 则原样。
        v_in = instant_valence
        a_in = instant_arousal
        if self.noise > 0:
            v_in = instant_valence + self._rng.gauss(0.0, self.noise)
            if instant_arousal is not None:
                a_in = instant_arousal + self._rng.gauss(0.0, self.noise)
        self.valence = self.lam * self.valence + (1 - self.lam) * v_in
        if a_in is not None:
            self.arousal = self.lam * self.arousal + (1 - self.lam) * a_in
        self.peak_valence = max(self.peak_valence, self.valence)
        self.trough_valence = min(self.trough_valence, self.valence)

    # ---------- 调制输出：全是旋钮，不是数据 ----------
    def theta_reflex(self, base: float = 0.75) -> float:
        """高唤醒 → 反射阈值下降 → 更冲动、更抢话。"""
        return round(base - 0.30 * self.arousal * (1.0 - max(0.0, self.valence)), 3)

    def memory_write_strength(self) -> float:
        """负效价 → 记得更牢（痛苦记忆的重要性加权）。"""
        return round(1.0 + 0.80 * max(0.0, -self.valence), 3)

    def conflict_weight(self, base: float = 0.25) -> float:
        """持续负效价 → 更容易陷入反复思考。"""
        return round(base + 0.30 * max(0.0, -self.valence), 3)

    def extinction_rate(self, gamma: float = 0.99995) -> float:
        """高效价 → 好习惯更难消退。"""
        return gamma ** (1.0 - 0.5 * max(0.0, self.valence))

    def style_hint(self) -> str:
        if self.valence < -0.30:
            return "短促、低沉"
        if self.valence > 0.30 and self.arousal > 0.60:
            return "活跃、热情"
        return "平稳"

    def label(self) -> str:
        if self.valence < -0.25 and self.arousal > 0.55:
            return "烦躁"
        if self.valence < -0.25:
            return "低落"
        if self.valence > 0.25 and self.arousal > 0.55:
            return "兴奋"
        if self.valence > 0.25:
            return "舒适"
        return "平静"

    # ---------- 观测 ----------
    def snapshot(self) -> dict:
        return {"valence": round(self.valence, 3),
                "arousal": round(self.arousal, 3),
                "label": self.label()}
