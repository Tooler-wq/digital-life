# -*- coding: utf-8 -*-
"""世界 —— 规则 A：稀缺 + 状态 + 法则。

三条机制（总纲 §5：缺一即退化成"并行空转"）：

    稀缺    资源有限（存量 cap + 回补率）—— 逼出选择，选择逼出偏好
    状态    世界有"看得见的情境"（rich / lean）—— 这是**打脸的物理前提**
    不可逆  相位只由外部推进，不回头 —— 社会才有历史

★★ 铁律（上一轮用血换的，写进构造函数里自检，不靠文档提醒）：
    情境必须由**法则**决定，不能由**个体行为**决定。

    如果回补率 < 单次抢食量，个体一抢就把存量吃空，
    "富足情境"会自己塌成"枯竭情境" —— 情境就变成了个体行为的函数，
    对照实验当场失效，而且**失效得很安静**（打脸的统计看着还是对的）。

    `_check_balance()` 在构造时就把这条堵死：宁可拒绝启动，也不许静默漂移。
"""

from __future__ import annotations

from .actions import ACTIONS
from .lexicon import mod_of_word
from .weather import WEATHERS, hint_of, mod_of

CAP = 30.0              # 存量上限（稀缺）
ENOUGH = 10.0           # 存量 ≥ 此值 → 个体看得见的情境是 "rich"

# 相位 = 环境的宏观档位。state 是它运行出来的**当下**情境。
PHASES: dict[str, dict] = {
    "abundant":   {"regrow": 12.0, "flow": 6.0},   # 存量足 + 流量足：grab 最优，seek 也能活
    "barren":     {"regrow": 0.0,  "flow": 6.0},   # 存量枯竭：grab 变坑，seek 是活路
    "stock_only": {"regrow": 12.0, "flow": 0.0},   # 流量断：唯 grab 能活，seek 变坑
    # 法则可以点名“某个动作在这段坏掉了”。情境标签**不变**（还是 rich），
    # 所以这条通路上的反射会被打脸 —— S3 用它证明**反射能被推翻**。
    "poison":     {"regrow": 12.0, "flow": 6.0, "broken": ("grab",)},
}


class Environment:
    def __init__(self, phase: str = "abundant", rng=None, weather: str = "calm",
                 word: str = "", lexicon=None, heads: int = 1) -> None:
        if phase not in PHASES:
            raise ValueError(f"未知相位 {phase!r}；可选 {sorted(PHASES)}")
        if weather not in WEATHERS:
            raise ValueError(f"未知天气 {weather!r}；可选 {sorted(WEATHERS)}")
        if not ENOUGH < CAP:
            raise ValueError("ENOUGH 必须小于 CAP，否则情境永远是 lean")
        self._check_balance()
        # ★ S20：世界可以站着**不止一个人**（默认 1 —— 现状一字不变）。
        #   池子与回补**按人头一起放大**：这样每个人的处境统计上与"独处"一致，
        #   不会因为"两个人抢"就让富足情境自己塌成枯竭（那是血教训①）。
        #   而**竞争仍然真实** —— 池子是共享的、先到先得，谁抢走了就是谁抢走了；
        #   更真实的互动来自"叫词改的是**世界的**当下词"（S14）：一个人叫来的东西，
        #   另一个也得面对。
        self.heads = max(1, int(heads))
        self.cap = CAP * self.heads
        self.enough = ENOUGH * self.heads
        self.phase = phase
        self.stock = self.cap
        self.weather = weather
        self.word = word            # 当下这个"新东西"叫什么（空 = 还没接词）
        # 词表：不传就是静态表（S1–S6 的行为不变）；传了就是一个**会生字的**词表
        self.lexicon = lexicon
        self.rng = rng
        # ★ 情境串的缓存（S15）：它只由「档位 + 天气 + 当下的词」决定
        self._state_key: tuple | None = None
        self._state_val = ""
        self.shifts = 0          # 相位迁移次数（只增）
        self.weather_shifts = 0  # 天气变化次数（只增）
        self.word_shifts = 0     # **世界自己**换词次数（只增；S14 叫来的不算，见 hear）
        self.called = 0          # 被它叫到场几次（S14；只增）
        self.words_seen: set[str] = {word} if word else set()

    # -- 自检：把最贵的坑固化在这里 ---------------------------------------
    @staticmethod
    def _check_balance() -> None:
        grab = ACTIONS["grab"]["amount"]
        for name, p in PHASES.items():
            if p["regrow"] > 0.0 and p["regrow"] < grab:
                raise ValueError(
                    f"相位 {name!r} 的回补 {p['regrow']} < 单次抢食 {grab}："
                    "富足情境会被个体自己吃空 → 情境由行为决定 → 对照实验静默失效"
                )
            if p["regrow"] == 0.0 and p["flow"] > 0.0:
                # 回补为 0 的相位必须"明说枯竭"：存量恒零，不许慢慢攒回来。
                # （小回补 × 足够长的时长 = 没枯竭。上一轮坑三。）
                pass

    # -- 个体看得见的两样东西 --------------------------------------------
    @property
    def env_state(self) -> str:
        """环境档位（只看存量）。"""
        return "rich" if self.stock >= self.enough else "lean"

    @property
    def state(self) -> str:
        """★ 当下情境 = **环境档位 + 天气 + 当下的词**。

        个体动作前读到的就是它 —— 这是它能看见的全部。
        词接进来的那一刻，情境空间就不再有上界：
        新词是规则自己拼出来的，不是我们列出来的。

        ★ 性能（S15）：这一拍里它会被问好几次（个体读、台子读、观测读），
          而它只由这三样东西决定 —— 三样都没变就直接给上次那串，不重拼。
        """
        key = (self.env_state, self.weather, self.word)
        if key != self._state_key:
            self._state_key = key
            parts = [key[0], key[1]]
            if key[2]:
                parts.append(key[2])
            self._state_val = "+".join(parts)
        return self._state_val

    @property
    def regrow(self) -> float:
        return PHASES[self.phase]["regrow"] * self.heads

    @property
    def flow(self) -> float:
        return PHASES[self.phase]["flow"]

    # -- 法则运行 --------------------------------------------------------
    def step(self) -> None:
        """推进一拍。回补为零的相位**存量恒零**（枯竭就是枯竭）。"""
        if self.regrow <= 0.0:
            self.stock = 0.0
            return
        jitter = self.rng.uniform(-0.2, 0.2) if self.rng is not None else 0.0
        self.stock = max(0.0, min(self.cap, self.stock + self.regrow + jitter))

    def shift_to(self, phase: str) -> None:
        """相位迁移 = 环境翻转。法则换档，当下的存量也随之骤变。"""
        if phase not in PHASES:
            raise ValueError(f"未知相位 {phase!r}")
        self.phase = phase
        self.stock = 0.0 if PHASES[phase]["regrow"] <= 0.0 else self.cap
        self.shifts += 1

    def shift_weather(self, weather: str) -> None:
        """天气变化 = 世界自己涌现的新刺激。**它改的是净收益**（见 weather.py）。"""
        if weather not in WEATHERS:
            raise ValueError(f"未知天气 {weather!r}")
        self.weather = weather
        self.weather_shifts += 1

    def shift_word(self, word: str) -> None:
        """换一个词 —— 世界又生出一个新东西（也可能是旧的重来）。"""
        self.word = word
        self.word_shifts += 1
        if word:
            self.words_seen.add(word)

    def hear(self, word: str) -> bool:
        """它说出了一件事 —— 世界的**当下词**真的换成它说的那个（S14）。

        ★ 这是「说」的物理作用：不是谁给它记一笔收益，是世界的法则**当场变了**
          （它的情境、它的净收益都跟着变）。后果因此有真来源。

        ⚠️ 只认词表里的词 —— 胡编的词，世界听不懂，不到场（也就没有后果）。
        ⚠️ 已经在场的词，说了等于没说（没有改变，也就没有后果）。
        ⚠️ **不动 `word_shifts`**：那本账记的是"世界自己换词"，
           否则 S5/S13 的读数会被它污染。
        """
        from .calling import knows
        if not knows(word, self.lexicon):
            return False
        if word == self.word:
            return False
        self.word = word
        self.words_seen.add(word)
        self.called += 1
        return True

    def take(self, action: str) -> tuple[float, float]:
        """执行动作。返回 `(拿到多少, 法则对净收益的修正)`。

        ★ 净收益的口径**只有** `net_of` 一处 —— 这里不自己算净收益，
          只如实回报"拿到了什么"和"法则这一次额外收/退多少"。
        """
        if action in PHASES[self.phase].get("broken", ()):
            return 0.0, self.mod_for(action)      # 法则点名：这个动作在这段坏掉了
        spec = ACTIONS[action]
        if spec["kind"] == "stock":
            got = min(spec["amount"], self.stock)
            self.stock -= got
        elif spec["kind"] == "flow":
            got = self.flow
        else:
            got = 0.0
        return got, self.mod_for(action)

    def mod_for(self, action: str) -> float:
        """法则对**这一个动作**的额外修正 = 天气 + 当下这个词的脾气。

        ★ 公开出来，是为了让 S14 的「叫词」能**如实地**拆账：
          叫之前问一次、叫之后问一次，两者之差就是那一句话的因果贡献 ——
          由法则自己算，不由谁去编（个体看不到这个数，它只看得到疼）。
        """
        if self.lexicon is not None:
            wmod = self.lexicon.mod_of_word(self.word)
        else:
            wmod = mod_of_word(self.word)
        return mod_of(self.weather, action) + wmod.get(action, 0.0)

    def snapshot(self) -> dict:
        return {"phase": self.phase, "env_state": self.env_state, "weather": self.weather,
                "word": self.word, "state": self.state, "stock": round(self.stock, 2),
                "shifts": self.shifts, "weather_shifts": self.weather_shifts,
                "word_shifts": self.word_shifts, "words_seen": len(self.words_seen),
                "called": self.called,
                "lexicon": (self.lexicon.snapshot() if self.lexicon is not None else None)}
