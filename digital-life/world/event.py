# -*- coding: utf-8 -*-
"""事件 —— 一次刺激，以及它的后果。

分两栏是要紧的：

    stimulus      给个体看的（它只能看见这个）
    consequence   法则运行的结果（它看不到全貌，只能事后感觉到疼）

`modifiable` 决定"这次疼能不能归因"。不可归因的疼是噪声 ——
总纲 §5.4 ③：没有归因，疼就改不了任何东西。
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Event:
    t: int
    kind: str                                   # phase_shift / state_change / ambient
    stimulus: dict = field(default_factory=dict)
    consequence: dict | None = None
    modifiable: bool = False                    # 能不能归因到自己的通路上

    def __str__(self) -> str:
        what = self.stimulus.get("hint") or self.stimulus.get("phase") or self.stimulus.get("state") or ""
        return f"[t={self.t}] {self.kind} {what}"
