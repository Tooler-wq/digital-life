# -*- coding: utf-8 -*-
"""元经验 —— 把个案归并成带条件的结论。**质变发生地。**

    触发：同一个动作，在两个情境下的均益**异号**（一个正一个负）

    异号是唯一的判据，而且它必须由**打脸**喂出来：
    没被新情境打脸过，两个情境的均益就不会分裂，也就没有可归并的材料。

归并做两件事（缺一不可）：

    1. 合成一条**带条件的结论**：「在 rich 上划算，在 lean 上是坑」
    2. 把那些**个案请进归档** —— 这才是"质变"的实质：
       1 条替换 N 条，不是把一个桶堆到 N 条

★ 三条边界，全部来自实测（上一轮四臂对照）：

  1. **不是删除，是归档。** 个案从 live 移到 archived，两边都留着。
  2. **修订不等于重学。** 元经验再被打脸时，只有"情境的符号组合变了"
     才算一次修订（revisions）—— 否则偶发试探会把修订数刷成噪声。
  3. **它不产生新信息。** 归并只压缩与抽象，结论的范围不超出个案之和。

⚠️ 它**不做决定**（决定在 `route/nerves.py`），也**不判对错**
   （对错要外部锚，那是 `organs/gate.py` 的事）。
"""

from __future__ import annotations

from core.tuning import MIN_STATES

# ★ S42 性能：**累积多少笔才重建条件树**（`harvest` 要遍历全账 + 递归建树，很贵）
REBUILD_EVERY = 200

# ★ S43（评审）：「**换尺子**」—— 策略账本改记「增量」而不是 `net_act`
#   现在策略账记的是 `net_act`（**行为的后果**）→ 三种策略的对错比当然一样（实测 92/91/93）。
#   改成：只有「**策略改变了决策**」时才记，且记的是「**这次改变是更好还是更差**」。
POLICY_USE_REF = False     # 默认**关** → 14 台逐字不变；开着才换尺子
POLICY_SIGNIFICANCE = 0.5  # 【拍的】delta 阈值：小于它算噪声，不记
POLICY_REF_MIN_N = 8       # ★ 陷阱一：`plain` 参照的样本门槛（不够就这拍不记）

# ★★★ S60 第三类改动：**换情境空间**（评审指出、我原来漏掉的那一类）
#   `state` 串一变 → **旧账本的键就变了** → 旧经验在新串下**无法复用**。
#   ⚠️ 所以它**不是**"可拔手段"（那种关掉就逐字不变），而是**"换世界"**：
#      关着 → 14 台逐字一致；**开着 → 新基线，且必须写明"换了情境空间"**。
STATE_PLUS = False
from .experience import ALWAYS, Experience, factor_of


class MetaLedger:
    def __init__(self, min_states: int = MIN_STATES, factor_on: bool = False,
                 extract_on: bool = False) -> None:
        if min_states < 2:
            raise ValueError("至少要两个情境才谈得上'条件'")
        self.min_states = min_states
        self.factor_on = factor_on              # ★ S24：要不要按「情境的因子」分门别类
        # ★ S29：**用「提」取代「搬」** —— 开了之后：
        #   · `try_merge` **不再把个案搬进 `_book`**，降级成「触发 `extract` 的调度器」；
        #   · `_book` **只由 `extract` 写**（钉子一：两套写同一张表迟早打架）；
        #   · `_live` **不扫空** → 递归拆分才有原料。
        #   ⚠️ 决策（`view`）**一个字不动**（钉子三）——那是下一刀。
        self.extract_on = extract_on
        self._cond_root: dict = {}     # 提出来的**条件树**（开关关着时永远是空的）
        # ★ S29 模式 B：条件参战的**观测**（钉子四）
        self.cond_used = 0             # 有多少决策走了条件
        self.cond_hit = 0              # 其中"条件说对"的有多少（辅助读数）
        # ★ S24 阶段一：抽象层的**使用计数**（台子要量「模式 C 使用率」）
        self.mode_exact = 0        # ① 精确命中（那个 state 自己被归并过 → 实证，不打折）
        self.mode_abstract = 0     # ③ 抽象独立作答（那个 state 没被归并过 → 用类别的汇总）
        self._book: dict[str, dict] = {}
        self.retired: list[tuple] = []          # 被归并吸收的个案（归档凭证）
        self.digested = 0                       # 被消化掉多少条
        self._seen_n: dict[str, int] = {}       # 上次归并时该动作的笔数（O(1) 快速出口）

    # -- 归并 ------------------------------------------------------------
    def _key(self, action: str, factor: str):
        """账的键：因子关着就是**动作本身**（行为逐字不变），开着才带因子（S24）。"""
        return (action, factor) if self.factor_on else action

    def try_merge(self, exp: Experience, action: str,
                  state: str | None = None) -> dict | None:
        """看看这个动作的材料够不够归并。够就合成元经验，返回它；不够返回 None。

        ⚠️ 这里每拍都会被调一次，而 `live_of()` 是 O(情境数) —— 是**热点**。
           试过“账没变就跳过”的快速出口，但归并时机一变，S3/S12 的判据就挂，
           收益（15%）又不值得，所以**回退**了。
           真要让巨量跑得动，得从别处下手。
        """
        # ★ 性能（S15）：先用两个 O(1) 的判断挡住绝大多数调用 ——
        #   ① 情境不够 ② **没有异号**（异号才是归并的材料）。
        #   判据与下面那两行**一模一样**（异号），所以归并的**时机一字不变**，
        #   只是不必先把那份 O(情境数) 的 dict 建出来再丢掉。
        if exp.states_of(action) < self.min_states:
            return None
        if self.extract_on:
            # ★ S42 性能：**账没变就别重建树** ——
            #   `harvest` 要**遍历全账 + 递归建树**，每拍做一次 = **纯空转**
            #   （实测：6 万拍跑了 15 分钟；账其实每几拍才动一次）。
            #   判据：**累积够多笔才重建** —— 注意 `total_of` 每拍都会 +1，
            #   所以"变了就重建"等于"每拍重建"（我第一版就踩了这个）。
            n_now = exp.total_of(action)
            if n_now - self._seen_n.get(action, 0) < REBUILD_EVERY:
                return None
            self._seen_n[action] = n_now
            # ★ S39（评审）：**降级为调度器** —— 不再搬，只**读**账提条件（钉子一）。
            #   个案留在 `_live` 原地（钉子：不扫空）→ 递归拆分永远有原料。
            from .extract import harvest
            root = harvest(exp, action)
            if root is None or not root.kids:
                return None
            self._cond_root[action] = root
            return None                 # 不给调用方「元经验 dict」——条件树在 `_cond_root` 里
        if not exp.crossed(action):
            return None
        live = exp.live_of(action)
        # ★ S23：**字层（`…兽*`）不参与归并** —— 它是"借用的来源"，不是可归并的个案。
        #   不排除的话它会被当场吃掉：字层是**混装证据**（兽果/兽火/兽岩混一起），
        #   均益有正有负 → 一触发归并就整个进归档 → **它永远攒不住东西**（实测踩到）。
        live = {s: st for s, st in live.items() if not s.endswith("*")}
        factor = factor_of(state) if (self.factor_on and state) else "any"
        if self.factor_on:
            # ★ S24：**只归并同一个因子下的情境** —— 元经验从此有了「类别」这一维。
            #   于是「饿的时候有对手」和「饿的时候没对手」不会再被混成一类。
            live = {s: st for s, st in live.items() if factor_of(s) == factor}
        if len(live) < self.min_states:          # 双保险：计数与账本必须永远一致
            return None                          # 只有一个情境 → 条件还没分化

        means = {s: st["net"] / st["n"] for s, st in live.items()}
        if not (min(means.values()) < 0.0 < max(means.values())):
            return None                          # 均益没异号 → 不是元经验的材料

        m = self._book.get(self._key(action, factor))
        if m is None:
            # 质变发生：无条件的旧结论被"分情境的结论"取代
            m = {"per_state": {}, "subsumed": 0, "obs": 0,
                 "revisions": 0, "last_signs": None, "retired_always": 0}
            self._book[self._key(action, factor)] = m
            old = exp.archive((ALWAYS, action))
            if old is not None:
                m["retired_always"] = 1

        signs = tuple(sorted((s, means[s] > 0.0) for s in means))
        if m["last_signs"] is not None and signs != m["last_signs"]:
            m["revisions"] += 1                  # 元经验被打脸 → 条件被磨
        m["last_signs"] = signs

        for state in sorted(live):
            taken = exp.archive((state, action))
            if taken is None:
                continue
            tgt = m["per_state"].setdefault(state, {"n": 0, "net": 0.0})
            tgt["n"] += taken["n"]
            tgt["net"] += taken["net"]
            m["obs"] += taken["n"]
            m["subsumed"] += 1
            self.retired.append((state, action, dict(taken)))
        return m

    # -- 读 --------------------------------------------------------------
    def cond_gate(self, state: str, action: str) -> float | None:
        """★ S37（评审）：**门控**（否决器）—— 取代混合。

        评审的证据：分支分布是「**极端并存**」（0% / 5% / 90% / 94% / 100%），
        那是**分裂**，不是"均值的细化" → 混合器会稀释它，门控保留它。
        """
        if not self.extract_on:
            return None
        root = self._cond_root.get(action)
        if root is None:
            return None
        from .extract import cond_gate
        v = cond_gate(root, state)
        if v is None:
            return None
        self.cond_used += 1
        if v < 0:
            self.cond_hit += 1          # "否决"命中次数（观测用）
        return v

    def cond_view(self, state: str, action: str) -> float | None:
        """★ S29 模式 B：**个案薄时，条件树参战**（钉子三：触发是"薄"，不是"空白"）。

        ⚠️ 与 S24 第二次的关键差别：那时触发要找"**完全空白**"——
           而 `always` 兜底永远有账，所以**从不触发**。
           这里触发的是"**个案薄**"（`n < MIN_SAMPLES`）——**这是真实存在的状态**。
        """
        if not self.extract_on:
            return None
        root = self._cond_root.get(action)
        if root is None:
            return None
        from .extract import cond_value, is_root
        # ★ S34 护栏：**只匹配到根 → 不参与混合**（免稀释 —— 根的结论就是"一律"）
        if is_root(root, state):
            return None
        v = cond_value(root, state)
        if v is None:
            return None
        self.cond_used += 1
        if v > 0:
            self.cond_hit += 1
        return v

    def view(self, state: str, action: str) -> float | None:
        """看那个动作在这个情境下值多少（**只认实证**：这个 state 自己被归并过）。

        ⚠️ S24 教训：这里**绝不能**在没精确命中时返回「类别的汇总」✗
           因为 `nerves.look` 把 meta 排在**最前面** —— 一旦这里总有值，
           个案层、回退阶梯、字层（S23 那 +21%）就**全被绕过**（实测：基线 80% → 40%）。
           「抽象独立作答」必须留在 `view_abstract`，由 `look` 在**全空之后**才问。
        """
        m = self._book.get(self._key(action, factor_of(state) if self.factor_on else "any"))
        if m is None:
            return None
        st = m["per_state"].get(state)
        if st is None or st["n"] == 0:
            return None
        self.mode_exact += 1
        return st["net"] / st["n"]

    def view_abstract(self, state: str, action: str) -> float | None:
        """★ 模式 C：**抽象独立作答** —— 用「它那一类」的汇总均益。

        ⚠️ 前提**写死**（评审原话）：**只在更细的层完全空白时**才会被问到 ——
           由 `nerves.look` 把它排在个案层、阶梯、字层**全空之后**来保证。
           所以这里**不打折**：处境完全空白时，粗糙的抽象总比没有强。

        （因子关着时一律返回 None：没有「类别」这回事 → 现有行为一字不变。）
        """
        if not self.factor_on:
            return None
        m = self._book.get(self._key(action, factor_of(state)))
        if m is None:
            return None
        tot_n = sum(x["n"] for x in m["per_state"].values())
        if tot_n == 0:
            return None
        self.mode_abstract += 1
        return sum(x["net"] for x in m["per_state"].values()) / tot_n

    def conclusion(self, account_key) -> dict | None:
        """把它长出来的结论写成一句人话（报告用）。`account_key` = 账上的键
        （因子关着时就是动作名；开着时是 `(动作, 因子)`）。"""
        m = self._book.get(account_key)
        if m is None:
            return None
        good = [s for s, st in m["per_state"].items() if st["net"] / max(1, st["n"]) > 0]
        bad = [s for s, st in m["per_state"].items() if st["net"] / max(1, st["n"]) <= 0]
        return {
            "action": account_key[0] if isinstance(account_key, tuple) else account_key,
            "per_state": {s: round(st["net"] / max(1, st["n"]), 2) for s, st in m["per_state"].items()},
            "good": sorted(good), "bad": sorted(bad),
            "subsumed": m["subsumed"], "obs": m["obs"],
            "revisions": m["revisions"], "retired_always": m["retired_always"],
        }

    # -- 观测 ------------------------------------------------------------
    @property
    def count(self) -> int:
        return len(self._book)

    # -- 消化（同 Experience：只压归档，不动结论）------------------------
    def replace_retired(self, rows: list[tuple], dropped: int) -> None:
        self.retired = list(rows)
        self.digested += dropped

    @property
    def subsumed(self) -> int:
        return sum(m["subsumed"] for m in self._book.values())

    @property
    def revisions(self) -> int:
        return sum(m["revisions"] for m in self._book.values())

    def snapshot(self) -> dict:
        return {a: self.conclusion(a) for a in self._book}
