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
DIM_POOL = ("天气", "词", "状态", "档位")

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
    """★ 三层切分（评审要求：**提前定**，否则维度选择会过拟合验证集）。"""
    h = zlib.crc32(key.encode("utf-8")) % 5
    if h == 0:
        return "TEST"
    if h == 1:
        return "VALID"
    return "TRAIN"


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
    head2 = f"  {'维度':<6}{'验证集增益':>12}{'相对不粗化':>14}{'verdict':>10}"
    print(head2)
    scores = {}
    for d in DIM_POOL:
        g = gain_of(node, tr, va, d)
        rel = g - base_g
        v = 1 if rel > 0 else (-1 if rel < 0 else 0)
        scores[d] = (g, rel, v)
        tag = "有用(+1)" if v > 0 else ("有害(−1)" if v < 0 else "**不记**")
        print(f"  {d:<6}{g:>12.1%}{rel:>+14.1%}{tag:>12}")

    best = max(DIM_POOL, key=lambda d: scores[d][1]) if scores else None
    head("③ 判据1：它学出的维度 vs **已知答案**（S52 手工测的靶子）")
    known, note = KNOWN.get(args.action, (None, "（没测过）"))
    print(f"  它选（验证集增益最高）：**{best}**（{scores[best][1]:+.1%}）")
    print(f"  已知答案：**{known}**　（{note}）")
    if known is None:
        print("  ⚠️ 这个动作的已知答案是「都不行」—— 判据改成：**最大值是否 ≤ 0**")
        print(f"     实测最大值 {scores[best][1]:+.1%} → "
              f"{'✓ 对上了（确实都不行）' if scores[best][1] <= 0 else '✗ 没对上'}")
    else:
        print(f"  → {'✓ **对上了**' if best == known else '✗ **没对上**'}")

    head("④ 判据2：**验证集选的维度，在测试集上增益 > 0 吗**（防过拟合验证集）")
    print(f"  {'维度':<6}{'验证集相对':>12}{'测试集相对':>12}")
    for d in DIM_POOL:
        gt = gain_of(node, tr, te, d) - gain_of(node, tr, te, None)
        print(f"  {d:<6}{scores[d][1]:>+12.1%}{gt:>+12.1%}")
    if best is not None:
        te_rel = gain_of(node, tr, te, best) - gain_of(node, tr, te, None)
        print()
        print(f"  验证集上选的是 **{best}**；它在**测试集**上相对不粗化：**{te_rel:+.1%}**")
        print(f"  → {'✓ 测试集上也是正的（不是过拟合验证集）' if te_rel > 0 else '✗ 测试集上不正 → **过拟合验证集**'}")

    head("⑤ 风险一提醒：这一步**不消耗 `rng`**、也不影响 14 台")
    print("  ★ 维度选择是**离线**的（需要评估集）—— 滞后可接受，但要报「重算过几次」")
    print("  ★ 本轮台子只**算**，还没接进内核（内核里没有「选维度」这一步）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
