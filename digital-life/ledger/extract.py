# -*- coding: utf-8 -*-
"""提条件（S29）—— 不再「搬」，只「提」。

### 起因（评审钉的三件事）

用户五条新认知 + S27 实测：**条件一直在账里，是被「归并」搬走了**。
`meta.try_merge` 把情境从 `_live` 搬进 `_book["per_state"]` → `_live` 只剩 `always` → 没原料可拆。

### 这一版严格照评审钉的三件事

| # | 钉子 | 这里怎么落 |
|---|---|---|
| ① | `_book` 只存「**条件 → 动作 → 对/错分布**」，**不存情境** | 本模块产出 `CondNode`：**条件路径 + 对/错分布**，没有情境明细 |
| ② | `_live` **不扫空**（只读不删） | 本模块**只读** `exp.live_keys()` / `case()` —— 一个字节都不写账 |
| ③ | 递归拆分的**停止条件写死**，不能中途调 | 三个模块级常量（下面），**不暴露成参数** |

### 三条停止条件（写死）

    MIN_SAMPLES = 20    样本太少 → 停
    MIN_GAP     = 0.05  这个条件切下去，两边对错比差 < 5% → 停（"不再有显著差异"）
    MIN_GAIN    = 0.02  拆分带来的预测提升 < 2% → 停

⚠️ **条件交互后置**（评审）：**先各自拆**（一个条件一次），
   组合拆会让空间指数爆炸（`lean` + `full` 同时出现）——先跑各自拆，看够不够。

⚠️ 本模块**故意不参与决策**（`nerves` 不认识它）：
   这一刀只证明「**提得出来、且比均值准**」。参与决策是下一刀。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache

MIN_SAMPLES = 20       # = **EXTRACT_MIN_SAMPLES**：树多细（拆分的样本门槛）
MIN_GAP = 0.05
MIN_GAIN = 0.02

# ★ S33（评审）：**两个阈值要分开** ——
#   `MIN_SAMPLES`（= EXTRACT_MIN_SAMPLES）决定**树多细**；
#   `DECIDE_K`（= DECIDE_MIN_SAMPLES）决定**条件在决策里占多重**（贝叶斯收缩强度）。
#   两个目标不同，不该共用一根旋钮 —— 先扫 `DECIDE_K`，不扫 `MIN_SAMPLES`。
DECIDE_K = 20

# ★ S37（评审）：**条件是否决器，不是混合器**
#   证据：`hide` 的分支分布是「**极端并存**」—— 0% / 5% / 90% / 94% / 100%。
#   混合器假设条件"渐进"（混进去是微调）；实际是"否决性"的（要么全对要么全错）。
#   ★ "0% 不是 0.0 的值，是**否决信号**" —— 这才是"对/错"的正确形态。
VETO_RATE = 0.2      # 低于它 → **否决**（【拍的】先跑默认值，别一上来就扫）
BOOST_RATE = 0.9     # 高于它 → **强化**
VETO_VALUE = -1.0    # 否决时返回它 → `choose` 里 mean < 0 → **自动触发 `dead` 一票否决**
BOOST_VALUE = 5.0    # 强化时返回它（【拍的】）


def cond_gate(root: Node, state: str) -> float | None:
    """★ S37：**条件门控** —— 返回 `None`（不参与）/ 否决值 / 强化值。

    ★ 与 `cond_value`（连续混合）的区别：
      混合把「0% 的分支」当成一个**低值去平均** → **稀释信号**；
      门控把「0% 的分支」当成**否决信号** → **保留信号**。
    """
    lf = match(root, state)
    if lf is root or lf.n == 0:
        return None                      # 根 / 没样本 → 不参与
    r = lf.rate
    if r < VETO_RATE:
        return VETO_VALUE                # 否决
    if r > BOOST_RATE:
        return BOOST_VALUE               # 强化
    return None                          # 中间区 → 个案说话

# ★ S32：叶子结论用哪一套映射（为了对照「对数几率有没有进步」）
#   False = 对数几率 log((ok+0.5)/(bad+0.5))　True = 旧的 (rate−0.5)×4
OLD_MAP = False

DIMS = ("档位", "天气", "状态")     # **中间层**维度（先各自拆，不含「词」）

# ★ S35（评审第一步）：**加「词」这一维，但只让它做「叶子」**
#   护栏二：**词不做中间层** —— 只在深度 >= 1 时才允许拿它拆，且**不再往下拆**。
#   护栏三：**词分支只产生「=这个词」一支**，「其余」留给**上一层**（不退回根）。
#   护栏一（精分）：**只对"有信息"的词建分支** —— 由 `split_once` 的 gap/gain 判据自动保证。
WORD_DIM = "词"
#   ⚠️ 必须是 0：**词在同一层就是候选**（和档位/天气/状态并列）——
#      "只做叶子"指的是「**词拆出来的那一支不再往下拆**」，不是「词只能用在深层」。
#      （踩过：设成 1 → 中间层拆不动时，词永远轮不到 → seek 还是 0 层。）
WORD_MIN_DEPTH = 0


@lru_cache(maxsize=200_000)
def _parts_of_cached(state: str) -> tuple[tuple[str, str], ...]:
    """`parts_of` 的**缓存核心**（S68 加的纯加速）。

    ★ 为什么要加：cProfile 实测 `parts_of` 在 4 万拍里被调用 **1,429,877 次**（8.9s），
      占 `extract` 总时间的 **2/3** —— 同一个串被反复解析几十次。
    ★ 为什么可以加：它只由 `state` 决定（纯函数），**返回 tuple（不可变）**。
      ⚠️ 缓存共享 → 调用方**只读**（已逐个查过：全部是 `dict(...)` / `for d,v in` / 列表推导）。
    """
    core, _, flag = state.partition("#")
    ps = core.split("+")
    out: list[tuple[str, str]] = []
    if len(ps) > 0 and ps[0]:
        out.append(("档位", ps[0]))
    if len(ps) > 1 and ps[1]:
        out.append(("天气", ps[1]))
    if len(ps) > 2 and ps[2]:
        # ★ S35 修 bug：**词是由词根组合出来的，里面可能有分隔符** ——
        #   第 3 段起（整段）才是"词"。（踩过：只取 `ps[2]` 会得到"词的一部分"，
        #   如把 `雾霜霜岩雾岩沙` 切成 `雾霜霜` —— 于是"词"这一维全是假分支。）
        out.append(("词", "+".join(ps[2:])))
    if flag:
        out.append(("状态", flag))
    return tuple(out)


def parts_of(state: str) -> list[tuple[str, str]]:
    """把情境拆成**条件的坐标**（认知二说的「元素」）。

        rich+calm+兽果#hungry → [(档位,rich), (天气,calm), (词,兽果), (状态,hungry)]

    ★ S68：走缓存（见 `_parts_of_cached`）。返回**新 list**（每次），
      所以调用方即使改了它也不影响缓存 —— 与原版行为**逐字一致**。
    """
    return list(_parts_of_cached(state))


@dataclass
class Node:
    """一个节点：**条件路径** + 这一路的对/错分布。**没有情境明细**（钉子 ①）。"""
    path: tuple[tuple[str, str], ...] = ()
    ok: int = 0
    bad: int = 0
    dim: str = ""
    value: str = ""
    kids: list["Node"] = field(default_factory=list)
    stopped: str = ""       # 为什么停（可读）

    @property
    def n(self) -> int:
        return self.ok + self.bad

    @property
    def rate(self) -> float:
        """这一路的**对错比**（= 认知一的读数，不是均值）。"""
        return 0.0 if self.n == 0 else self.ok / self.n

    def label(self) -> str:
        return " ← ".join(f"{d}={v}" for d, v in self.path) or "（全部）"


def _rate(rows) -> float:
    ok = sum(r[1] for r in rows)
    bad = sum(r[2] for r in rows)
    return 0.0 if ok + bad == 0 else ok / (ok + bad)


def _majority(rows) -> float:
    """基线的预测精度：**一律猜多数那边**（这就是"扔条件的概率"版本）。"""
    ok = sum(r[1] for r in rows)
    bad = sum(r[2] for r in rows)
    return max(ok, bad) / max(1, ok + bad)


def split_once(rows, allow_word: bool = False) -> dict | None:
    """在一批个案里，找**一个**分得最开的条件（各自拆 —— 不含组合）。

    ★ S35：`allow_word` = 这一层**允不允许**用「词」拆（护栏二：词只做叶子）。

    ★★ S81 纯加速（**不改语义**）：原来有三重浪费 ——
      · `dict(parts_of(state))` 在**每个 dim** 上重算一遍（6 倍）
      · 内层找 `rest` 时又对**全部 rows** 扫一遍（每 value 一次 → O(rows²)）
      · `_rate`/`_majority` 里的 `sum()` 反复重算
    → 现在：`parts` **每个个案只算一次**，两侧按 `dim` **分组索引**，合计**增量累计**。
      实测（240k 拍）：`总扫描量` 770,664 → 见台子读数；语义逐字一致（下面同一套比较）。
    """
    # ★ 预处理：每个个案的「坐标」只解析一次
    parsed = [(dict(parts_of(state)), ok, bad, state) for state, ok, bad in rows]
    # 全局合计（增量累计，不再反复 sum）
    g_ok = 0
    g_bad = 0
    for _p, ok, bad, _s in parsed:
        g_ok += ok
        g_bad += bad
    base_major = max(g_ok, g_bad) / max(1, g_ok + g_bad)

    best = None
    dims = DIMS + ((WORD_DIM,) if allow_word else ())
    for dim in dims:
        # ★ 按 dim 的值分组：**一趟扫完**，且保留原始个案（side/rest 直接用，不再二次扫）
        groups: dict[str, list] = {}
        for p, ok, bad, state in parsed:
            v = p.get(dim)
            if v is None:
                continue
            groups.setdefault(v, []).append((state, ok, bad))
        if len(groups) < 2:
            continue
        # 该 dim 下「有值的」合计（= 全部 side 之和）
        d_ok = 0
        d_bad = 0
        tot: dict[str, list[int]] = {}
        for v, side in groups.items():
            s_ok = 0
            s_bad = 0
            for _st, ok, bad in side:
                s_ok += ok
                s_bad += bad
            tot[v] = [s_ok, s_bad]
            d_ok += s_ok
            d_bad += s_bad
        # 无值的那些（rest 里要算上）
        u_ok = g_ok - d_ok
        u_bad = g_bad - d_bad
        for v, side in groups.items():
            s_ok, s_bad = tot[v]
            r_ok = d_ok - s_ok + u_ok
            r_bad = d_bad - s_bad + u_bad
            n_side = s_ok + s_bad
            n_rest = r_ok + r_bad
            if n_side < MIN_SAMPLES or n_rest < MIN_SAMPLES:
                continue
            a = 0.0 if n_side == 0 else s_ok / n_side
            b = 0.0 if n_rest == 0 else r_ok / n_rest
            gap = abs(a - b)
            # ★ 钉子 ③：停止条件在此生效 —— 差不够，这一刀不值得
            if gap < MIN_GAP:
                continue
            # 预测提升：拆完各猜多数，比"一律猜一个"好多少
            m_side = max(s_ok, s_bad) / max(1, n_side)
            m_rest = max(r_ok, r_bad) / max(1, n_rest)
            gain = ((m_side * n_side + m_rest * n_rest)
                    / max(1, n_side + n_rest)) - base_major
            if gain < MIN_GAIN:
                continue
            if best is None or gap > best["gap"]:
                # ⚠️ 只在**要更新 best 时**才构造 side/rest（一整个 harvest 里至多几次）
                restl = [r for r in rows if dict(parts_of(r[0])).get(dim) != v]
                best = {"dim": dim, "value": v, "gap": gap, "gain": gain,
                        "side": side, "rest": restl}
    return best


def extract(rows, path=(), depth: int = 0) -> Node:
    """**递归拆**（认知四）——三条停止条件写死，越界即停，绝不无限拆。"""
    ok = sum(r[1] for r in rows)
    bad = sum(r[2] for r in rows)
    node = Node(path=path, ok=ok, bad=bad)
    if ok + bad < MIN_SAMPLES:
        node.stopped = f"样本太少（{ok + bad} < {MIN_SAMPLES}）"
        return node
    if depth >= 3:                                   # 硬上限，防意外
        node.stopped = "深度上限（3）"
        return node
    best = split_once(rows, allow_word=(depth >= WORD_MIN_DEPTH))
    if best is None:
        node.stopped = f"没有值得拆的条件（差 < {MIN_GAP:.0%} 或提升 < {MIN_GAIN:.0%}）"
        return node
    my_path = path + ((best["dim"], best["value"]),)
    # ★ 记下**这条分界线本身**（钉子二：匹配时要用它，不是用 path 的显示串）
    node.dim, node.value = best["dim"], best["value"]
    if best["dim"] == WORD_DIM:
        # ★ S35 护栏三：**词分支只产生「=这个词」一支**，「其余」留给**上一层**
        #   （不退回根）—— 于是"没有这个词的个案"和"有这个词的个案"各得其所，不互相污染。
        kid = _leaf_of(best["side"], my_path)
        node.kids.append(kid)
        return node
    # ★ 先各自拆、再往下递归（组合拆后置）
    for label, side in (("=" + best["value"], best["side"]),
                        ("≠" + best["value"], best["rest"])):
        kid = extract(side, my_path + ((label, ""),), depth + 1)
        kid.path = my_path + ((label, ""),)
        node.kids.append(kid)
    return node


def _leaf_of(rows, path) -> Node:
    """把一批个案直接做成叶子（不再往下拆 —— 护栏二：词只做叶子）。"""
    node = Node(path=path, ok=sum(r[1] for r in rows), bad=sum(r[2] for r in rows))
    node.stopped = "词分支（叶子，不再往下拆）"
    return node


def leaves(node: Node) -> list[Node]:
    if not node.kids:
        return [node]
    out: list[Node] = []
    for k in node.kids:
        out.extend(leaves(k))
    return out


def walk(node: Node, indent: int = 0) -> list[str]:
    """把树打成**人话**（条件路径 → 对错比）。"""
    pad = "  " * indent
    lines = [f"{pad}{node.label()}　对/错 {node.ok}/{node.bad}"
             f"（对错比 {node.rate:.0%}）"
             + (f"　— 停：{node.stopped}" if node.stopped else "")]
    for k in node.kids:
        lines.extend(walk(k, indent + 1))
    return lines


def match(root: Node, state: str) -> Node:
    """条件树匹配（★ 钉子二：**逻辑写死**）。

        ① 从当前情境提取特征
        ② 往下走，找匹配的**叶子**
        ③ 匹配多个 → 取**最深**的（走到最深，天然满足 —— "最具体的条件"）
        ④ 这个维度它没有 → **停在这一层**（相当于退回更粗的那一层，最粗就是根）

    ⚠️ 为什么"最深优先"：**防止条件太粗**。若最深那层样本太少，它的结论可能不准 ——
       评审说先按"最深优先"跑，跑完看误匹配率，再考虑"按样本数加权"。
    """
    parts = dict(parts_of(state))
    node = root
    while node.kids:
        got = parts.get(node.dim)
        if got is None:
            return node                      # 这一维它没有 → 停在这一层
        if len(node.kids) == 1:
            # ★ S35：**词分支只有「=这个词」一支** —— 不匹配就**停在这一层**
            #   （= 退回**上一层**，正是护栏三要的"其余各得其所"）
            return node if got != node.value else node.kids[0]
        node = node.kids[0] if got == node.value else node.kids[1]
    return node


def is_root(root: Node, state: str) -> bool:
    """★ S34 护栏（评审）：**只匹配到根 = 没有可分的条件** → 它不该参与混合。

    ★ 为什么：根节点的结论就是"整体对错比" = **和概率版一模一样** ——
      把它混进个案里**不带来任何信息，只稀释**（`seek` 0 层，它就是在这种情形下被稀释的）。
    ★ 评审的顺序：**先做这道闸**（便宜、不改维度、不改建树），
      修完才知道"混合本身有没有问题"，也才知道"条件质量"占多大权重。
    """
    return match(root, state) is root


def cond_value(root: Node, state: str) -> float | None:
    """★ S31（评审钉子二）：叶子结论 = **对数几率**，不再是拍的 `(rate−0.5)×4`。

        value = log((ok + 0.5) / (bad + 0.5))

    ★ 为什么换掉那个拍的映射：
      · **无 scale 参数**（少了"为什么是 4 不是 2"这种拍出来的数）；
      · 概率的**标准映射**，与下一步的贝叶斯收缩天然兼容；
      · `+0.5` 平滑 —— 否则 `ok=0` 或 `bad=0` 时会爆。
    ★ 钉子三：**只改叶子结论，不动 `view` 的接口** —— 值域变化在这里内部消化。
    """
    lf = match(root, state)
    if lf is None or lf.n == 0:
        return None
    if OLD_MAP:
        return (lf.rate - 0.5) * 4.0          # ★ S32 对照臂：旧映射（值域 [-2, +2]）
    return math.log((lf.ok + 0.5) / (lf.bad + 0.5))


def harvest(exp, action: str) -> Node | None:
    """★ 从账里**读**出个案（**只读不删** —— 钉子 ②）→ 提条件。

    ⚠️ 不写账、不归档、不动 `_live`。归并（`try_merge`）那套「搬」不在这里。
    """
    rows = []
    for (state, act) in exp.live_keys():
        if act != action:
            continue
        if state == "always" or state.startswith("问:") or state.startswith("答:"):
            continue
        if state.endswith("*"):                     # 字层是 S23 的事
            continue
        st = exp.case(state, act)
        if st is None:
            continue
        rows.append((state, st.get("ok", 0), st.get("bad", 0)))
    if not rows:
        return None
    return extract(rows)
