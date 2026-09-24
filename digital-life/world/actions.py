# -*- coding: utf-8 -*-
"""动作 —— 个体能动用的手段。收益结构由世界给，不由个体定义。

★ 这是规则 A（写死的法则），不是规则 B（它长的）。
  个体能学的只是"在什么情境下用哪个动作"，学不到"动作值多少钱"。

三个动作刻意构成**真实梯度**（否则疼没有指向性，个体学不到东西）：

    seek   吃流量：稳定但薄（+1.5）
    grab   吃存量：丰饶时暴利（+5.5），枯竭时血本无归（−4.5）
    hide   不进账，只保命（−4.0）

`net_of` 是全系统**唯一的"后果"口径** —— 这一点必须收口，理由见下。
"""

from __future__ import annotations

ACTIONS: dict[str, dict] = {
    "seek": {"kind": "flow",  "cost": 3.0},
    "grab": {"kind": "stock", "amount": 10.0, "cost": 3.0},
    "hide": {"kind": "none",  "cost": 2.5},
}

BASE_METABOLISM = 1.5       # 基础代谢：活着就要持续进食（也让"吃饱"不至于变成无反馈）


def net_of(action: str, got: float) -> float:
    """一次动作的净收益 —— 记账口径。

    ★★ 用"动作净收益"而不是"身体余额的变化"，是用血换的（上一轮坑二）：
       余额有上下限，吃饱封顶、饿到底，变化量都会被钳成 0 ——
       于是"吃到饱"和"亏到极致"都被记成"没后果"，负证据停止累积，
       学习静默停摆（数字看着正常，只是它不再学）。

    净收益不受余额钳制：这一步是赚是亏，与你现在饱不饱无关。
    """
    spec = ACTIONS[action]
    return float(got) - spec["cost"] - BASE_METABOLISM
