# -*- coding: utf-8 -*-
"""词 —— 世界自己涌现的新刺激的名字（总纲 §7：规则涌现无穷事件）。

★ 为什么词必须能**组合**：

    S4 实测过：固定词表必然被学完（8 个情境，约 3 万拍学完，之后又空转）。
    而词根两两组合就有 C(N,2) 个新词 —— 空间比词根数大一整个量级。
    这才是"永远有事可学"的来源：**新格子是由规则自己拼出来的，不是我们列出来的。**

★ 每个词的效果 = 各词根效果之和，所以新词的后果**有迹可循**：

    个体仍然得自己试（它看不见词表），但它试出来的东西**不是孤立的** ——
    「火」危险、「霜」也一样凉，这类关系藏在词根里，不是散落的答案。
    （真正把这层关系**用起来**（泛化）是下一步的事，这一步先让它有东西可试。）

⚠️ 边界（如实记）：现在只到 1~2 个词根（2200+ 个词）。
   真正的"无穷"要等**新词根本身**也会涌现 —— 那是下一步。
"""

from __future__ import annotations

from itertools import combinations

# 字 → 它的"脾气"（对净收益的修正）
CHAR_TRAITS: dict[str, dict[str, float]] = {
    "兽": {"hide": 2.0, "grab": -2.0},
    "果": {"seek": 2.0, "grab": -1.0},
    "风": {"hide": -1.0, "seek": 1.0},
    "水": {"seek": 1.0, "grab": 1.0},
    "影": {"hide": 1.0, "grab": -1.0},
    "响": {"hide": 1.0, "seek": -1.0},
    "沙": {"seek": -1.0, "hide": 1.0},
    "雾": {"grab": -1.0},
    "火": {"hide": 2.0, "seek": -2.0},
    "霜": {"hide": -2.0, "seek": 1.0},
    "岩": {"grab": 1.0, "seek": -1.0},
    "羽": {"seek": 2.0, "hide": -1.0},
}

# 词根 = 两个字（排序后拼接，保证「兽风」与「风兽」是同一个词根）
ROOTS: list[str] = ["".join(sorted(p)) for p in combinations(CHAR_TRAITS, 2)]

# 词 = 1~2 个词根拼起来
ALL_WORDS: list[str] = list(ROOTS) + [a + b for a, b in combinations(ROOTS, 2)]


def split_roots(word: str) -> list[str]:
    """把词切成词根（每两个字一个）。空格词切成空表。"""
    return [word[i:i + 2] for i in range(0, len(word), 2) if word[i:i + 2]]


def root_mod(root: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for ch in root:
        for action, v in CHAR_TRAITS.get(ch, {}).items():
            out[action] = out.get(action, 0.0) + v
    return out


def mod_of_word(word: str) -> dict[str, float]:
    """词对动作的净修正 = 各词根之和（没词 → 全零）。"""
    out: dict[str, float] = {}
    for root in split_roots(word):
        for action, v in root_mod(root).items():
            out[action] = out.get(action, 0.0) + v
    return out


def new_word(rng, seen: set[str], tries: int = 60) -> str:
    """造一个**没见过**的新词。

    ★ 必须是新词：已经见过的词它早学过，再拿出来只是让它照反射执行 ——
      那不是"新经历"。空转就是这么来的。
    """
    seen = seen or set()
    for _ in range(tries):
        w = rng.choice(ALL_WORDS)
        if w not in seen:
            return w
    for w in ALL_WORDS:                 # 抽不着（空间快空了）→ 顺序找一个
        if w not in seen:
            return w
    return rng.choice(ALL_WORDS)        # 空间真用尽（会如实反映在读数上）


WORDS_TOTAL = len(ALL_WORDS)
