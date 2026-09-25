# -*- coding: utf-8 -*-
"""词 —— 世界自己涌现的新刺激的名字（总纲 §7：规则涌现无穷事件）。

★★ 这一版的要害：**字自己也会涌现**。

    上一版（S5）：12 个字 → 66 个双字词根 → 2211 个词 —— **词表有上界**。
    学完是迟早的事（S4 已经量过一次：8 个情境，约 3 万拍学完）。

    这一版：**新的"字"本身会被造出来**。
        字的**名字**由两个字拼成，字的**脾气**是两者之和（带 clamp）。
        字池一涨，词空间（C(n,2)）跟着涨；**字池不封顶，词空间就不封顶。**

★ 为什么新字要"由旧字拼出来"，而不是随机生成：
    那样新字的后果就**有迹可循** —— 它带着源字的性子，不是凭空冒出来的乱数。
    个体仍然得自己试，但试出来的东西不是孤立的。
    （真要把这层关系**用起来**（跨字泛化）是下一步的事。）

⚠️ 边界（如实记）：
    涌现出来的字是"复合名"（越拼越长），不是自然语言里的字。
    它证明的是机制 —— **空间可以自己长大** —— 不是"它学会了造词"。
"""

from __future__ import annotations

from itertools import combinations

# 字 → 它的"脾气"（对净收益的修正）
BASE_CHARS: dict[str, dict[str, float]] = {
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

TRAIT_CAP = 6.0        # 脾气累加的顶（不然拼几代就爆了）

# ---- 静态版（退化情形；不传 lexicon 时走这条），保持 S5 的行为逐字不变 ----
CHAR_TRAITS = BASE_CHARS
ROOTS: list[str] = ["".join(sorted(p)) for p in combinations(CHAR_TRAITS, 2)]
ALL_WORDS: list[str] = list(ROOTS) + [a + b for a, b in combinations(ROOTS, 2)]
WORDS_TOTAL = len(ALL_WORDS)
# "世界认不认得这个词"要能 O(1) 回答 —— S14 的「叫词」每拍都要问一次。
WORDS_SET: set[str] = set(ALL_WORDS)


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
    """造一个**没见过**的新词（静态版；S5 的长跑走这一条，行为逐字不变）。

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


# ===========================================================================
# 会**长大**的词表 —— 字自己也会涌现（S7）
# ===========================================================================
class Lexicon:
    """一份会不断生字的词表。

        n 个字          →  C(n,2) 个词
        n 每涨一个      →  词空间涨一截
        n 不封顶        →  **词空间不封顶**

    这就是"永远有事可学"的真正来源：
    不是我们把表列得更长，而是**表自己会长**。
    """

    def __init__(self, rng, chars: dict[str, dict[str, float]] | None = None) -> None:
        self.rng = rng
        self.chars: dict[str, dict[str, float]] = dict(chars or BASE_CHARS)
        self.spawned: list[str] = []          # 涌现出来的字（按出生顺序）
        self.generations = 0                  # 生了几轮
        self._refresh()

    # -- 读 --------------------------------------------------------------
    def _refresh(self) -> None:
        names = sorted(self.chars)
        self._words: list[str] = list(names) + [a + b for a, b in combinations(names, 2)]
        self._word_set: set[str] = set(self._words)

    def knows(self, word: str) -> bool:
        """世界认不认得这个词 —— 认得的，叫了才会到场（S14）。"""
        return bool(word) and word in self._word_set

    @property
    def n_chars(self) -> int:
        return len(self.chars)

    @property
    def n_words(self) -> int:
        return len(self._words)

    def split(self, word: str) -> list[str]:
        """把词切成**字**。★ 贪心最长匹配 —— 字现在可能是双字名，
        旧的"每两个字一刀"已经切不动了。"""
        out, i = [], 0
        while i < len(word):
            for length in (2, 1):
                piece = word[i:i + length]
                if piece in self.chars:
                    out.append(piece)
                    i += length
                    break
            else:
                i += 1                        # 认不出来的字跳过
        return out

    def mod_of_word(self, word: str) -> dict[str, float]:
        out: dict[str, float] = {}
        for ch in self.split(word):
            for action, v in self.chars.get(ch, {}).items():
                out[action] = out.get(action, 0.0) + v
        return out

    def new_word(self, seen: set[str], tries: int = 60) -> str:
        """造一个**没见过**的新词。"""
        seen = seen or set()
        for _ in range(tries):
            w = self.rng.choice(self._words)
            if w not in seen:
                return w
        for w in self._words:
            if w not in seen:
                return w
        return self.rng.choice(self._words)

    # -- 长（唯一的写入口）-----------------------------------------------
    def spawn_char(self) -> str | None:
        """造一个**新字**：名字由两个字拼成，脾气是两者之和（clamp 到 ±TRAIT_CAP）。"""
        names = sorted(self.chars)
        if len(names) < 2:
            return None
        name = None
        for _ in range(20):
            a = self.rng.choice(names)
            b = self.rng.choice(names)
            cand = a + b
            if cand not in self.chars:
                name = cand
                break
        if name is None:
            return None

        ta, tb = self.chars[a], self.chars[b]
        mod: dict[str, float] = {}
        for action in set(ta) | set(tb):
            v = ta.get(action, 0.0) + tb.get(action, 0.0)
            mod[action] = max(-TRAIT_CAP, min(TRAIT_CAP, v))
        self.chars[name] = mod
        self.spawned.append(name)
        self.generations += 1
        self._refresh()
        return name

    def snapshot(self) -> dict:
        return {
            "chars": self.n_chars,
            "words": self.n_words,
            "spawned": len(self.spawned),
            "sample": self.spawned[:6],
        }
