# -*- coding: utf-8 -*-
"""S40 策略层诊断 —— 71% < 72% 的那 1 个点，是 A 还是 B？

### 评审要的三个数

1. **策略分布**（cold 之后，三种各选了多少次）
   · 90% 选 `plain` → 它在学「plain 最好」，只是还不够（**A**）
   · 接近均匀    → **它没学到差异，策略层没起作用**
2. **策略层的对/错比**（三种各自的 ok_rate）
   · `plain` 最高 / `mix` 居中 / `gate` 最低 → **它应该学到「plain 优先」**
   · 三者差不多 → **信号太弱，学不动**
3. **策略层的条件树深度**（加条件树能不能拆出东西）
   · 能拆 → **A**（加条件树会涨）
   · 拆不出 → **B**（本来就没有"mix/gate 更好的条件"）

★ 三个数决定：下一刀是「**加条件树**」还是「**先把策略层样本攒够**」。

★ **不用改内核**：策略账的键就是 `(情境, 用策略)` ——
  和 `extract.harvest(exp, action)` 的接口**天然吻合**（把"用策略"当 action 看待）。

用法：

    python run/policy_diag.py
    python run/policy_diag.py --ticks 120000
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from collections import Counter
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
    print("  S40 策略层诊断 —— 71% < 72% 的那 1 个点，是 A（学得慢）还是 B（本来没有）？")
    hr()
    print("  ★ 诊断法（评审）：策略分布 / 三种的对错比 / 条件树能不能拆")
    print("  ★ **不改内核**：策略账的键就是 `(情境, 用策略)`，与 `harvest` 接口天然吻合")

    _e, being, _l, _t, _c, _p = school.live(
        seed=args.seed, ticks=args.ticks, merge_on=False, extract_on=True)
    pexp = being.policy_exp

    head("① 策略分布（它各选了多少次 —— 这是「有没有在学」的第一个信号）")
    by_pol: Counter = Counter()
    ok_by: dict[str, list[int]] = {}
    for (state, pol) in pexp.live_keys():
        if state.startswith("用:"):
            continue
        by_pol[pol] += 1
        st = pexp.case(state, pol)
        if st is not None:
            ok_by.setdefault(pol, [0, 0])[0] += st.get("ok", 0)
            ok_by.setdefault(pol, [0, 0])[1] += st.get("bad", 0)
    total = sum(by_pol.values()) or 1
    print(f"  {'策略':<10}{'情境数':>8}{'占比':>8}")
    for pol, n in by_pol.most_common():
        print(f"  {pol:<10}{n:>8}{n / total:>8.0%}")

    head("② 三种策略的对错比（它该不该学到「plain 优先」）")
    print(f"  {'策略':<10}{'对':>9}{'错':>9}{'对错比':>9}")
    rates = {}
    for pol in sorted(ok_by):
        o, b = ok_by[pol]
        rates[pol] = o / max(1, o + b)
        print(f"  {pol:<10}{o:>9}{b:>9}{rates[pol]:>9.0%}")

    head("③ 策略层的条件树（能不能拆出「什么条件下用哪个」）")
    print(f"  {'策略':<10}{'深度':>6}{'叶子':>6}{'停因':<34}")
    for pol in ("plain", "mix", "gate"):
        root = ex.harvest(pexp, pol)
        if root is None:
            print(f"  {pol:<10}{'—':>6}{'—':>6}  账里没有这个策略的个案")
            continue
        lvs = ex.leaves(root)
        print(f"  {pol:<10}{depth(root):>6}{len(lvs):>6}  {root.stopped[:32]}")

    head("④ 判据（A 还是 B）")
    plain_share = by_pol.get("plain", 0) / total
    spread = (max(rates.values()) - min(rates.values())) if rates else 0.0
    tree_ok = False
    for pol in ("mix", "gate"):
        r = ex.harvest(pexp, pol)
        if r is not None and r.kids:
            tree_ok = True
    a_learn = plain_share >= 0.6                       # 明显偏向 plain → 它在学（只是慢）
    b_weak = spread < 0.03                             # 三者差不多 → 信号太弱
    checks = [
        ("① 策略分布在**偏向 plain**（它在学「plain 最好」，只是慢）",
         a_learn, f"plain 占 {plain_share:.0%}"),
        ("② 三种对错比**有明显差**（信号够强）",
         not b_weak, f"最高 − 最低 = {spread:+.0%}"
                     f"（{'太弱，学不动' if b_weak else '够强'}）"),
        ("③ 策略层**能拆出条件树**（→ A：加条件树会涨）",
         tree_ok, "见上面 ③"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    print()
    if a_learn and tree_ok and not b_weak:
        print("  → **A：它在学，只是慢** → 下一刀：给策略层加条件树（带三条护栏）")
    elif b_weak:
        print("  → **B：三种策略的差异太小** → 策略层信号弱，加条件树也没用；")
        print("     接受「策略层 ≈ 基线」，转去别的方向（评审说这同样有价值）。")
    else:
        print("  → **混合情形**：按上面三个数逐条判，别一刀切。")
    return 0


if __name__ == "__main__":
    main()
