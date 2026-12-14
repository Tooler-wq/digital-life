# -*- coding: utf-8 -*-
"""经验账 —— 在什么情境下，这个动作赚了还是亏了。

两层键：

    (state, action)      条件化的个案  ——「在富足时抢」
    ("always", action)   无条件偏经验  ——「抢就是好」

后者是"还没被打过脸的旧结论"的住处。它不会主动消失 ——
只有当某个动作真的在两个情境上分裂了，`MetaLedger` 才会把它请进归档。

★ 两条边界：

  1. **记账用动作净收益**（`world.actions.net_of` 给的），不是余额变化。
     余额有上下限，吃饱/饿到底会把信号钳成 0，负证据就停止累积了。

  2. **只追加。** `record()` 是唯一写入口；`archive()` 只是把个案
     从 live 移到 archived —— 归档不等于删除，两边的记录都在。

★ 它不做决定。决定在 `route/nerves.py`（读这张账的人）。
"""

from __future__ import annotations

from collections import deque
from functools import lru_cache

ALWAYS = "always"

# ★ S74：**「不一致」的阈值** —— θ = 0.25。
#
# 【依据】S73 画**检出/误报曲线**定的（**不是拍数**）：
#   · TRAIN 精确率 1.00（检出 49 / 误报 0）　· VALID 0.86　· TEST 0.91 → **不过拟合**
#   · 默认世界（无隐藏变量）该值**最大值 = 0.000** → **完全不误报**
# ⚠️ 为什么不用「更严的 0.30」：它把检出从 49 砍到 28（漏一半）。
#    为什么不用「更松的 0.20」：开始出现误报（4 个），触发率也涨到 88.7%。
INCONSISTENT_THETA = 0.25

# ★ S74：**稀疏性**门槛（S73 的第三条判据）——
#   只在「不一致的串是**少数**」时，才让被否决的路复活。
#   ⚠️ 为什么必须有：全局随机噪声会让**每个**串都不一致（拍比例 95%）→
#     那不是「条件」，是噪声 → 一律复活 = 放弃学习。
# 【拍的】0.25 —— 没做过扫描；它的作用是「挡住全局噪声」，量级待验。
INCONSISTENT_MAX_FRAC = 0.25

REVALUE_MIN_FRESH = 3  # ★ S25：干净证据（自愿试过的）至少攒这么多条，才配翻案


def _sign(x: float) -> int:
    """数的符号（−1 / 0 / +1）。"""
    return 1 if x > 0 else (-1 if x < 0 else 0)


@lru_cache(maxsize=4096)
def factor_of(state: str) -> str:
    """情境的**因子**（S24）：把「档位 + 它自己的状态 + 天气」提出来 —— **不含词**。

        rich+calm+兽果#full      → rich+calm+full
        rich+danger+兽果#hungry  → rich+danger+hungry
        rich+calm+兽果           → rich+calm
        （前两段是档位 + 天气，第三段是词 → **词不进因子**，那是 S23 字层的活）

    ★★ 为什么**含档位**（【实测定的】，不是拍的）：
       第一版只取「状态 + 天气」（`hungry+danger`），实测**比天气层还差**（−3%）——
       因为那样会把 `rich` 和 `lean` 混成一类，而档位是大不相同的处境
       （S23 实测：`rich+bounty+兽*` 的 grab +4.2，而 `lean` 那一侧常常是坑）。
       含档位之后，因子**严格比 `rich+calm` 细**（多了状态），
       「字层 > 因子层 > 天气层」这个**嵌套**才真的成立（评审失败点 4）。

    ★ 只从 `state` 提取**一次**，绝不从 factor 再提取 —— **禁自我级联**
      （旧架构的血：`legacy/README-v1.md` §25.2 放行共同词会一小时裂出 12 个**碎桶**）。
    """
    core, _, flag = state.partition("#")
    parts = core.split("+")
    bits = parts[:-1] if len(parts) > 1 else []      # 去掉最后一段（词）
    if flag:
        bits.append(flag)
    return "+".join(bits) if bits else "any"


@lru_cache(maxsize=4096)
def char_key(state: str) -> str | None:
    """把情境里的「当下的词」压成它的**首字**（`rich+calm+兽果#h` → `rich+calm+兽*`）。S23。

    ★★ 为什么只取首字、而且**只碰字符串**：
       词是它**看得见的东西**（就在 `state` 里）。所以「兽果与兽火共享『兽』」
       是它**自己从观察里看出来的** —— 我们没有告诉它任何世界的结构。
       （真值里"词的脾气 = 字的脾气之和"那条关系，它并不知道，也不需要知道。）

    没有词、或词只有一个字 → 返回 None（那一层要么不存在、要么和上一层重复）。
    """
    core = state.split("#", 1)[0]
    parts = core.split("+")
    if len(parts) < 3:
        return None
    word = parts[-1]
    if len(word) < 2:
        return None
    return "+".join(parts[:-1] + [word[:1] + "*"])


@lru_cache(maxsize=4096)
def ladder(state: str) -> tuple[str, ...]:
    """情境的**阶梯：从细到粗**，最后一级是 always（跨所有情境）。

        rich+calm+兽果#full
        rich+calm+兽果          （去掉“它自己现在的样子”）
        rich+calm               （去掉词）
        rich                    （去掉天气）
        always                  （跨所有情境）

    ★★ 只许**细→粗**（旧架构用血换的边界）：
       反着走就是“拿粗证据冒充细证据”—— 那是编造，不是学习。

    ⚠️ S23 的「字层」**不在这里** —— 它是「同类词层」的**替身**（同一个折数），
       住在 `Experience.view()` 里。理由：若把它插进阶梯，后面每一层的折扣
       都会被多打一级 —— 那不是"多一条借法"，是把别的层也改了（实测踩过）。
    """
    out = [state]
    core = state
    if "#" in core:
        core = core.split("#", 1)[0]
        out.append(core)
    parts = core.split("+")
    while len(parts) > 1:
        parts = parts[:-1]
        out.append("+".join(parts))
    if out[-1] != ALWAYS:
        out.append(ALWAYS)
    return tuple(out)


class Experience:
    def __init__(self, condition_blind: bool = False,
                 min_samples: int = 8, coarse_decay: float = 0.85,
                 char_level: bool = False, revalue_on: bool = False,
                 recent_window: int = 0) -> None:
        self.condition_blind = condition_blind      # True = 拔掉"经验带条件"这个能力
        # ★ 回退的两把旋钮（S12 情境层级）：
        #   min_samples —— 细层样本到多少才配“直接用”（不够就往下退）
        #   coarse_decay —— 每退一级打多少折（混装证据不能和实证一样硬）
        self.min_samples = min_samples
        self.coarse_decay = coarse_decay
        # ★ S23：要不要那一层「把词压成首字」（默认关 —— 现有行为逐字不变）
        self.char_level = char_level
        # ★ S25：要不要**按最近窗口重估**（默认关 —— 现有行为逐字不变）。
        #   开着时：一条新的关键经历能**压过一百条陈旧的一致经历** = 翻案。
        self.revalue_on = revalue_on
        # ★ S89：**第二个时间尺度**（默认 0 = 关闭，现有行为逐字不变）。
        #   每个键额外维护「最近 W 笔」的环形窗口。
        #   ⚠️ 它只是**观测**：`view()` 不读它，决策不读它。
        #      要让"最近变差"影响行为，必须另外接线 —— 那是设计选择，不是涌现。
        self.recent_window = recent_window
        self._recent: dict[tuple[str, str], deque] = {}
        self.revalues = 0        # ★ 翻案次数：旧结论的**符号**被一条新经历改掉
        self._live: dict[tuple[str, str], dict] = {}
        self._archived: list[dict] = []
        self._n_by_action: dict[str, int] = {}      # O(1) 判断“这个动作有没有新东西”
        # ★ O(1) 数「这个动作有几个活跃情境」——给归并早退用（S15）。
        #   它与 `live_of()` 的长度**永远是同一个数**：record 建键时 +1，
        #   archive 请走个案时 −1。归并的判据没变，只是不必先把 dict 建出来。
        self._n_states: dict[str, int] = {}
        # ★ O(1) 判「这个动作有没有异号」（S15）—— 那正是归并的触发条件。
        #   只跟**符号**走：n > 0 时「个案 net 之和的符号」与「均益的符号」永远一致，
        #   所以拿 net 判更快，也不会被浮点除法带偏。
        self._sign_pos: dict[str, int] = {}          # 均益 > 0 的情境数
        self._sign_neg: dict[str, int] = {}          # 均益 < 0 的情境数
        self._sign_of: dict[tuple[str, str], int] = {}   # 每个个案当下的符号（−1/0/+1）
        # ★ 情境 → 该情境下有活跃个案的动作集合（S15：**增量维护**）。
        #   它原来住在 `route/index.py`，每次"账变"都要从全部个案里重建一遍
        #   （O(全账)，而账每拍都在变）→ 那正是长跑越跑越慢的来源之一。
        self._by_state: dict[str, set[str]] = {}
        self.digested = 0        # 被消化掉多少条（只增：历史不丢，只是不占地方了）
        # ★ S25-B：**别人提过的候选**（不是经验，是候选）——
        #   纪律一（评审原话）：**看别人给的是「候选」，不是「结论」** → 只抬权重，**不进账**。
        #   纪律二：**看别人之后必须自己试** → 试了才有后果，后果才进账。
        self._hints: dict[str, set[str]] = {}
        self._hints_tried: set[tuple[str, str]] = set()   # 哪些候选**它自己真去试了**（纪律二）
        self.hints_got = 0       # 收到过多少条候选
        self.hints_used = 0      # 其中有多少**个候选**被它自己试过（去重的可观测读数）

    # -- 候选（★ S25-B：看别人）------------------------------------------
    def hint(self, state: str, action: str) -> bool:
        """别人提过「这个情境下可以这么做」→ 记为**候选**（**不是**结论）。

        ★★ 三条纪律（评审原话）：
            ① **候选不是结论**：它**不进账**（账只由自己撞出来的后果写），
               只让这个动作**值得一试** → 于是「原来还能这样做」有了入口。
            ② **必须自己试**：试了才有后果，后果才进账（`record` 只由 tick 触发）。
            ③ **疼说了算**：别人说好不算数 —— 它试了亏了就是亏了。
        ★ 为什么只抬到 `explore`、不直接选：**别人无偏，但不等于正确** ——
          「干净的信息来源」≠「正确的知识」（评审这句话是本机制的全部分寸）。
        """
        grp = self._hints.get(state)
        if grp is None:
            grp = self._hints[state] = set()
        if action in grp:
            return False
        grp.add(action)
        self.hints_got += 1
        return True

    def is_hinted(self, state: str, action: str) -> bool:
        """这个情境下，这个动作是**别人提过的候选**吗？（只影响权重，不改账）"""
        return action in self._hints.get(state, ())

    def note_tried(self, state: str, action: str) -> None:
        """记下「这个候选它**自己真去试了**」（纪律二：必须自己试）——去重计数。"""
        if action in self._hints.get(state, ()):
            if (state, action) not in self._hints_tried:
                self._hints_tried.add((state, action))
                self.hints_used += 1

    # -- 写（唯一入口，只追加）-------------------------------------------
    def record(self, state: str, action: str, net: float,
               fresh: bool = False) -> None:
        # ★ 性能（S15）：原来的 `setdefault` 每拍都要**先构造一个新的默认 dict
        #   再把它丢掉** —— 巨量跑的时候这是白烧的分配。改成 get + 惰性创建，
        #   行为一字不变：同一个键第一次出现时才建，键的插入顺序也不变。
        keys = [(ALWAYS, action)]
        if not self.condition_blind:
            keys.append((state, action))
            if self.char_level:
                # ★ S23：这一拍的经历**同时记在它的「字层」上** ——
                #   于是「见过兽果」的那份经历，兽岩也能借到（这就是迁移的来源）。
                ck = char_key(state)
                if ck is not None:
                    keys.append((ck, action))
        live = self._live
        for key in keys:
            st = live.get(key)
            if st is None:
                st = {"n": 0, "ok": 0, "bad": 0, "net": 0.0}
                live[key] = st
                if key[0] != ALWAYS:
                    self._n_states[action] = self._n_states.get(action, 0) + 1
                    grp = self._by_state.get(key[0])
                    if grp is None:
                        self._by_state[key[0]] = {action}
                    else:
                        grp.add(action)
            if self.recent_window > 0:
                dq = self._recent.get(key)
                if dq is None:
                    dq = self._recent[key] = deque(maxlen=self.recent_window)
                dq.append(net)
            st["n"] += 1
            st["net"] += net
            if self.revalue_on and fresh:
                # ★ S25：**只有「自愿试过」的证据才进干净账**（`fresh`）。
                #   为什么：`n`/`net` 里的证据是**它自己选出来的**（选择偏差）——
                #   它避开一个动作之后，还会去试的场合只剩「躲不掉的那些」，
                #   于是读数被「我避开它」污染（实测：always⊕seek 累计 +3.54 而加权 −3.74，
                #   能力 −5%）。
                #   `fresh` = 这一拍是 `explore` 抽中的 → **无偏** ✓
                #   账仍是只追加：`w` / `wnet` 只增，一个字不删。
                st["w"] = st.get("w", 0.0) + 1.0
                st["wnet"] = st.get("wnet", 0.0) + net
                # 翻案：干净证据与全部证据**严格异号**（一正一负）→ 旧结论是偏差造成的
                if (st["w"] >= REVALUE_MIN_FRESH
                        and _sign(st["wnet"]) * _sign(st["net"]) < 0):
                    self.revalues += 1
            if net > 0:
                st["ok"] += 1
            elif net < 0:
                st["bad"] += 1
        self._n_by_action[action] = self._n_by_action.get(action, 0) + 1
        if not self.condition_blind:
            key = (state, action)
            self._track_sign(key, live[key])

    def recent_view(self, state: str, action: str) -> tuple[float, int, str] | None:
        """★ S89：这个键**最近 W 笔**的均益（观测用，不参与决策）。

        与 `view()` 的唯一区别是时间尺度：`view` 是全历史，这里是最近。
        精确键的近样本不够（< `min_samples`）时退回该动作的 `always` 近期账；
        两者都没有就返回 None。
        """
        if self.recent_window <= 0:
            return None
        dq = self._recent.get((state, action))
        if dq is not None and len(dq) >= self.min_samples:
            return sum(dq) / len(dq), len(dq), state
        dq = self._recent.get((ALWAYS, action))
        if dq is not None and len(dq) > 0:
            return sum(dq) / len(dq), len(dq), ALWAYS
        return None

    def total_of(self, action: str) -> int:
        """这个动作一共记了多少笔（O(1)）。

        用途：归并（`MetaLedger.try_merge`）是 O(情境数) 的重活，
        不能每拍都跑（30 万拍实测超时）。有了这个 O(1) 计数器，
        归并就能先问一句“这个动作的账变了没”，没变就直接回去。
        """
        return self._n_by_action.get(action, 0)

    def states_of(self, action: str) -> int:
        """这个动作有几个**活跃情境**（不含无条件键）。O(1)。

        ★ 用途（S15）：归并（`MetaLedger.try_merge`）每拍都要问一句"材料够不够"，
          而 `live_of()` 是 O(情境数) 的重活。有了这个计数器，不够的当场就退回去 ——
          **归并的判据一个字没改**（还是那同一个数），只是不必先把 dict 建出来再丢掉。
        """
        return self._n_states.get(action, 0)

    def inconsistent(self, state: str, action: str, theta: float | None = None) -> bool:
        """★ S74：这个串下的后果**自相矛盾**吗？（同一串，成/败都不少）

        ### 为什么需要它（S70/S71 证的两个事实）
        账本**一直在记** `ok`/`bad`，但 `mean_of` 只返回 `net/n`。
        ★ 而 `mean` 对**双峰**是**假期望值** —— 它落在两簇之间（38/38 全部如此）：

            rich+stranger+果火#full   低簇 −7.50   高簇 +2.50   mean −0.22
            ↑ mean 是负的，但 **69% 的时候是 +2.50** → 「明确亏 → 一票否决」**错了**

        ### 判据（S73 用检出/误报曲线定的，**不是拍的**）
            `min(ok, bad) / (ok + bad) >= INCONSISTENT_THETA`
        · θ = 0.25：【依据】S73 画曲线定 —— TRAIN 精确率 1.00、VALID 0.86、TEST 0.91
        · 默认世界（无隐藏变量）该值最大值 = **0.000** → **完全不误报**
        · ⚠️ **不要另加「幅度 |mean|」判据**：真双峰里 31% 的 `|mean| < 1.0`
          （两簇 ±5 **互相抵消**）→ 加了会漏掉它们（实测检出 49 → 38）。**S73 证过。**

        ⚠️ **稀疏性由调用方把关**（S73 的第三条判据）：
          全局噪声会让**每个**串都不一致（拍比例 90%+）→ 那不是条件。
          所以 `Nerves.choose` 只在「不一致是**少数**」时才让这条路复活。
        """
        if theta is None:
            theta = INCONSISTENT_THETA
        st = self._live.get((state, action))
        if st is None or not theta:
            return False
        ok, bad = st["ok"], st["bad"]
        tot = ok + bad
        if tot <= 0:
            return False
        return min(ok, bad) / tot >= theta

    def crossed(self, action: str) -> bool:
        """这个动作**有没有异号**（有的情境赚、有的情境亏）。O(1)。

        ★ 这正是归并（`MetaLedger.try_merge`）的触发条件 —— 用它先挡一道。
          **判据一个字没改**（还是"异号"），只是不必先把 O(情境数) 的 dict 建出来。
        ⚠️ 与 `live_of()` 的均值判据**严格等价**：个案的均益符号 = 它的 net 之和的符号
           （n 恒 > 0）。改这里就等于改归并时机 —— 必须逐字对比跑一遍。
        """
        return self._sign_pos.get(action, 0) > 0 and self._sign_neg.get(action, 0) > 0

    def _track_sign(self, key: tuple[str, str], st: dict) -> None:
        """跟住一个个案的符号（−1/0/+1），并在翻转时更新两个计数。"""
        action = key[1]
        old = self._sign_of.get(key, 0)
        total = st["net"]
        new = 1 if total > 0.0 else (-1 if total < 0.0 else 0)
        if new == old:
            return
        if old > 0:
            self._sign_pos[action] -= 1
        elif old < 0:
            self._sign_neg[action] -= 1
        if new > 0:
            self._sign_pos[action] = self._sign_pos.get(action, 0) + 1
        elif new < 0:
            self._sign_neg[action] = self._sign_neg.get(action, 0) + 1
        self._sign_of[key] = new

    def archive(self, key: tuple[str, str]) -> dict | None:
        """把一个活跃个案移进归档（归并吸收它时调用）。不是删除。"""
        st = self._live.pop(key, None)
        if st is None:
            return None
        if key[0] != ALWAYS:
            # ★ 归并会把个案请走 —— 情境计数与符号账都要跟着撤
            #   （否则 try_merge 的两个 O(1) 早退会失准）
            left = self._n_states.get(key[1], 0) - 1
            if left > 0:
                self._n_states[key[1]] = left
            else:
                self._n_states.pop(key[1], None)
            sign = self._sign_of.pop(key, 0)
            if sign > 0:
                self._sign_pos[key[1]] = self._sign_pos.get(key[1], 0) - 1
            elif sign < 0:
                self._sign_neg[key[1]] = self._sign_neg.get(key[1], 0) - 1
            grp = self._by_state.get(key[0])
            if grp is not None:
                grp.discard(key[1])
                if not grp:
                    del self._by_state[key[0]]
        self._archived.append({"key": key, **st})
        return st

    # -- 读 --------------------------------------------------------------
    def view(self, state: str, action: str) -> tuple[float, int, str] | None:
        """更具体的经验优先；**细的样本不够 → 退到粗的（只许细→粗）**。

        返回 `(均益, 样本数, 用的是哪一级)`。

        ★★ 为什么要回退（S11 整合时暴露的真张力）：
            情境一复合（档位 × 天气 × 词 × 自己现在的样子），
            单个情境见过几拍？样本稀到根本凝不出规则。
            可它**不是没经验** —— 经验在更粗的那一层里躺着。
            回退就是“**在见过的近亲里找路**”。
        """
        for i, key in enumerate(ladder(state)):
            if self.condition_blind and key != ALWAYS:
                continue
            st = self._live.get((key, action))
            src = key
            if st is None and self.char_level and i == 1:
                # ★ S23：这一类词没攒够 → 试它的**字层**（`rich+calm+兽*`）。
                #   ⚠️ 折数**不动**（还是 i）—— 它不是"更粗的一级"，
                #      而是**同一粒度的另一种借法**：把同首字的词的经验借来用。
                #      （若把它插进阶梯，后面每一层的折扣都会被多打一级 —— 实测踩过。）
                ck = char_key(state)
                if ck is not None:
                    st = self._live.get((ck, action))
                    if st is not None:
                        src = ck
            if not st or st["n"] == 0:
                continue
            # 最细的那一级要求样本够；退下去的层只要借得到就行
            if i == 0 and st["n"] < self.min_samples:
                continue
            mean = self.mean_of(st)
            return mean * (self.coarse_decay ** i), st["n"], src
        return None

    def doubtful(self, state: str, action: str) -> bool:
        """★ S25：**我可能错了** —— 这个结论值不值得再试一次？

        判据（只对开着 `revalue_on` 的账）：**自愿试过的那些**（干净、无偏）
        与**全部证据**（含选择偏差）**异号**，且干净样本够。
        → 这时「亏」很可能是「**我避开它 → 只剩躲不掉的失败**」造成的，
          不该一票否决 —— **探索权要保留**（评审失败点 3 的对策）。
        """
        if not self.revalue_on:
            return False
        st = self._live.get((state, action))
        if st is None or st.get("w", 0.0) < REVALUE_MIN_FRESH:
            return False
        return _sign(st["wnet"]) * _sign(st["net"]) < 0   # **严格异号**（一正一负，排除 0）

    def mean_of(self, st: dict) -> float:
        """读一个（组）个案：默认用**累计**；`revalue_on` 时让**干净证据**说话（S25）。

        ★ 不开时与原来一字不差（`st["net"] / st["n"]`）。
        ★ 开着时：全部证据（`n`/`net`）**含选择偏差** —— 它避开一个动作后，
          还会去试的场合只剩「躲不掉的那些」。而**自愿试过的那些**（`w`/`wnet`）是无偏的。
          → 两者**异号**时以**干净证据**为准 = **翻案**（旧结论是偏差造成的）。
        """
        if self.revalue_on and st.get("w", 0.0) >= REVALUE_MIN_FRESH:
            # ⚠️ 必须是**严格异号**（`a * b < 0`）—— 用 `_sign(a) != _sign(b)` 会把
            #    「加权恰好为 0」误判成"异号"（实测：那样翻案 2347 次，大半是假的）。
            if _sign(st["wnet"]) * _sign(st["net"]) < 0:
                return st["wnet"] / st["w"]
        return st["net"] / st["n"]

    def live_of(self, action: str) -> dict[str, dict]:
        """某个动作在各情境下的活跃个案（不含 unconditional 键）。"""
        return {s: st for (s, a), st in self._live.items()
                if a == action and s != ALWAYS and st["n"] > 0}

    def live_keys(self) -> list[tuple[str, str]]:
        return list(self._live.keys())

    def case(self, state: str, action: str) -> dict | None:
        """（**只读**）某个个案的原始记录，没有就 None。

        ★ 给验收台的口：要看"这个情境自己攒够样本没有"（细层）、
          或者"粗层的原始均益是多少"，直接读个案 —— 不必（也不该）
          去摸 `_live` 这种内部结构（台子摸私有字段，账本结构改一次就崩一次）。
        ⚠️ 返回的是**账本内部的 dict**，只许看，不许改。
        """
        return self._live.get((state, action))

    def by_state(self) -> dict[str, set[str]]:
        """情境 → 该情境下有活跃个案的动作集合（**只读**：别改这个 dict，更别改里面的 set）。

        ★ S15 增量维护：record 建键时加、archive 请走个案时减 —— 内容与
          `route/index.py` 原来那条"从全部个案重建"的路径**逐字相同**，
          只是不再每拍重算一遍（账每拍都在变 → 那条路径就是长跑变慢的来源之一）。
        """
        return self._by_state

    # -- 多元宇宙：导出 / 注入 --------------------------------------------
    def export_live(self) -> dict:
        """把活跃账导出成一包可跨进程搬动的数据（键 = `state\\x00action`）。

        ★ S86：多元宇宙的原料。一个世界跑完，交出来的就是这一包。
        """
        return {f"{s}\x00{a}": dict(st) for (s, a), st in self._live.items()}

    def import_live(self, rows: dict) -> int:
        """把外面算好的账**注入**成自己的（本体回归的第一步）。返回注入条数。

        ⚠️ 只重建索引，不改语义：`n/ok/bad/net` 原样搬进来，
           `_by_state` / `_sign_*` / `_n_by_action` 跟着重算一遍。
           **这不是学习，是继承** —— 后面每一拍照常按自己的经历记账。
        """
        got = 0
        for k, st in rows.items():
            s, a = k.split("\x00", 1)
            self._live[(s, a)] = {"n": st["n"], "ok": st["ok"],
                                  "bad": st["bad"], "net": st["net"]}
            self._n_by_action[a] = self._n_by_action.get(a, 0) + st["n"]
            if s != ALWAYS:
                self._n_states[a] = self._n_states.get(a, 0) + 1
                self._by_state.setdefault(s, set()).add(a)
            self._track_sign((s, a), self._live[(s, a)])
            got += 1
        return got

    # -- 观测 ------------------------------------------------------------
    @property
    def live_count(self) -> int:
        return len(self._live)

    @property
    def archived_count(self) -> int:
        return len(self._archived)

    # -- 消化 ------------------------------------------------------------
    def archived_items(self) -> list[dict]:
        return list(self._archived)

    def replace_archive(self, rows: list[dict], dropped: int) -> None:
        """消化：用压缩过的归档替掉原件。

        ★★ 这是全文件**唯一**破例的写入 —— 但破的是"归档"，不是"账本"：

            账本（活跃个案 + 元经验结论）仍然只追加；
            `_archived` 是**消化的原料**，不是决策依据（决策从不读它）。

        所以消化**结构上不可能改变行为** —— 它只丢"已经被结论取代的原件"。
        """
        self._archived = list(rows)
        self.digested += dropped

    def snapshot(self) -> dict:
        out = {}
        for (state, action), st in sorted(self._live.items()):
            tag = "（无条件）" if state == ALWAYS else "★条件化"
            out[f"{state}/{action}"] = {
                "n": st["n"], "mean": round(st["net"] / st["n"], 3), "tag": tag,
            }
        return out
