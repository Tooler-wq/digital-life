# -*- coding: utf-8 -*-
"""观察 —— 只读地看它。**不干涉、不画假曲线。**

这里放两类东西：

    `read`    账本快照（读它现在长什么样）
    `identity` **个体指纹与孤儿理由**（读它和别的个体差在哪、以及差得站不站得住）

★ 纪律（旧架构用血换的，一字不改地继承）：

    观测**只读**。它不进决策通路，不写账本，不改变它活着的轨迹。
    也**不画假曲线** —— 值 0 就是 0，不许拿"没有数据源"冒充"值是 0"。
"""

from .identity import distance, fingerprint, orphan_reasons

__all__ = ["distance", "fingerprint", "orphan_reasons"]
