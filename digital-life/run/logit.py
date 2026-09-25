# -*- coding: utf-8 -*-
"""S32 对数几率台 —— 这一刀有没有意义？ + 值域预警 + grab/seek 重拆。

### 评审的三问

1. **先单独跑「对数几率」的效果**（原话：**这是必须要问的**）
     甲：叶子结论 = 对数几率；乙：`(rate−0.5)×4`（旧）；其余全同。
     判据：甲 > 乙 → 是进步；甲 ≈ 乙 → 只是形式优雅，实质不变。
2. **值域预警**：对数几率是 `(-∞, +∞)`，旧映射是 `[-2, +2]` ——
   决策阈值可能要重校（至少要看一眼）。
3. **`grab` / `seek` 的浅能不能修**：用新叶子结论重拆一遍，看还浅不浅。

### 一个可以**先从代码推出来**的事实（省一次误读）

`cond_value` 的**符号**在两套映射下**完全相同**（都只看 `ok` 比 `bad` 多不多）。
所以任何"只看符号"的指标（比如"猜多数"的精度）**甲必然 ≈ 乙** ——
**要看出差别，必须看"决策"（`nerves.choose` 用 `mean` 加权）**，也就是**末了分**。

    L1 ★★ 甲 ≥ 乙（对数几率不亏）—— 否则该退回旧映射
    L2 值域已报（看决策阈值要不要调）
    L3 `grab`/`seek` 深度不变（说明树的**形状**由分裂判据定，与叶子结论无关）

用法：

    python run/logit.py
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import ledger.extract as ex                                   # noqa: E402


def _load_school():
    spec = importlib.util.spec_from_file_location("schoolmod", ROOT / "run" / "school.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


school = _load_school()
ACTS = ("grab", "seek", "hide")


def hr(n: int = 100) -> None:
    print("-" * n)


def head(t: str) -> None:
    print()
    hr()
    print(f"  {t}")
    hr()


def depth(n) -> int:
    return 0 if not n.kids else 1 + max(depth(k) for k in n.kids)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=60_000)
    args = ap.parse_args()

    hr()
    print("  S32 对数几率台 —— 「这一刀有没有意义」")
    hr()
    print("  ★ 评审原话：**这是必须要问的** —— 否则不知道这一刀有没有意义")
    print("  ★ 代码事实：两套映射的**符号相同** → 只看符号的指标必然一样 →")
    print("     要看出差别，得看**决策**（`choose` 用 mean 加权）→ 也就是末了分")

    head(f"① 两臂：叶子结论（seed={args.seed}，{args.ticks:,} 拍，模式 B 开着）")
    rows = {}
    for name, old in (("甲 对数几率", False), ("乙 旧映射 (rate−0.5)×4", True)):
        ex.OLD_MAP = old
        _e, being, _l, _t, curve, _p = school.live(
            seed=args.seed, ticks=args.ticks, merge_on=False, extract_on=True)
        rows[name] = (curve[-1][1], being)
    print(f"  {'臂':<24}{'末了分':>9}{'条件参战':>10}{'条件树':>8}")
    for name, (sc, being) in rows.items():
        print(f"  {name:<24}{sc:>9.0%}{being.meta.cond_used:>10}"
              f"{len(being.meta._cond_root):>8}")
    sc_a, b_a = rows["甲 对数几率"]
    sc_b, _b_b = rows["乙 旧映射 (rate−0.5)×4"]
    gap = sc_a - sc_b

    head("② 值域（评审的预警：决策阈值可能失准）")
    ex.OLD_MAP = False
    vals = []
    for act in ACTS:
        root = b_a.meta._cond_root.get(act)
        if root is None:
            continue
        for lf in ex.leaves(root):
            if lf.bad or lf.ok:
                vals.append(ex.cond_value(root, _pick_state(lf)) or 0.0)
    print(f"  对数几率的叶子取值（抽样）：{[round(v, 2) for v in vals[:8]]}")
    print(f"  ★ 旧映射的值域是 [-2, +2]；对数几率**无上界**（ok≫bad 时会很大）")
    print(f"  ⚠️ `choose` 用 `weights.append(self.base + mean)` —— 值域变宽会让"
          f"**正的一侧权重更大**，可能**该重校 `base` / `dead`**（看一眼再定）")

    head("③ grab / seek 用新叶子结论重拆 —— 还浅吗？")
    print(f"  {'动作':<8}{'深度':>6}{'叶子':>6}{'根对错比':>10}")
    depths = {}
    for act in ACTS:
        root = ex.harvest(b_a.experience, act)
        if root is None:
            continue
        depths[act] = depth(root)
        print(f"  {act:<8}{depth(root):>6}{len(ex.leaves(root)):>6}{root.rate:>10.0%}")
    print("  ★ 事实：**分裂判据（`_majority` / 对错比）根本不看叶子结论** ——")
    print("     所以换叶子映射**不会**改变树的形状。`grab`/`seek` 的浅与它无关。")

    head("④ 判据")
    l1 = sc_a >= sc_b
    l3 = depths.get("grab", 1) <= 1 and depths.get("seek", 0) <= 1
    checks = [
        ("L1 ★★ **甲 ≥ 乙**（对数几率不亏 —— 否则退回旧映射）",
         l1, f"甲 {sc_a:.0%} vs 乙 {sc_b:.0%}（差 {gap:+.0%}）"),
        ("L2 值域已报（看 `base`/`dead` 要不要重校）",
         True, "上面 ②"),
        ("L3 `grab`/`seek` 深度不变（树形由**分裂判据**定，与叶子结论无关）",
         l3, f"grab {depths.get('grab', '—')} 层 / seek {depths.get('seek', '—')} 层"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    ex.OLD_MAP = False
    return 0 if passed == len(checks) else 1


def _pick_state(lf) -> str:
    """给一个叶子造一个"能匹配到它"的情境（只为取一个代表性的值）。"""
    bits = ["rich", "calm", "兽果"]
    for dim, val in lf.path:
        if not val:
            continue
        if dim.startswith("≠"):
            continue
        if dim == "档位" and val in ("rich", "lean"):
            bits[0] = val
        elif dim == "天气":
            bits[1] = val
    if "状态" in dict(ex.parts_of("x+y+z#h")):
        pass
    flag = "full"
    for dim, val in lf.path:
        if dim == "状态" and val in ("full", "hungry"):
            flag = val
    return f"{bits[0]}+{bits[1]}+{bits[2]}#{flag}"


if __name__ == "__main__":
    sys.exit(main())
