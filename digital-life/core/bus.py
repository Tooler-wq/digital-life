# -*- coding: utf-8 -*-
"""事件总线 —— 模块之间零直接调用（公理：一切经总线）。

价值不在"解耦"这四个字，而在于三件具体的事：
    每个模块可独立替换、独立测试、独立观测。

S1 只有 world → being 一条通路，但形状先立住：
以后加器官、加事件工厂、加表达层，都不用改已有模块的构造签名。
"""

from __future__ import annotations

from typing import Callable


class Bus:
    def __init__(self, journal=None) -> None:
        self._subs: dict[str, list[Callable]] = {}
        self._journal = journal
        self.published = 0

    def subscribe(self, topic: str, fn: Callable) -> None:
        self._subs.setdefault(topic, []).append(fn)

    def publish(self, topic: str, msg) -> int:
        """按订阅顺序投递。返回投递数（0 表示没人听 —— 这不是错误，是事实）。"""
        n = 0
        for fn in list(self._subs.get(topic, ())):
            fn(topic, msg)
            n += 1
        self.published += 1
        if self._journal is not None:
            self._journal.append("bus", topic=topic, delivered=n)
        return n

    def topics(self) -> list[str]:
        return sorted(self._subs)
