# -*- coding: utf-8 -*-
"""反射弧 —— 经历凝固成规则的地方（总纲 §5.1）。

    第一次撞坑 → 疼 → 记一笔        （经历：慢，要想）
    撞十次     → 不再想，直接躲      （反射：快，不费脑）

**凝固的两道门槛**（缺一不可）：

    1. 这个情境下的最佳动作被**反复验证过**（样本数 ≥ solidify_at）
    2. 它的均益是正的，并且**明显优于**同情境的其他动作（差距 ≥ margin）

门槛 1 是"熟了"，门槛 2 是"没有别的路可争"。只有两者都满足，
才配把"这一次要不要想"这件事省掉。

★ 凝固之后，个体不再为这个情境做软选择 —— 这就是"快"的来源。

★★ **反射没有豁免权。** 走错了就削弱，连续走错就消退（回到"要想"）：

    改了 → 强化（hit_gain）
    急疼 → 大削（acute_loss，"撞坑就缩手"，走快路径立刻改）
    慢疼 → 小磨（chronic_loss，"一直不改会被一点点磨掉"）
    削到线下 → 消退（extinguished）

    没有消退，它会**被早期经历永久锁死** —— 这是总纲 §4.2 明写的边界。

⚠️ 它不判断对错（对错要外部锚）。它只负责"熟没熟"和"还灵不灵"。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from core.tuning import (ACUTE_LOSS, BREAK_AFTER, BREAK_BELOW, CHRONIC_LOSS,
                         COOLDOWN, HIT_GAIN, MARGIN, SOLIDIFY_AT, START_STRENGTH)
from ledger import Experience
from world.actions import ACTIONS

ACTION_SET = frozenset(ACTIONS)      # 给 build_all 筛"有生存动作个案的情境"用


@dataclass
class Reflex:
    state: str
    action: str
    strength: float
    hits: int = 0
    misses: int = 0
    consecutive_misses: int = 0

    @property
    def ratio(self) -> float:
        n = self.hits + self.misses
        return self.hits / n if n else 0.0


class ReflexArc:
    def __init__(self, solidify_at: int = SOLIDIFY_AT, margin: float = MARGIN,
                 start_strength: float = START_STRENGTH, hit_gain: float = HIT_GAIN,
                 acute_loss: float = ACUTE_LOSS, chronic_loss: float = CHRONIC_LOSS,
                 break_below: float = BREAK_BELOW, break_after: int = BREAK_AFTER,
                 cooldown: int = COOLDOWN) -> None:
        self.solidify_at = solidify_at
        self.margin = margin
        self.start_strength = start_strength
        self.hit_gain = hit_gain
        self.acute_loss = acute_loss
        self.chronic_loss = chronic_loss
        self.break_below = break_below
        self.break_after = break_after      # 连续失手多少次要销账
        self.cooldown = cooldown            # 被销账后，多少拍内不许再自动凝固

        self._book: dict[str, Reflex] = {}
        self._cooldown: dict[str, int] = {}
        self.built = 0          # 凝固过多少条（含重凝）
        self.extinguished = 0   # 消退过多少条

    # -- 凝固（在慢路径上做：事后觉得这条路熟了）-------------------------
    def build(self, state: str, exp: Experience) -> Reflex | None:
        # ★ 冷却：坏过一次的东西，短期内不再自动信它。
        #   没有这一条会“抖”——账的均值是全历史平均（转身慢），
        #   毒化期里旧均值还撑着，于是它凝了又被推翻、推翻了又凝（实测 21 凝 21 退）。
        #   “不可逆后果 → 谨慎”（总纲 §5）：错过一次就要重新积累信任。
        left = self._cooldown.get(state, 0)
        if left > 0:
            self._cooldown[state] = left - 1
            return self._book.get(state)

        eligible: dict[str, float] = {}
        for a in ACTIONS:
            # ★ 用**回退后的有效证据**：这个情境自己样本不够时，
            #   退到粗的近亲那儿借（“见过的近亲里找路”）——
            #   否则情境一复合，样本稀到永远凝不出规则（S11 实测）。
            v = exp.view(state, a)
            if v is None:
                continue
            mean, n, _key = v
            if n >= self.solidify_at and mean != 0.0:
                eligible[a] = mean
        if not eligible:
            return self._book.get(state)

        best_a = max(eligible, key=lambda a: eligible[a])
        best = eligible[best_a]
        if best <= 0.0:
            return self._book.get(state)                # 没有正的路 → 不凝固

        others = [v for a, v in eligible.items() if a != best_a]
        if others and best - max(others) < self.margin:
            return self._book.get(state)                # 优势不明显 → 还得多想

        cur = self._book.get(state)
        if cur is not None and cur.action == best_a:
            return cur

        ref = Reflex(state=state, action=best_a, strength=self.start_strength)
        self._book[state] = ref
        self.built += 1
        return ref

    # -- 快路径：O(1) 直取 -------------------------------------------------
    def fire(self, state: str) -> Reflex | None:
        ref = self._book.get(state)
        if ref is not None and ref.strength >= self.break_below:
            return ref
        return None

    def build_all(self, exp: Experience) -> int:
        """把**账动过的**情境过一遍，返回**新凝出来的**条数。

        ⚠️ 为什么要有这个（整合时长跑暴露的）：
            `build(state, exp)` 只看**当下这一个**情境。情境只有两三种时没毛病，
            可整合之后情境上百种 —— 慢拍恰巧碰上"样本够"的那个情境的概率极低，
            于是**一条也凝不出来**（实测：108 种情境样本够门槛，凝固 0 条）。
            慢路径本来就是"事后回头想"，那就该**把该想的都想一遍**。

        ★ S17：但"都想一遍"不等于"每轮把全部情境**重新枚举**一遍"。原来这里
          `live_keys()` 会先分配出**整本账的键列表**（情境上万时就是上万个元组），
          再集合推导、再排序 —— 纯浪费的 O(全账) 分配。
          改成直接用账本**已经维护好的** `by_state()`（情境 → 动作集合），
          只筛"有生存动作个案的情境"，内容与原来那条推导**完全一样**。

        ⚠️⚠️ 一个试过但**不成立**的省法（血教训 14）：只看"这一轮账动过的情境"。
           听起来很对（凝固的输入只有该情境的账），但**漏了两件事**：
             ① `build()` 有副作用 —— 冷却中的情境每被调一次就递减一拍；
             ② 更致命的是 `view()` 会**借 ALWAYS 层**（细层样本不够时回退），
                而 ALWAYS 层是**跨情境共享**的、每拍都在变 ——
                所以"这个情境没动过"根本**不能**推出"它的答案没变"。
           实测：7 个台子当场出真差异。→ 这条不省了。
        """
        before = self.count
        for state in sorted(s for s, acts in exp.by_state().items() if acts & ACTION_SET):
            self.build(state, exp)
        return self.count - before

    # -- 结果回写：改了消退 / 没改持续 / 改错加剧 -------------------------
    def settle(self, ref: Reflex, net: float, acute: bool) -> str:
        if net > 0.0:
            ref.strength += self.hit_gain
            ref.hits += 1
            ref.consecutive_misses = 0
            return "reinforced"

        ref.misses += 1
        ref.consecutive_misses += 1
        ref.strength -= (self.acute_loss if acute else self.chronic_loss)

        # 销账的**两条**路，缺一不可：
        #   ① 强度跌破底线（急疼一次削很多，几拍就到底）
        #   ② 连续失手到阈值（慢疼一点点磨）
        #
        # ★ 第二条是实测补上的，原因很硬：
        #   疼有顶（防 PTSD），疼到顶之后“增量”归零 → `acute` 永远为假，
        #   而慢性削（0.15/拍）会被命中增益（0.3/拍）反超 ——
        #   于是**吃不饱的个体反而推不翻一条错反射**（疼到麻木就不改）。
        #   用“连续失手”销账，与疼曲线无关，这才守得住“没改→疼持续”。
        if ref.strength < self.break_below or ref.consecutive_misses >= self.break_after:
            self._book.pop(ref.state, None)
            self._cooldown[ref.state] = self.cooldown
            self.extinguished += 1
            return "extinguished"
        return "weakened"

    # -- 观测 --------------------------------------------------------------
    def items(self):
        return self._book.items()

    @property
    def count(self) -> int:
        return len(self._book)

    def snapshot(self) -> dict:
        return {
            st: {"action": r.action, "strength": round(r.strength, 2),
                 "hits": r.hits, "misses": r.misses, "ratio": round(r.ratio, 3),
                 "streak": r.consecutive_misses}
            for st, r in sorted(self._book.items())
        }
