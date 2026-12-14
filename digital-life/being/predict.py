# -*- coding: utf-8 -*-
"""S89 预测动作词汇 —— 把"我猜会怎样"变成一本可查的账。

★ 不是新模块，也不是新机制：
    `predict_of` 只读 `Choice.expected`（决策层本来就给的东西）；
    `sign_match` 只比符号；
    结果写进 `Experience` 的键 `(state, "预测:赚")`，与 `(state, "grab")` 完全同构。

★ 它能回答的问题：
    "在这个情境下，我一乐观就错" —— 这是**对自身预测的账**，不是对环境的知识。
    `mean(预测:赚) < 0` 就是"我的乐观不可靠"。

★ 它不能回答的问题：
    "我该不该行动" —— 预测账不参与动作选择，只记录。
"""
from __future__ import annotations


def predict_of(choice) -> str:
    """下注。只看账本给的期望，不引入任何阈值。"""
    e = getattr(choice, "expected", None)
    if e is None:
        return "不知道"
    if e > 0.0:
        return "赚"
    if e < 0.0:
        return "亏"
    return "不知道"


def sign_match(bet: str, net: float) -> float:
    """应验 = +1，反向 = −1，「不知道」= 0。

    `net == 0` 按"未应验"处理：零收益既不是赚也不是亏，押注没有兑现。
    """
    if bet == "不知道":
        return 0.0
    if bet == "赚":
        return 1.0 if net > 0.0 else -1.0
    if bet == "亏":
        return 1.0 if net < 0.0 else -1.0
    return 0.0