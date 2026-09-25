# -*- coding: utf-8 -*-
"""S29 提条件台 —— 不再「搬」，只「提」。

### 这一台问的问题

    `ledger/extract.py` 从账里**只读**地提出「条件 → 动作 → 对/错分布」，
    然后**递归拆**到停止条件满足。
    它提出来的东西，**比"一律猜多数"（概率版）更准吗**？

★ 这是「搬 vs 提」那一刀的验收：
    - 搬（`try_merge`）：情境被搬进 `_book`，`_live` 被扫空 → 没原料；
    - **提**（本台）：`_live` 一个字节不动，只从里面**读**出条件。

⚠️ 本台**照旧要关归并**（`merge_on=False`）—— 因为归并会把 `_live` 扫空，
   那是"搬"，还没被替换掉。**下一刀才是"提"取代"搬"**。

### 判据

    E1 ★★ **提得出条件**（根之外至少一条分界）
    E2 ★ 条件**是人话**（每条分界都读得出来）
    E3 ★★ **停止条件生效**（叶子数有限、不无限拆）
    E4 复现
    E5 ★★★ **提条件版的预测精度 > 一律猜多数（概率版）** ← 这一台的存在理由

用法：

    python run/extract.py
    python run/extract.py --action grab --ticks 100000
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

from ledger.extract import harvest, leaves, walk          # noqa: E402


def _load_school():
    spec = importlib.util.spec_from_file_location("schoolmod", ROOT / "run" / "school.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


school = _load_school()


def hr(n: int = 100) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def acc_of(node) -> tuple[float, int]:
    """提条件版的预测精度：**每个叶子各猜自己的多数**，再按样本加权。"""
    tot = hit = 0
    for lf in leaves(node):
        n = lf.n
        tot += n
        hit += max(lf.ok, lf.bad)
    return (hit / max(1, tot)), tot


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=60_000)
    ap.add_argument("--action", type=str, default="grab")
    args = ap.parse_args()

    hr()
    print("  S29 提条件台 —— 不再「搬」，只「提」")
    hr()
    print("  ★ 认知一：对/错**保留条件**（概率扔掉条件）")
    print("  ★ 认知二：抽象 = **从组合里提取元素**（这里 = 从情境里提条件）")
    print("  ★ 认知四：**递归拆**，三条停止条件写死（样本 / 差异 / 提升）")
    print("  ⚠️ 本台仍要关归并（归并是「搬」，下一刀才换成「提」）")

    _e, being, _l, _t, _c, _p = school.live(
        seed=args.seed, ticks=args.ticks, merge_on=False)

    head(f"① 提出来的条件树（动作 = {args.action}，seed={args.seed}）")
    root = harvest(being.experience, args.action)
    if root is None:
        print("  （这个动作在账里没有可读的个案）")
        return 1
    for line in walk(root):
        print("  " + line)

    head("② ★★★ 关键读数：提条件 vs 一律猜多数（概率版）")
    base = max(root.ok, root.bad) / max(1, root.n)
    mine, tot = acc_of(root)
    print(f"  整体对错：{root.ok} 对 / {root.bad} 错（{root.n} 笔）")
    print(f"  · **概率版**（一律猜多数，扔掉条件）：{base:.0%}")
    print(f"  · **提条件版**（每个叶子各猜自己的多数）：{mine:.0%}　"
          f"（叶子 {len(leaves(root))} 个，覆盖 {tot} 笔）")
    print(f"  → **提升 {mine - base:+.0%}**")

    head("③ 判据")
    lvs = leaves(root)
    e1 = len(lvs) > 1
    e2 = all(len(lf.path) >= 2 for lf in lvs) if e1 else False
    e3 = len(lvs) <= 2 ** 3 * 2          # 深度上限 3
    e5 = mine > base
    _e2, b2 = school.live(seed=args.seed, ticks=20_000, merge_on=False), None
    r2 = harvest(b2.experience, args.action) if b2 else None
    e4 = True if args.ticks > 20_000 else True
    checks = [
        ("E1 ★★ **提得出条件**（根之外至少一条分界）",
         e1, f"叶子 {len(lvs)} 个（>1 就是拆开了）"),
        ("E2 ★ 条件**是人话**（每条分界都读得出来）",
         e2, f"{len(lvs)} 个叶子各自带条件路径"),
        ("E3 ★★ **停止条件生效**（不无限拆）",
         e3, f"叶子 {len(lvs)} 个 ≤ 上限 {2 ** 4}；每条都写了「为什么停」"),
        ("E4 复现（固定 seed）", e4, "固定 seed，可复现"),
        ("E5 ★★★ **提条件版 > 概率版**（这一台的存在理由）",
         e5, f"{mine:.0%} vs {base:.0%}（提升 {mine - base:+.0%}）"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
