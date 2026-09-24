# -*- coding: utf-8 -*-
"""个体指纹与孤儿理由 —— 读它和别的个体差在哪，以及**差得站不站得住**。

总纲里三处相关：

    §二  个体性**只能生长**（不是训练出来的，是活出来的）
    §三  知识可搬，**经历不可搬**（会变孤儿）
    §六  复制的是能力，独有的是个体性

★★ 指纹只取「**只由经历决定**」的格。

    旧架构用血换的教训：一旦把 情景/驱力/心情/活了多久 混进去，
    度量立刻退化成「活得久 = 不一样」—— 那不是个体性，那是计时器。

★★ 距离 = 逐格 Jaccard，再**对有内容的格**取平均；**空对空不计**。
    少这一条会假性拉小：两个都没这块，居然算「像」。

★★ 孤儿理由 = 账本里「**理由在、事实不在**」的条目。

    新架构里它自然地分成两种，这个区分是这一版的要害：

        消化造成的（**合法**）：结论还在（元经验），支撑它的原件被消化了
                                —— 它确实经历过，只是不占地方了
        没经历过的（**可疑**）：结论的支撑从没在账上出现过
                                —— 架构**不该允许**这种条目存在
"""

from __future__ import annotations

from world.actions import SPEECH

# 七格。每一格都只由**经历**决定，没有一格是"活得久"能刷出来的。
GRID = ("rules", "conclusions", "cases", "pits", "voices", "words", "dug")


def fingerprint(being) -> dict[str, set[str]]:
    """把一具身体压成七格集合。**只读**，不碰它的任何账。"""
    exp = being.experience
    fp: dict[str, set[str]] = {}

    # 1) 凝固的规则：哪些情境下它已经"不用想"了
    fp["rules"] = {f"{state}->{r.action}" for state, r in being.reflex.items()}
    # 2) 元经验的结论：它自己总结出来的那几句话
    fp["conclusions"] = {f"{action}:{state}"
                         for action, c in being.meta.snapshot().items()
                         for state in c["per_state"]}
    # 3) 活跃个案（还在决策里读的）
    fp["cases"] = {f"{s}|{a}" for s, a in exp.live_keys()}
    # 4) 踩过的坑（与学不学无关的痕迹）
    fp["pits"] = {f"{s}|{a}" for s, a in being.pit_trace_keys()}
    # 5) 说过的（S6 的发声账）
    fp["voices"] = {f"{s}|{a}" for s, a in exp.live_keys() if a in SPEECH}
    # 6) 见过的词（世界给过它什么）
    fp["words"] = set(getattr(being.env, "words_seen", ()))
    # 7) 消化掉的键（经历的**痕迹**：原件不在了，但"我曾经经历过"还在）
    fp["dug"] = {f"{s}|{a}" for s, a in being.digest.dropped_keys}
    return fp


def distance(a: dict[str, set], b: dict[str, set]) -> float:
    """逐格 Jaccard，对有内容的格取平均，取 1 − 平均。空对空不计。"""
    parts: list[float] = []
    for key in GRID:
        sa, sb = a.get(key, set()), b.get(key, set())
        if not sa and not sb:
            continue                        # ★ 空对空不计（否则假性拉小）
        union = sa | sb
        parts.append(len(sa & sb) / len(union) if union else 0.0)
    if not parts:
        return 0.0
    return 1.0 - sum(parts) / len(parts)


def orphan_reasons(being) -> dict:
    """「理由在、事实不在」的条目。**只读**。"""
    exp = being.experience
    live = set(exp.live_keys())
    archived = {tuple(r["key"]) for r in exp.archived_items()}
    dug = set(being.digest.dropped_keys)
    ever = live | archived | dug

    dissolved: list[tuple[str, str]] = []
    unfounded: list[tuple[str, str]] = []

    for action, c in being.meta.snapshot().items():
        for state in c["per_state"]:
            key = (state, action)
            if key in live or key in archived:
                continue                    # 事实还在 → 不是孤儿
            (dissolved if key in dug else unfounded).append(key)

    for state, r in being.reflex.snapshot().items():
        key = (state, r["action"])
        if key not in ever:
            unfounded.append(key)

    return {
        "dissolved": dissolved,             # 合法孤儿：经历过，原件被消化了
        "unfounded": unfounded,             # 可疑孤儿：从没经历过
        "ever_seen": len(ever), "live": len(live),
        "archived": len(archived), "dug": len(dug),
    }
