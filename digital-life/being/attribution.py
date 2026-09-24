# -*- coding: utf-8 -*-
"""归因链 —— 疼 ← 后果 ← 行动 ← 判断 ← 规则（总纲 §5.4 ③）。

归因精度决定进化精度：
    没有归因，疼就是噪声，改不了任何东西；
    归因错了，会改错通路，越走越歪。

★ 归因不确定时**如实标注**（`certain=False`），不猜。
  这一条是"诚实"在个体内部的形态：它宁可承认"这次我说不清是谁的错"，
  也不假装知道 —— 假装知道会让它把环境翻脸的账记到自己头上。
"""

from __future__ import annotations


class Attribution:
    def trace(self, t: int, state: str, choice, got: float, net: float,
              pain, modifiable: bool) -> dict:
        """把这一拍串成一条链。`modifiable` 由事件给：环境翻脸不算你的账。"""
        return {
            "t": t,
            "state": state,
            "rule": choice.source,          # 规则：这条通路是哪来的
            "judgment": choice.action,      # 判断：选了哪个动作
            "consequence": round(net, 3),   # 后果：净收益
            "got": round(got, 3),
            "pain": round(pain.level, 3),
            "certain": bool(modifiable),    # 说不说得清
        }
