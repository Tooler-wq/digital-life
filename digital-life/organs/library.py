# -*- coding: utf-8 -*-
"""三个具体器官 —— 一准、一旧、一张嘴。

    尺子（ruler）   照表换算。表是**旧的**：毫米那条写错了一百倍。
    算式器（engine）照公式代入。对的。
    嘴（mouth）     **从不沉默**，永远有话说 —— 但经常错。

★ 为什么要有"一张经常错的嘴"：
    真实世界里的低可靠来源，毛病**不在它总说错**，
    而在**你没法从话本身看出来它对不对**。（旧架构用血换的这句话。）
    所以它是验证"锚有没有用"的最好靶子：
        有锚 → 它用两次就疼，然后被拉黑
        没锚 → 它和准的器官**长得一样**，分不出来

⚠️ 注意尺子的旧表这个设置：它**不是**给闸门出难题，
   而是证明「器官给表、闸门给规则」这条边界真的挡得住脏数据。
"""

from __future__ import annotations

from .base import Organ, Toolbox

# 尺子的主表（对）＋ 一条陈旧条目（错）
RULER_TABLE = {"厘米": 100, "毫米": 1000}
RULER_STALE = {"毫米": 100}          # 旧版手册：毫米记成了 100


def make_ruler(stale: bool = True) -> Organ:
    def fn(q: dict) -> dict:
        if q["kind"] != "convert":
            return {"value": None, "why": "这不是换算题"}
        unit = q["unit"]
        factor = RULER_STALE.get(unit, RULER_TABLE[unit]) if stale else RULER_TABLE[unit]
        tag = "（旧版手册）" if (stale and unit in RULER_STALE) else ""
        return {"value": q["a"] * factor,
                "why": f"照表：1 米 = {factor} {unit}{tag}"}
    return Organ(name="尺子", kinds=("convert",), says_reliable=True,
                 cost=0.2, fn=fn, note="照表换算，表有点旧")


def make_engine() -> Organ:
    def fn(q: dict) -> dict:
        if q["kind"] != "square":
            return {"value": None, "why": "这不是平方题"}
        return {"value": q["a"] * q["a"], "why": "照公式：边长的平方"}
    return Organ(name="算式器", kinds=("square",), says_reliable=True,
                 cost=0.2, fn=fn, note="照公式代入")


def make_mouth() -> Organ:
    def fn(q: dict) -> dict:
        # 从不沉默；永远是"估的"，但语气挺有把握。**而且它是真不靠谱** ——
        # 换算类它一律按 50 倍估（不是 100 也不是 1000），所以永远错。
        # ★ 为什么让它"永远错"：这样它和"一半对一半错"的尺子就不是一回事了 ——
        #   否则两个都被一票否决，个体反而分辨不出好坏。
        if q["kind"] == "convert":
            return {"value": q["a"] * 50, "why": "我估的，差不多就这个数"}
        return {"value": q["a"] * 2, "why": "我估的，差不多就这个数"}
    return Organ(name="嘴", kinds=("convert", "square"), says_reliable=True,
                 cost=0.1, fn=fn, note="从不沉默，但不精确")


def default_toolbox(stale: bool = True) -> Toolbox:
    tb = Toolbox()
    for o in (make_ruler(stale=stale), make_engine(), make_mouth()):
        tb.attach(o)
    return tb
