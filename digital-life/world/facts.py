# -*- coding: utf-8 -*-
"""世界出的题 —— 事实类问题。**真值由世界算，个体自己不会算。**

这是新架构第一次有"**说法**"这种东西：

    以前它只面对"动作有没有后果"（生存）；
    现在它要面对"**这句话对不对**"（知道）。

★ 真值只放在这里，**不给个体看**。个体能拿到的只有：
    器官给的那个数 + 锚说"验没验过"。

⚠️ 这正是"锚"的意义所在：个体自己**没有**判定真假的能力，
   锚是它唯一的外部判据来源。
"""

from __future__ import annotations

UNITS = ("厘米", "毫米")


def make_question(rng) -> dict:
    """出一道题。`truth` 由世界算好 —— 个体看不到它。"""
    if rng.random() < 0.5:
        a = rng.choice((2, 3, 4, 5, 7, 11, 12))
        k = rng.choice((2, 3))                      # 10^2（厘米）或 10^3（毫米）
        factor = 10 ** k
        unit = "厘米" if k == 2 else "毫米"
        return {
            "kind": "convert",
            "text": f"{a} 米是多少{unit}",
            "a": a, "factor": factor, "unit": unit,
            "truth": a * factor,
        }
    a = rng.choice((6, 7, 8, 9, 11, 12, 13, 14))
    return {"kind": "square", "text": f"{a} 的平方是多少", "a": a, "truth": a * a}
