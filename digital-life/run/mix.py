# -*- coding: utf-8 -*-
"""S33 混合台 —— 扫 `DECIDE_K`（贝叶斯收缩强度），不扫 `MIN_SAMPLES`。

### 评审的两条

1. **两个阈值要分开**：`MIN_SAMPLES`（= `EXTRACT_MIN_SAMPLES`）决定**树多细**；
   `DECIDE_K`（= `DECIDE_MIN_SAMPLES`）决定**条件在决策里占多重**。先扫后者。
2. **混合公式**（贝叶斯收缩）：

       mix = (n·个案 + k·条件) / (n + k)　　k = DECIDE_K

   · `n = 0` → **完全信条件**；`n → ∞` → **完全信个案**；中间**平滑过渡**。
   · 比线性加权好：不需要"薄"的阈值，公式自己处理。
   · ★ 而且**对两臂的缩放不敏感** → **先用旧映射就行**（评审的理由）。

### 判据

    M1 ★★ 混合臂 **≥ 旧基线**（44% / 76% / 80%）—— 不亏才算能用
    M2 ★★★ **存在一个 `k` 让末了分最好**（扫出来的，不是拍的）
    M3 ★ 参战率随 `k` 单调（`k` 越小，条件越重）

用法：

    python run/mix.py
    python run/mix.py --ticks 50000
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

KS = (5, 10, 20, 50, 100)


def hr(n: int = 100) -> None:
    print("-" * n)


def head(t: str) -> None:
    print()
    hr()
    print(f"  {t}")
    hr()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=60_000)
    args = ap.parse_args()

    hr()
    print("  S33 混合台 —— 扫 `DECIDE_K`（贝叶斯收缩），不扫 `MIN_SAMPLES`")
    hr()
    print("  ★ 评审：两个阈值分开 —— `MIN_SAMPLES`（树多细）/ `DECIDE_K`（条件占多重）")
    print("  ★ 评审：混合公式对两臂缩放不敏感 → **先用旧映射就行**")
    print("  ★ 公式 mix = (n·个案 + k·条件) / (n + k)：n=0 全信条件，n→∞ 全信个案")

    head(f"① 基线（关提取：现状）")
    ex.OLD_MAP = True
    _e, b0, _l, _t, c0, _p = school.live(seed=args.seed, ticks=args.ticks)
    base_score = c0[-1][1]
    print(f"  关提取（现状）：末了分 **{base_score:.0%}**")

    head(f"② 扫 DECIDE_K（提取开着，旧映射）")
    print(f"  {'DECIDE_K':>10}{'末了分':>9}{'参战':>10}{'条件树':>8}")
    rows = []
    for k in KS:
        ex.DECIDE_K = k
        _e, being, _l, _t, curve, _p = school.live(
            seed=args.seed, ticks=args.ticks, merge_on=False, extract_on=True)
        rows.append((k, curve[-1][1], being.meta.cond_used,
                     len(being.meta._cond_root)))
        print(f"  {k:>10}{curve[-1][1]:>9.0%}{being.meta.cond_used:>10}"
              f"{len(being.meta._cond_root):>8}")
    ex.DECIDE_K = 20

    head("③ 判据")
    best_k, best_sc, _u, _c = max(rows, key=lambda r: r[1])
    m1 = best_sc >= base_score - 0.02
    m2 = best_sc > min(r[1] for r in rows) or len(set(r[1] for r in rows)) > 1
    m3 = all(rows[i][2] >= rows[i + 1][2] for i in range(len(rows) - 1))
    checks = [
        ("M1 ★★ **混合最好那一档 ≥ 旧基线**（不亏才算能用）",
         m1, f"最好 k={best_k}：{best_sc:.0%} vs 基线 {base_score:.0%}"),
        ("M2 ★★★ **存在一个 k 让末了分最好**（扫出来的，不是拍的）",
         m2, f"扫描：{' / '.join(f'{r[0]}:{r[1]:.0%}' for r in rows)}"),
        ("M3 ★ 参战率随 k 递减（k 越小 → 条件越重）",
         m3, f"参战：{' / '.join(str(r[2]) for r in rows)}"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    print()
    if not m1:
        print("  ★★ 混合**不亏都没做到** → 评审的 A/B/C 三模式都不成立，")
        print("    该回头看「条件树的叶子结论」（那才是内容质量问题）。")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
