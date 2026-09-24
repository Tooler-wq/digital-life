"""L2 记忆 —— 情景记忆 + 活力衰减。（规格 §5）

四类记忆的落点：
  工作记忆   core/bus.py 的 ring buffer（drop-oldest）
  情景记忆   本文件 EpisodicMemory
  语义记忆   本文件 SemanticMemory（从情景中归纳，占位实现）
  程序记忆   layers/l1_reflex.py 的权重表 —— 程序记忆就是 L1 本身

写入强度受情绪场调制：负效价时记得更牢（规格 §9.2）。
活力 vitality 随时间衰减，跌到阈值以下被遗忘 —— 遗忘是特征不是 bug。
"""
from __future__ import annotations

import time


class EpisodicMemory:
    def __init__(self, capacity: int = 500, decay: float = 0.9930,
                 floor: float = 0.15):
        self.items: list[dict] = []
        self.capacity = capacity
        self.decay_rate = decay
        self.floor = floor
        self.forgotten = 0

    def step(self) -> None:
        """每 tick 衰减一次活力，清掉低于阈值的。"""
        for it in self.items:
            it["vitality"] *= self.decay_rate

        before = len(self.items)
        self.items = [i for i in self.items if i["vitality"] > self.floor]
        self.forgotten += before - len(self.items)

        if len(self.items) > self.capacity:
            self.items.sort(key=lambda i: -i["vitality"])
            self.forgotten += len(self.items) - self.capacity
            self.items = self.items[:self.capacity]

    def write(self, quad: dict, strength: float = 1.0) -> dict:
        """写一条情景。strength 来自情绪场的 memory_write_strength()。"""
        quad = dict(quad)
        quad.setdefault("ts", time.time())
        quad["vitality"] = min(2.0, strength)
        self.items.append(quad)
        return quad

    def recall(self, k: int = 3, kind: str | None = None) -> list[dict]:
        pool = self.items if kind is None else [i for i in self.items
                                                if i.get("kind") == kind]
        return sorted(pool, key=lambda i: -i["vitality"])[:k]

    def replay(self, k: int = 8) -> list[dict]:
        """睡眠回放：优先采样 |valence_delta| 大的 —— 重要经历多回放。"""
        pool = sorted(self.items,
                      key=lambda i: -abs(i.get("valence_delta", 0.0))
                      * i.get("vitality", 0.0))
        return pool[:k]

    def stats(self) -> dict:
        avg = (sum(i["vitality"] for i in self.items) / len(self.items)
               if self.items else 0.0)
        return {"episodes": len(self.items),
                "avg_vitality": round(avg, 3),
                "forgotten": self.forgotten}


class SemanticMemory:
    """语义记忆占位：从重复出现的情景里归纳出"事实"。"""

    def __init__(self, min_support: int = 3):
        self.facts: dict[str, dict] = {}
        self.min_support = min_support

    def observe(self, key: str, value: str) -> None:
        f = self.facts.setdefault(key, {"value": value, "support": 0})
        if f["value"] == value:
            f["support"] += 1

    def induced(self) -> list[str]:
        return [f"{k}={v['value']}(×{v['support']})"
                for k, v in self.facts.items()
                if v["support"] >= self.min_support]

    def stats(self) -> dict:
        return {"facts": len(self.facts),
                "induced": len(self.induced())}
