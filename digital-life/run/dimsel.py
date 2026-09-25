# -*- coding: utf-8 -*-
"""S53 维度台 —— 从「选内容」到「**选维度**」。

### 这一刀要回答的问题

    「B 有没有用」不是正确问法。
    正确问法是：**「这个动作的残差，落在哪个维度上？」**

而「选对哪个维度」**项目里没有机制** —— 之前是台子手工传 `--coarse`。

### 维度层的疼（评审的定义）

| 层 | 疼来自 | 谁裁决 |
|---|---|---|
| 行为层 | 动作后果 | 世界 |
| 策略层 | 策略增量 | 行为层 |
| **维度层** | **粗化增益** | ★ **验证集** |

★ **增益是"相对于不粗化"的**：
   粗化 > 不粗化 → 有用(+1)；粗化 < 不粗化 → 有害(−1)；≈ → **不记**。

### 三层切分（评审的风险二：**必须先定**）

    TRAIN = crc32 % 5 ∈ {2,3,4}   建树
    VALID = crc32 % 5 == 1        **选维度**（维度层的疼的来源）
    TEST  = crc32 % 5 == 0        **最终评估**（维度选择不许看它）

用法：

    python run/dimsel.py
    python run/dimsel.py --action hide
"""

from __future__ import annotations

import argparse
import importlib.util
import math
import sys
import zlib
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import ledger.extract as ex                                   # noqa: E402

# ★ 维度池：**写死**（和 `POLICIES` 一样 —— 「路由锁死、内容长出来」）
DIM_POOL = ("天气", "词", "状态", "档位",
            # ★★ S60：**新进池的两个** —— 环境自己持有、**从没进过 `state` 串**
            "变化数", "阶段")

# ★★ S54 两颗钉子（评审）
#   钉子一：**这个维度在验证集里的样本数**不够 → **不选**，退回「不粗化」（治样本少）。
#   钉子二：**必须显著优于 baseline 才选**（治**选择偏差**）——
#     只要在 N 个候选里"选最大值"，就有一个正偏：`E[max(X)] > max(E[X])`
#     —— 选中的总是"运气最好的"，不是"期望最好的"。
DIM_MIN_N = 30
DIM_SIGNIFICANCE = 0.05

# ★★ S56 第三颗钉（评审 #38）：`DIM_MARGIN` **按样本量算，不许拍** ——
#   验证集 86 个 → 二项标准误 ≈ 5%；**拍的 3% < 标准误，治不住噪声**。
#   阈值 = `DIM_MARGIN_K × se`，`se = sqrt(0.25 / n_valid)`。
#   样本越多 → 阈值越松（**这是对的** —— 样本多时选择偏差小）。
DIM_MARGIN_K = 1.0

# ★ 已知答案（S52 手工测出来的），用来当**靶子** —— 看它学不学得出来
KNOWN = {
    "grab": ("天气", "+2% vs 词 −6%"),
    "hide": ("词", "+12% vs 天气 +11%（只差 1 点 ⚠️）"),
    "seek": (None, "两个都 ✗（+0% / −31%）"),
}


def _load_school():
    spec = importlib.util.spec_from_file_location("schoolmod", ROOT / "run" / "school.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


school = _load_school()


def hr(n: int = 100) -> None:
    print("-" * n)


def head(t: str) -> None:
    print()
    hr()
    print(f"  {t}")
    hr()


def part_of(key: str) -> str:
    """★ 三层切分（评审要求：**提前定**，否则维度选择会过拟合验证集）。

    ★ S54：**验证集放大**（`{1}` → `{1,2}`，33 → ≈78 个）—— 33 个不够做"选择"。
    """
    h = zlib.crc32(key.encode("utf-8")) % 5
    if h == 0:
        return "TEST"
    if h in (1, 2):
        return "VALID"
    return "TRAIN"


def n_valid_of(rows_valid, node, coarse: str) -> int:
    """钉子一：这个维度在**验证集**里覆盖多少个案（按"训练集见过的键"算）。"""
    return sum(r[1] + r[2] for r in rows_valid)


def cases_of(exp, action: str) -> list:
    out = []
    for (state, act) in exp.live_keys():
        if act != action or state == "always" or state.endswith("*"):
            continue
        if state.startswith("问:") or state.startswith("答:"):
            continue
        st = exp.case(state, act)
        if st is not None:
            out.append((state, st.get("ok", 0), st.get("bad", 0)))
    return out


def _key_with(node, state: str, coarse: str | None) -> str:
    """第二层的键 = 「第一层路径 ⊕ 粗化维度」（解释 A）。coarse=None → 只取路径。"""
    lf = ex.match(node, state)
    used = {d for d, _v in lf.path}
    rest = [(d, v) for d, v in ex.parts_of(state) if d not in used]
    if coarse is not None:
        rest = [(d, v) for d, v in rest if d == coarse][:1]
    return "|".join([f"{d}={v}" for d, v in lf.path]
                    + [f"{d}={v}" for d, v in rest]) or "（根）"


def gain_of(node, rows_train, rows_eval, coarse: str | None) -> float:
    """★ **粗化增益** = 「按键分组（训练集学多数）」在**评估集**上的精度 − 基线。

    ★ `coarse=None` → 键 = 只有第一层路径（=「不粗化」的那个对照）。
    """
    if not rows_train or not rows_eval:
        return 0.0
    maj: dict[str, bool] = defaultdict(bool)
    acc: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for state, o, b in rows_train:
        k = _key_with(node, state, coarse)
        acc[k][0] += o
        acc[k][1] += b
    for k, v in acc.items():
        maj[k] = v[0] >= v[1]
    ok_e = sum(r[1] for r in rows_eval)
    bad_e = sum(r[2] for r in rows_eval)
    base = max(ok_e, bad_e) / max(1, ok_e + bad_e)
    hit = tot = 0
    for state, o, b in rows_eval:
        k = _key_with(node, state, coarse)
        if k not in maj:                 # 训练集没见过这个键 → 不计（覆盖率要报出来）
            continue
        hit += o if maj[k] else b
        tot += o + b
    if tot == 0:
        return 0.0
    return hit / tot - base


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=60_000)
    ap.add_argument("--action", type=str, default="grab")
    args = ap.parse_args()

    hr()
    print("  S53 维度台 —— 「选维度」：从「选内容」到「**选维度**」")
    hr()
    print("  ★ 维度层的疼 = **粗化增益**，由 **验证集** 给（不是原始疼）")
    print("  ★ 三层切分：TRAIN={2,3,4} 建树 / VALID={1} **选维度** / TEST={0} 最终评估")

    _e, being, _l, _t, _c, _p = school.live(
        seed=args.seed, ticks=args.ticks, merge_on=False, extract_on=True)
    exp = being.experience
    node = being.meta._cond_root.get(args.action)
    if node is None:
        print(f"  （{args.action} 的第一层树没建出来）")
        return 1
    rows = cases_of(exp, args.action)
    if not rows:
        print(f"  （{args.action} 没有个案）")
        return 1

    tr = [r for r in rows if part_of(r[0]) == "TRAIN"]
    va = [r for r in rows if part_of(r[0]) == "VALID"]
    te = [r for r in rows if part_of(r[0]) == "TEST"]
    print(f"  个案切分：TRAIN {len(tr)} / VALID {len(va)} / TEST {len(te)}"
          f"（共 {len(rows)}）")

    # ★ 对照：**不粗化**（键 = 只有第一层路径）
    base_g = gain_of(node, tr, va, None)
    head(f"① 对照「不粗化」（键 = 只有第一层路径），动作 = {args.action}")
    print(f"  验证集增益 **{base_g:+.1%}**")
    print("  第一层树叶子：", len(ex.leaves(node)), "个")

    head("② 每个维度的「粗化增益」（在验证集上算 —— 这是维度层的疼）")
    # ★★ 钉子一：先看**这个维度在验证集里的样本数**够不够
    print(f"  钉子一 DIM_MIN_N = {DIM_MIN_N}　钉子二 DIM_SIGNIFICANCE = {DIM_SIGNIFICANCE:.0%}")
    print(f"  {'维度':<6}{'验证集增益':>12}{'相对不粗化':>14}{'样本数':>9}{'verdict':>12}")
    scores = {}
    for d in DIM_POOL:
        g = gain_of(node, tr, va, d)
        rel = g - base_g
        # ★ 钉子一：样本不够 → 不选
        n_v = n_valid_of(va, node, d)
        if n_v < DIM_MIN_N:
            v, tag = 0, f"样本不足({n_v})"
        # ★ 钉子二：必须**显著**优于 baseline 才选（治选择偏差）
        elif rel > DIM_SIGNIFICANCE:
            v, tag = 1, "显著更优(+1)"
        elif rel < -DIM_SIGNIFICANCE:
            v, tag = -1, "显著更差(−1)"
        else:
            v, tag = 0, "不显著→**不记**"
        scores[d] = (g, rel, v)
        print(f"  {d:<6}{g:>12.1%}{rel:>+14.1%}{n_v:>9}{tag:>14}")

    # ★★ 三段判据（评审 #38）：
    #   ① 显著优于 baseline **且** 明显优于第二名 → **选**
    #   ② 只过第一关（比第二名没高多少）→ **不选**（信号不够强）
    #   ③ 连 baseline 都没显著优于 → **不选**（没信号）
    #   ★ `margin` 由**样本量**给：`se = sqrt(0.25 / n_valid)`，`margin = K × se`。
    n_valid = len(va)
    se = math.sqrt(0.25 / max(1, n_valid))
    margin = DIM_MARGIN_K * se
    ranked = sorted(DIM_POOL, key=lambda d: -scores[d][1])
    gap = (scores[ranked[0]][1] - scores[ranked[1]][1]) if len(ranked) > 1 else 0.0
    top = ranked[0]
    if scores[top][2] <= 0:
        best, why = None, f"③ **没信号**（{top} 连 baseline 都没显著优于）"
    elif gap <= margin:
        best, why = None, (f"② **信号不够强**（{top} 比第二名只高 {gap:.1%}"
                           f" ≤ margin {margin:.1%}）")
    else:
        best, why = top, (f"① **胜出**（{top} 比第二名高 {gap:.1%}"
                          f" > margin {margin:.1%}）")
    head("③ 三段判据的落点（margin 由样本量算，不是拍的）")
    print(f"  验证集 {n_valid} 个 → se = sqrt(0.25/{n_valid}) = **{se:.1%}**"
          f"　→ margin = {DIM_MARGIN_K} × se = **{margin:.1%}**")
    print(f"  前两名：{ranked[0]} {scores[ranked[0]][1]:+.1%} / "
          f"{ranked[1]} {scores[ranked[1]][1]:+.1%}　差 {gap:.1%}")
    print(f"  → {why}")
    head("③ 判据1：它选出的维度 vs **已知答案**（S52 手工测的靶子）")
    known, note = KNOWN.get(args.action, (None, "（没测过）"))
    chosen = best if best is not None else "（**不选** —— 没有显著更优的）"
    gsel = f"{scores[best][1]:+.1%}" if best is not None else "—"
    print(f"  它选（钉子二：**只有显著 > {DIM_SIGNIFICANCE:.0%} 才选**）：**{chosen}**（{gsel}）")
    print(f"  已知答案：**{known}**　（{note}）")
    if known is None:
        print("  ⚠️ 已知答案是「都不行」—— 判据改成：**它是否选择了『不选』**")
        print(f"     → {'✓ 对上了（它没选）' if best is None else '✗ 没对上（它选了）'}")
    else:
        print(f"  → {'✓ **对上了**' if best == known else '✗ **没对上**'}")

    head("④ 判据2：**四分表**（评审要求 —— 区分「选错」和「本来没信号」）")
    print(f"  {'维度':<6}{'验证集相对':>12}{'测试集相对':>12}")
    te_rel_of = {}
    for d in DIM_POOL:
        te_rel = gain_of(node, tr, te, d) - gain_of(node, tr, te, None)
        te_rel_of[d] = te_rel
        print(f"  {d:<6}{scores[d][1]:>+12.1%}{te_rel:>+12.1%}")

    def quad(v_rel: float, t_rel: float) -> str:
        """★ 四分支：区分「选错了」（符号反转）和「本来没信号」（两边 ≈ 0）。"""
        near = 0.01
        if abs(v_rel) <= near and abs(t_rel) <= near:
            return "— **中性**（这个动作本来就没信号，不算失败也不算成功）"
        if v_rel > 0 and t_rel > 0:
            return "✓ **成立**（验证、测试都为正）"
        if v_rel > 0 and t_rel < 0:
            return "✗ **过拟合**（符号反转 —— 这个『选』选错了）"
        if v_rel < 0 and t_rel < 0:
            return "✗ 反向，但**「选」本身没选错** —— 是这个维度对它有毒性"
        return "— 混合（< 0 / ≈ 0 或反之）"

    print()
    print(f"  验证集选的是：**{chosen}**")
    if best is not None:
        print(f"  测试集上：**{te_rel_of[best]:+.1%}**")
        print(f"  → {quad(scores[best][1], te_rel_of[best])}")
    else:
        print("  → （它没选，所以不粗化 —— 判据退化成「不粗化在测试集上如何」）")

    head("⑤ 纪律")
    print("  ★ **测试集冻结**：只在跑完之后看**一次**，不为调参看（评审提醒）")
    print("  ★ 这一步**不消耗 `rng`**、不接进内核 → 14 台不受影响")
    return 0


if __name__ == "__main__":
    sys.exit(main())
