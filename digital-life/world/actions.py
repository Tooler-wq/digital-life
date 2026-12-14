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
    # ★★ S83：**嗅** —— 不换后果，只把 state 里的 `?` 变成 `danger`/`safe`。
    #   ⚠️ 它**不进 `net_of` 的账**（见下）：观察没有代谢。
    #   为什么必须免费：若嗅一次就 `mean < 0` → 一票否决 → **只嗅一次就再也不嗅**，
    #   而 `?` 是**所有未揭示词共享的键** —— 那等于把整条通道一次性焊死。
    "sniff": {"kind": "none", "cost": 0.0},
}

# ★★ 「说」也只是一类动作 —— **万物皆可经验**：
#    它走同一本账、同一套疼、同一套元经验，不为“表达”另造一套机制。
#    它不是器官（不是外挂的嘴），是它自己身上长出来的一种行为。
#
#    “说的内容” = 把内在状态报出去（如实 / 装没事 / 不说）。
#    至于“报出去会怎样”，不由这里定 —— 由世界的回声（`world/echo.py`）。
SPEECH: dict[str, dict] = {
    "silent":    {"cost": 0.0},   # 不说
    "say_true":  {"cost": 0.0},   # 如实说
    "say_false": {"cost": 0.0},   # 装没事
}

BASE_METABOLISM = 1.5       # 基础代谢：活着就要持续进食（也让"吃饱"不至于变成无反馈）


def spec_of(action: str) -> dict:
    if action in ACTIONS:
        return ACTIONS[action]
    return SPEECH[action]


def net_of(action: str, got: float, mod: float = 0.0) -> float:
    """一次动作的净收益 —— **全系统唯一的记账口径**。

    ★★ 用"动作净收益"而不是"身体余额的变化"，是用血换的（上一轮坑二）：
       余额有上下限，吃饱封顶、饿到底，变化量都会被钳成 0 ——
       于是"吃到饱"和"亏到极致"都被记成"没后果"，负证据停止累积，
       学习静默停摆（数字看着正常，只是它不再学）。

    `mod` 是**法则对这一次的净修正**（天气等）。
    个体不知道它从哪来，只知道"这次比预期好/差" —— 这正是"经历"该有的样子。
    """
    spec = spec_of(action)
    if action == "sniff":
        # ★ S83：观察买的是**信息**，不付代谢。`mod` 是世界的判罚：
        #   还没嗅过 → 0（免费获得一个条件）；已经嗅过 → −2.0（白费一拍）。
        return float(mod)
    return float(got) - spec["cost"] - BASE_METABOLISM + float(mod)
