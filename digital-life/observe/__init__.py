# -*- coding: utf-8 -*-
"""观察 —— 只读地看它。**不干涉、不画假曲线。**

    `read`     账本快照（读它现在长什么样）
    `identity` **个体指纹与孤儿理由**（读它和别的个体差在哪、差得站不站得住）
    `plot`     自包含 HTML + 内联 SVG（**没有数据源就明说，不许画成 0**）

★ 纪律（旧架构用血换的，一字不改地继承）：

    观测**只读**。它不进决策通路，不写账本，不改变它活着的轨迹。
    也**不画假曲线** —— 值 0 就是 0；"没有数据源"要**明说**。
"""

from .identity import GRID, distance, fingerprint, orphan_reasons
from .plot import html_report, sparkline
from .read import row, summary

__all__ = ["GRID", "distance", "fingerprint", "orphan_reasons",
           "html_report", "sparkline", "row", "summary"]
