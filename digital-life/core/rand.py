# -*- coding: utf-8 -*-
"""熵源 —— 内生不确定性的唯一来源。

为什么要单独一个模块：**可复现性只能靠"全系统只有这一处掷骰子"来保证。**
别处一旦偷偷 import random，同 seed 逐字复现立刻失效 —— 而且失效得很安静
（数字看着都对，只是两次跑不一样）。

    seed=None → 系统熵（两次跑不一样，这是"真熵"）
    seed=X    → 逐字可复现（做对照实验时用）

`child(tag)` 派生独立子熵流：子流用了几个随机数，不会扰动父流的序列。
这条很重要 —— 否则"给某个部件多加一次抽签"就会改掉整条轨迹，
对照实验里唯一的变量就守不住了。
"""

from __future__ import annotations

import random
import zlib
from bisect import bisect


class Rand:
    """确定性可复现的随机源（seed=None 时退化为系统熵）。"""

    def __init__(self, seed: int | None = None):
        self.seed = seed
        self._r = random.Random(seed)
        self.draws = 0          # 抽签次数（观测用：同 seed 两次跑应相等）

    # -- 基本抽签（全系统只有这几条出路）----------------------------------
    def random(self) -> float:
        self.draws += 1
        return self._r.random()

    def uniform(self, a: float, b: float) -> float:
        self.draws += 1
        return self._r.uniform(a, b)

    def gauss(self, mu: float = 0.0, sd: float = 1.0) -> float:
        self.draws += 1
        return self._r.gauss(mu, sd)

    def choice(self, seq):
        items = list(seq)
        if not items:
            raise ValueError("choice() 收到空序列")
        self.draws += 1
        return self._r.choice(items)

    def index(self, n: int) -> int:
        """均匀取一个 `[0, n)` 的下标。

        ★ S15：与 `choice(range(n))` **是同一个随机消耗**（都走 `_randbelow(n)`），
          但不必先把 `range` 物化成一张 list —— 词空间上万个词时，这就是纯开销。
        """
        if n <= 0:
            raise ValueError("index() 的 n 必须为正")
        self.draws += 1
        return self._r.randrange(n)

    def weighted(self, items, weights):
        """按权重择一。权重全为 0（全被否决）时退化为均匀 —— 不得已，但要如实。

        ★ 性能（S15）：手写轮盘，与 `random.choices(..., k=1)` **逐位等价** ——
          同一个 `random()` 调用、同一个 `bisect_right`、同一个累加顺序，
          所以随机序列与 `draws` 计数一字不变；省掉的只是通用实现里
          为 k>1 准备的那一套（巨量跑时是纯开销）。
        ⚠️ 这里只许「等价替换」：改语义就会改掉轨迹 —— 改完必须逐字对比跑一遍。
        """
        items = list(items)
        cum: list[float] = []
        total = 0.0
        for w in weights:
            total += max(0.0, w)
            cum.append(total)
        if total <= 0.0:
            return self.choice(items)
        self.draws += 1
        # ⚠️ 必须与 `random.choices` 逐字一样：**乘 total**，且用同一个 bisect_right
        return items[bisect(cum, self._r.random() * total, 0, len(cum) - 1)]

    # -- 派生 ------------------------------------------------------------
    def child(self, tag: str) -> "Rand":
        """派生一个独立子熵流。

        ★ 用 crc32 而不是内置 hash()：hash() 对 str 默认加随机盐，
          跨进程不一致 —— 同 seed 逐字复现会当场失效。
        """
        if self.seed is None:
            return Rand(None)
        seed = zlib.crc32(f"{self.seed}:{tag}".encode("utf-8"))
        return Rand(seed)

    def snapshot(self) -> dict:
        return {"seed": self.seed, "draws": self.draws}
