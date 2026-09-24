"""缺口检测 —— 全程查表，不经过任何模型。（规格 §16.3）

⚠️ 铁律（和 §4「反射不经语言」是同一条道理）：

    "要不要用工具"这个判断**绝不能经过大模型**。

    否则每次提问都要先问一遍模型"我该不该查工具"，
    延迟从 <1 ms 涨到几百毫秒，成本翻倍，而且判断会不稳定
    （同一个问题今天说该查、明天说不用查）。

    正确做法是：任务签名 → 查自评表 → 阈值比较。纯查表，<1 ms。

三档决策：
    conf ≥ 0.65           有把握       → 自己答
    0.35 < conf < 0.65    未知区       → 先自己试一次（结果会写进自评表）
    conf ≤ 0.35           知道自己不行  → 直接求助，不浪费那一次

"先自己试一次"这一档是整个设计的关键：它让系统有机会犯错，
而犯错正是自评表唯一的养料。不给它犯错的机会，它永远不会知道自己不会什么。
"""
from __future__ import annotations

from dataclasses import dataclass

# ⚠️ 分类搬去了 `mind/classify.py`（规格 §23）—— 这里只做转发，签名不变。
#    搬家的原因：分类不再只喂本文件，§21 通路账本和 §22 判断账本都按它记账，
#    而且它现在有"细 / 粗"两级阶梯，得有个自己的家。
from mind.classify import (LEVELS, ladder, signature, signature_at,
                           split_children)

CERTAIN = 0.65      # 高于此：有把握，自己答
HELPLESS = 0.35     # 低于此：知道自己不行，直接求助


@dataclass
class Gap:
    """一次能力缺口。它有两个出口：找工具，或者找人。"""
    sig: str
    severity: float          # 1 − 自信
    reason: str

    def __str__(self) -> str:
        return f"缺口[{self.sig}] 严重度={self.severity:.2f}  {self.reason}"


class GapDetector:
    def __init__(self, efficacy, certain: float = CERTAIN,
                 helpless: float = HELPLESS):
        self.efficacy = efficacy
        self.certain = certain
        self.helpless = helpless
        self.gaps = 0

    def detect(self, text: str, reflex_score: float) -> tuple[str, Gap | None]:
        """返回 (决策, 缺口)。决策 ∈ {solo, try, delegate}"""
        sig = signature(text)
        conf = self.efficacy.confidence(sig)

        # 反射命中且强度够 —— 走的是"内化过的路"，根本不进这条通路
        if reflex_score >= self.certain:
            return "solo", None

        # 两个来源取最大：内化的反射强度 vs 自评表的历史胜率
        certainty = max(reflex_score, conf)
        if certainty >= self.certain:
            return "solo", None

        if conf <= self.helpless:
            self.gaps += 1
            return "delegate", Gap(
                sig=sig, severity=round(1.0 - conf, 2),
                reason=f"自评表：这类我自己试过 {self.efficacy.get(sig).tries} 次，"
                       f"自信只有 {conf:.2f}")

        # 未知区：先自己试。这一档必须存在 —— 否则它永远不会知道自己的边界在哪
        return "try", None

    def stats(self) -> dict:
        return {"gaps": self.gaps}
