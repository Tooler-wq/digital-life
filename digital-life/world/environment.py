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

import zlib

from .actions import ACTIONS
from .lexicon import mod_of_word
from .weather import WEATHERS, hint_of, mod_of

CAP = 30.0              # 存量上限（稀缺）
ENOUGH = 10.0           # 存量 ≥ 此值 → 个体看得见的情境是 "rich"

# ★★ S72：**随机 broken** —— 正式的世界法则（默认关 → 14 台逐字不变）。
#
# 为什么要有它：S71 证明「**周期**的隐藏变量 = 时间的伪装，不算条件」，
#   而「**随机**的隐藏变量（不可由 `t` 预测）= 真条件」—— 那是「长」的真对象。
#   原来只有**周期**的 `poison` 相位（`PHASE_CYCLE` 每 6000 拍一次）→
#   它的双峰 100% 由时间解释（两簇「窗口内占比」100% vs 0%，差 1.000）。
#
# ⚠️ 它**不是** `PHASES` 的一条 —— `PHASES` 是「法则换档」，这个是「逐拍掷骰」。
#   放在这里，是因为它和 `broken` 是同一件事的两种形态（见 `take()`）。
BROKEN_ACTIONS: tuple[str, ...] = ("grab",)   # 哪些动作会被随机打断

# ★★ S83：「**待揭示**」—— 给 state 加一个**未知槽位**。
#
# 为什么要它（S82 的结论）：`state` = 档位 + 天气 + 词，三样**动作之前就全可见**。
#   → 「探索」只能换个动作试试，**拿不到任何新信息**；
#   → 而后果能教的东西，`mean` 已经教了 → 元认知的「自调」没有认知对象。
#
# 做法：每个词带一个**隐藏属性**（危险/安全，由 crc32 定、机制改不了），
#   state 里先记作 `?`；做一次 `sniff` 才把它写进去。
#   → 这是全系统第一条「**花一拍成本，换一个条件**」的通道。
#
# ⚠️ 默认关（`hidden_on = False`）→ 现有台子逐字不变。
def hidden_of(word: str, k: int = 2, rule: str = "hash") -> str:
    """词的自带属性 —— **稳定、不可由 t 预测、机制改不了**。

    ⚠️ 用 `嗅:` 前缀：`danger` 已经是天气名，裸用会撞车。

    ★ S84：`rule` 决定**这份知识有没有结构**。这是「能不能长」的总开关：

        hash   每个词独立随机（crc32）   → 只能逐词记，记不完；扩池必崩
        char1  由**第一个字**决定        → 学 12 个字 ≈ 会 2211 个词
        char2  由**第二个字**决定        → 同上，换个位置

    为什么要这一项：词表本来就是「字甲×字乙」拼出来的（`兽果/兽风/兽水…`），
    结构一直在，是 `hash` 把它抹掉了。抹掉之后，「学习」退化成「背样本」。
    """
    if not word:
        return ""
    if rule == "char1":
        key = word[0]
    elif rule == "char2":
        key = word[1] if len(word) > 1 else word
    else:
        key = word
    return "嗅:危" if zlib.crc32(key.encode("utf-8")) % k == 0 else "嗅:安"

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
        # ★★ S72：随机 broken 的**独立子熵流**。
        #   ⚠️ 必须独立（`Rand.child` 的纪律）—— 否则「每拍多掷一次骰」
        #     会改掉主轨迹，同 seed 的对照实验当场失效。
        self.broken_rng = rng.child("broken") if rng is not None else None
        self.broken_hits = 0     # 被随机打断几次（只增；观测用）
        #   ★ S75：**每拍必加一次**的拍数（`step()` 里加）。
        #   随机 broken 的抽签用它当键 → 两臂**逐拍同一答案**（不走递增随机流）。
        self.tick_count = 0
        # ★ 这一拍「法则会不会坏」（由 `step()` 预先算好，`take()` 只读）——
        #   ⚠️ 必须是**每拍固定**的，否则机制改行为会改到它（S75 踩过两次）。
        self.broken_now = False
        # ★ 随机 broken 的概率（**实例属性** —— 台子可以逐台开，不污染别的台）
        #   0.0 = 关 → `take()` 那一行**不抽签** → 逐字不变。
        self.broken_rate = 0.0
        # ★★ S74：随机 broken 的**作用面** —— 「哪些词会坏」。
        #   ⚠️ **必须支持局部**（S73 的发现）：全局随机会让**每个**串都双峰 →
        #     拍比例 95% → **那是全局噪声，不是条件**（真条件是稀疏的）。
        #   · `broken_scope = 0`   → 全局（每拍独立，与词无关）
        #   · `broken_scope = k>0` → 只有 `crc32(词) % k == 0` 的那些词会坏
        #     ★ 「哪些词会坏」**不在 `state` 串里** → 个体必须**从后果里发现**它
        #
        #   ★★ S74 修（**这一步的要点**）：判据用 **`self.word`**，**不用 `self.state`**。
        #     为什么（`state` 会毁掉两臂对照）：
        #       `state` = `env_state + weather + 词 + 状态`，而其中 **`env_state`
        #       （rich/lean）是 `stock` 的函数 —— 而 `stock` 被个体自己的动作改**。
        #       所以用 `state` 划分 → **机制改了行为 → 划分跟着变 → 两臂跑的不是同一个世界**
        #       （S74 实测：两臂 `broken_hits` 3490 vs 4922 ✗）。
        #     ★ 而 `word` 由**世界**给（`shift_word` 走时间表），
        #       **机制改不了它**（`hear` 才改，而 `calling` 默认关）→
        #       **两臂逐拍同一个世界** ✓ 且仍然**局部**（只有 1/k 的词会坏）✓
        self.broken_scope = 0

        # ★★ S83：「待揭示」槽位（默认关）
        self.hidden_on = False
        self.hidden_k = 2          # 1/k 的词是危险词
        self.hidden_rule = "hash"  # ★ S84：知识有没有结构（hash / char1 / char2）
        self.revealed: set[str] = set()   # 已经被嗅出来的词（只增）
        self.sniffs = 0            # 嗅了几次（只增，观测用）
        # ★ S84：嗅的预算。`-1` = 无限（旧行为，逐字不变）；`>=0` = 还剩几次。
        #   为什么要这个：嗅免费时，「记住」永远亏 —— 记忆没有身价。
        #   一旦嗅是稀缺的，**「知道」才第一次比「再查一次」便宜**，知识才有存在理由。
        self.sniff_budget = -1
        self.sniff_over = 0        # ★ S84 诊断：预算已耗尽却仍在嗅的次数（应当恒 0）
        self.sniff_over_state = ""
        # ★ S85：**推断** —— 没嗅过这个词，但嗅过同首字的词 → 借那份知识。
        #   ⚠️ 默认关：关着时现有台子逐字不变。
        #   ⚠️ 为什么需要它：S84 实测「世界有结构（char1/char2）它一分没吃到」——
        #      因为 `revealed` 按**词**记，嗅了「兽果」不等于认识「兽」。
        #      推断就是把「嗅过的字」变成「能推广的知识」。
        self.infer_on = False
        # ★ S85 对照：**假推断** —— 标签随机贴（每词独立），不来自首字。
        #   用途：把「分堆本身有用」和「知识真的有用」分开。
        #   若假推断也涨，说明涨的是把大混合桶切小，不是知识。
        self.infer_rand = False
        # 首字 → 已知属性（只从 `sniff` 真揭示里学；不预置任何世界结构）。
        self._char_attr: dict[str, str] = {}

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
    def word_hidden(self) -> str:
        """当下这个词的属性 —— **没嗅过就是 `?`**（S83）。

        ★ 这是「不确定性」第一次有了**物理位置**：
          它不在账本里，不在权重里，就在 state 串的第 4 段。
          嗅一下，它从 `?` 变成 `danger`/`safe`，账本的键跟着变 ——
          **同一段经历，从此被记到两个不同的条件下。**
        """
        if not self.hidden_on or not self.word:
            return ""
        if self.word in self.revealed:
            return hidden_of(self.word, self.hidden_k, self.hidden_rule)
        # ★ S85：**推断** —— 没直接嗅过，但同首字的词被嗅过 → 借它的属性，
        #   并在返回值里**显式标成 `(推)`**。
        #   ⚠️ 这个标记是整套设计的关键：**推断不是亲知**，两者必须落在
        #      **两个不同的 state 键**上，账本才会分开记 —— M1 才有东西可校准。
        #      若推断和亲知同键，它就会把「猜的」记成「见过的」，校准必塌。
        if self.infer_on and len(self.word) >= 2:
            if self.infer_rand:
                # 假推断：**覆盖率与真推断一致**（只有首字已知时才推），
                # 但标签用词自己的 hash —— 与首字、与真相都无关。
                # 这样两臂只差「标签真不真」，不差「推得多不多」。
                if self.word[0] in self._char_attr:
                    return hidden_of(self.word, self.hidden_k, "hash") + "(推)"
            else:
                got = self._char_attr.get(self.word[0])
                if got is not None:
                    return got + "(推)"
        # ★ S84：预算耗尽 → `嗅:-`（**「不知道，且查不了」**，与 `嗅:?` 是两种处境）
        if self.sniff_budget < 0:
            return "嗅:?"
        return "嗅:?" if self.sniff_budget > 0 else "嗅:-"

    @property
    def state(self) -> str:
        """★ 当下情境 = **环境档位 + 天气 + 当下的词**。

        个体动作前读到的就是它 —— 这是它能看见的全部。
        词接进来的那一刻，情境空间就不再有上界：
        新词是规则自己拼出来的，不是我们列出来的。

        ★ 性能（S15）：这一拍里它会被问好几次（个体读、台子读、观测读），
          而它只由这三样东西决定 —— 三样都没变就直接给上次那串，不重拼。
        """
        key = (self.env_state, self.weather, self.word, self.word_hidden)
        if key != self._state_key:
            self._state_key = key
            parts = [key[0], key[1]]
            if self.hidden_on and key[2]:
                # ★★ S83 的**语义核心**：**「未知」是一个共享状态，不是一个词的私产**。
                #   未揭示 → `rich+calm+嗅:?`（**不含词**）→ 所有没嗅过的词共用同一个键
                #     → `grab` 在这条键下是**真混合**（危险词亏、安全词赚）→ 双峰 → `inc`
                #   揭示后 → `rich+calm+兽·霜+嗅:危`（含词）→ 条件被分开，账本各记各的
                #
                #   ⚠️ 这一条如果写成「每个词一个 `?`」（首版就是），
                #      每个 `?` 只有 400 拍、几十笔样本 → **永远判不出不一致** →
                #      `sniff` 没有任何动机（实测：嗅率 0.0%，17,187 拍一次没嗅）。
                if key[2] not in self.revealed:
                    # ★ S84：这里原来**硬编码** `嗅:?` —— `word_hidden` 算出了 `嗅:-`
                    #   （预算耗尽），这一行却把它扔掉，于是预算完全形同虚设
                    #   （实测：预算 10 次，实际嗅了 46 次，全是「?」放行的）。
                    #   现在直接用 `key[3]`：未揭示但查不了 → `嗅:-`。
                    h = key[3]
                    if h.endswith("(推)") and len(key[2]) >= 2:
                        # ★ S85：推断状态 = `兽*` + `嗅:危(推)`。
                        #   用**首字通配**而不是具体词：同首字的词共享那一份推断经验，
                        #   账本才看得出「这一类推断准不准」——
                        #   而不是每个词各记一份、样本稀到凝不出结论。
                        parts.append(key[2][0] + "*")
                        parts.append(h)
                    else:
                        parts.append(h)
                else:
                    parts.append(key[2])
                    parts.append(key[3])
            else:
                if key[2]:
                    parts.append(key[2])
                if key[3]:
                    parts.append(key[3])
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
        """推进一拍。回补为零的相位**存量恒零**（枯竭就是枯竭）。

        ★ S75：顺带记 **`tick_count`** 并**预先算好这一拍坏不坏**。
          **为什么要它**：随机 broken 的抽签必须**每拍固定发生一次**、
          且**与「机制选了什么动作」无关**。
          否则（S75 实测踩过两次耦合）：
            · 用 `state` 划分 → `state` 含 `stock` → 机制改行为 → 划分变 ✗
            · 在 `take()` 里抽签 → 抽签次数 = 「选它的次数」→ 机制改行为 → 次数变 ✗
          → 所以在这里（**无条件、每拍一次**）定下来，`take()` 只**读**。
        """
        self.tick_count += 1
        self.broken_now = False          # ★ 每拍先清，再由下面的法则决定
        if self.broken_rate > 0.0:
            # ★ `broken_scope = 0`（全局）→ 只用 (词, 拍数) 判；>0（局部）→ 再加词的门
            if self.broken_scope <= 0 or \
                    zlib.crc32(self.word.encode("utf-8")) % self.broken_scope == 0:
                h = zlib.crc32(f"{self.word}:{self.tick_count}".encode("utf-8"))
                if (h % 1000) / 1000.0 < self.broken_rate:
                    self.broken_now = True
                    self.broken_hits += 1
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
        if action == "sniff":
            # ★★ S83：**嗅** —— 只揭示，不产生收益。
            #   它是全系统第一个「**不换后果、只换情境**」的动作：
            #   花了这一拍，世界的法则一个字没变，但**它看得见的东西变了**。
            #   ⚠️ **已经嗅过的词，再嗅一次是在白费一拍** —— 必须让它疼（−2.0），
            #      否则 `mean=0` 会让它永远停在「探索」权重上，整条通道空转
            #      （S83 首跑实测：99.5% 的拍都是 sniff，净收益样本只剩 94 拍）。
            if self.word and self.word not in self.revealed:
                self.revealed.add(self.word)
                self.sniffs += 1
                # ★ S85：把这次**亲眼看见**的属性挂到首字上 —— 推断唯一的来源。
                #   ⚠️ 只从真揭示学，不预置世界结构：它不知道 char1 还是 hash，
                #      只知道「这个字我见过，它是危的」。
                #      如果世界其实按次字分，这条知识就会**猜错**，
                #      账本会在 `(推)` 键上亏出来 → 它自己回去嗅。**这是要验的重点。**
                if len(self.word) >= 2:
                    self._char_attr[self.word[0]] = hidden_of(
                        self.word, self.hidden_k, self.hidden_rule)
                if self.sniff_budget > 0:
                    self.sniff_budget -= 1
                elif self.sniff_budget == 0:
                    self.sniff_over += 1
                    if not self.sniff_over_state:
                        self.sniff_over_state = (
                            f"hid={self.word_hidden!r} budget={self.sniff_budget} "
                            f"word={self.word!r} rev={self.word in self.revealed} "
                            f"on={self.hidden_on}")
                return 0.0, 0.0
            return 0.0, -2.0
        if action in PHASES[self.phase].get("broken", ()):
            return 0.0, self.mod_for(action)      # 法则点名：这个动作在这段坏掉了
        # ★★ S72/S74：**随机**打断（每拍独立，概率 `broken_rate`）。
        #   与上面那条**并列**，但性质完全不同：
        #     · `PHASES[...]["broken"]` = **法则换档**（周期，可由 `t` 预测）→ 是时间
        #     · 这一条 = **逐拍掷骰**（不可由 `t` 预测）→ 是「真条件」（S71 证的）
        #   ⚠️ 用**独立子流** `broken_rng`：不扰动主轨迹（`Rand.child` 的纪律）。
        #   ⚠️ 默认 `broken_rate = 0.0` → 这一行**不抽签** → 14 台逐字不变。
        #
        #   ★ S74：**作用面** `broken_scope`（S73 的发现）——
        #     全局随机（scope=0）会让**每个**串都双峰 → 拍比例 95% → **是噪声，不是条件**；
        #     局部（scope=k）→ 只有 1/k 的**词**会坏 → 稀疏 → **那才是条件的样子**。
        #     ⚠️ 判据用 **`self.word`**，**不是 `self.state`** ——
        #        `state` 含 `env_state`（rich/lean），而它由 `stock` 定、`stock` 被动作改 →
        #        用 `state` 会让**机制影响世界** → 两臂跑的不是同一个世界（S74 踩过）。
        #        `word` 由世界给、机制改不了 → **两臂逐拍同一个世界** ✓
        #
        #   ★★★ S75 修（**这一步的关键**）：抽签**在 `step()` 里预先算好**
        #     （无条件、每拍一次、只看 (词, 第几拍)），`take()` 只**读** `broken_now`。
        #     为什么（S75 实测踩到第二个耦合点）：
        #       `take()` **只被「选中的动作」调用** → 在那里抽签 = 抽签次数取决于
        #       「机制选了几次」→ 机制改行为 → 抽签次数变 → **两臂世界又不一样**
        #       （实测 4435 vs 6731、4317 vs 6256 ✗）。
        #     ★ 现在 `broken_hits` 由 `step()` 加 → **两臂逐拍完全相同** ✓
        if self.broken_now and action in BROKEN_ACTIONS:
            return 0.0, self.mod_for(action)
        # ★★ S83：**危险词上 grab 必断** —— 这是一条**稳定**的法则（不是掷骰）。
        #   与随机 broken 的区别正是 S71 那条：它的原因**在 state 里**（`?` → `danger`），
        #   只是要花一次 `sniff` 才看得见。**这就是「有答案」的定义。**
        if self.hidden_on and action in BROKEN_ACTIONS \
                and hidden_of(self.word, self.hidden_k, self.hidden_rule) == "嗅:危":
            return 0.0, self.mod_for(action)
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
                "broken_hits": self.broken_hits,
                "lexicon": (self.lexicon.snapshot() if self.lexicon is not None else None)}
