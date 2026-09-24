# -*- coding: utf-8 -*-
"""锚 —— 什么算「被验证」。**写死的规矩，不是能力。**

★★ 为什么它必须写死（这一轮要证的就是这条）：

    **有"疼"能纠正的，都能长；疼和锚本身不能长** ——
    因为它们定义了「什么叫对」。学歪了，就没有东西能纠正它了。

    假如锚也去学，会得两种病：
        ① 学到「两个来源一致就算事实」 → 被**一致的错误**骗
        ② 学到「我自己的答案也算事实」 → 永远自洽，永不改（自欺）

    ⚠️ 这两种病**没有疼能纠正**（疼要靠锚来判对错，锚塌了疼就瞎了）。

★ 位置：它在 `world/`（规则 A），**不在 `organs/`（可拔的能力）**。
    **器官可以拔，锚不能拔** ——
    拔掉计算器，它只是没法算；拔掉锚，它连"自己算错了"都不知道了。

★★ 一条铁律（旧架构用血换的）：**闸门规则表不复用器官的任何常量。**
    器官给表、闸门给规则 —— 共享常量就是橡皮图章（器官说什么，闸门就认什么）。
"""

from __future__ import annotations

import math

# 只认这三类复算。别的一律不算数 —— "我觉得对"不是复算。
DECIMAL = "decimal"      # 换算：因子必须是 10 的幂
FORMULA = "formula"      # 闭合公式：平方
TOL = 1e-6


def verify(q: dict, claim: dict) -> tuple[bool, str]:
    """复算闸门。**这里自己算真值** —— 不看器官给的任何东西，除了它报的那个数。"""
    raw = claim.get("value")
    if raw is None:
        return False, "它什么也没说"
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return False, "报的不是个数，复算不了"

    kind = q.get("kind")
    if kind == "convert":
        factor = q["factor"]
        if factor <= 0:
            return False, "因子不合法"
        k = math.log10(factor)
        if abs(k - round(k)) > 1e-9:
            # ★ 不是 10 的幂 → 这类换算不承认（我们只认十进制的进位）
            return False, f"因子 {factor} 不是 10 的幂，这类换算不认"
        truth = q["a"] * factor
    elif kind == "square":
        truth = q["a"] ** 2
    else:
        return False, f"不认识的问题类型 {kind!r}"

    ok = abs(v - truth) <= TOL
    return ok, ("复算通过" if ok else f"复算不符：它说 {v}，算出来是 {truth}")
