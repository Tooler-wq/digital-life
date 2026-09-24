"""消息总线 —— JSON 信封 + trace_id + drop-oldest 背压 + JSONL 日志。

背压策略（规格 §7.5）：满了就丢最旧的，绝不排队补偿。
排队会让一次卡顿变成永久落后；丢弃只损失一帧感知。
"""
from __future__ import annotations

import json
from collections import deque
from typing import Callable

from .protocol import Msg, validate


class Bus:
    def __init__(self, capacity: int = 512, log_path: str | None = None,
                 validate_msgs: bool = True):
        self.q: deque[Msg] = deque()
        self.capacity = capacity
        self.validate_msgs = validate_msgs
        self.subs: dict[str, list[Callable[[Msg], None]]] = {}

        self.published = 0
        self.dropped = 0
        self.by_type: dict[str, int] = {}

        self.log_fp = open(log_path, "a", encoding="utf-8") if log_path else None

    # ---------- 发布 / 分发 ----------
    def publish(self, m: Msg) -> None:
        if self.validate_msgs:
            validate(m)

        if len(self.q) >= self.capacity:
            self.q.popleft()
            self.dropped += 1

        self.q.append(m)
        self.published += 1
        self.by_type[m.type] = self.by_type.get(m.type, 0) + 1

        if self.log_fp:
            self.log_fp.write(m.to_json() + "\n")

    def subscribe(self, type_: str | None, fn: Callable[[Msg], None]) -> None:
        self.subs.setdefault(type_ or "*", []).append(fn)

    def drain(self) -> list[Msg]:
        out = list(self.q)
        self.q.clear()
        return out

    def dispatch(self, m: Msg) -> None:
        for fn in self.subs.get(m.type, []):
            fn(m)
        for fn in self.subs.get("*", []):
            fn(m)

    def pump(self) -> int:
        """排空并分发。返回处理条数。"""
        msgs = self.drain()
        for m in msgs:
            self.dispatch(m)
        return len(msgs)

    # ---------- 观测 ----------
    def stats(self) -> dict:
        return {
            "published": self.published,
            "dropped": self.dropped,
            "pending": len(self.q),
            "types": dict(sorted(self.by_type.items())),
        }

    def close(self) -> None:
        if self.log_fp:
            self.log_fp.flush()
            self.log_fp.close()
            self.log_fp = None
