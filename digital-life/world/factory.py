# -*- coding: utf-8 -*-
"""事件工厂 —— 造事件的地方。

总纲 §7：**GPU 是送题的，不是答题的。**
    事件只作"刺激"投喂，绝不可替个体做决定、参与账本 ——
    否则个体退化成"大模型的提线木偶"。

CPU 版（本文件）：由法则涌现 —— 相位迁移、情境迁移、环境噪声。
GPU 版（后接）：批量采样，接口同形 —— 换实现不换形状。

★ 它读世界，但从不写世界。
"""

from __future__ import annotations

from .event import Event
from .weather import hint_of

# 环境噪声：不为改变法则，只为让生活不空转（总纲：不能空活）
AMBIENT = (
    "远处有动静",
    "风停了",
    "有影子掠过",
    "地面轻微震动",
    "一片安静",
)


class Factory:
    def __init__(self, rng=None, ambient_every: int = 25) -> None:
        self.rng = rng
        self.ambient_every = ambient_every
        self.made = 0

    def poll(self, env, t: int, prev: dict | None) -> tuple[list[Event], dict]:
        """看一眼世界，把**这一拍新发生的事**造成事件。返回 (事件表, 当下快照)。"""
        cur = {"phase": env.phase, "state": env.state, "weather": env.weather}
        events: list[Event] = []

        if prev is not None and cur["phase"] != prev["phase"]:
            events.append(Event(
                t=t, kind="phase_shift",
                stimulus={"hint": f"环境翻到了 {cur['phase']}", "phase": cur["phase"]},
                consequence={"state": cur["state"]},
                modifiable=False,       # 环境翻脸不归你管：这次疼不许记到通路上
            ))
        if prev is not None and cur["state"] != prev["state"]:
            events.append(Event(
                t=t, kind="state_change",
                stimulus={"hint": f"情境变成了 {cur['state']}", "state": cur["state"]},
                consequence=None,
                modifiable=False,
            ))
        if prev is not None and cur["weather"] != prev["weather"]:
            events.append(Event(
                t=t, kind="weather",
                stimulus={"hint": hint_of(cur["weather"]), "weather": cur["weather"]},
                consequence={"state": cur["state"]},
                modifiable=True,        # 天气变了，你怎么应对算你自己的账
            ))
        if self.ambient_every and t % self.ambient_every == 0 and self.rng is not None:
            events.append(Event(
                t=t, kind="ambient",
                stimulus={"hint": self.rng.choice(AMBIENT)},
                modifiable=True,        # 你因为这句话做了什么，后果可以归因
            ))

        self.made += len(events)
        return events, cur
