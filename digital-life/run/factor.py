# -*- coding: utf-8 -*-
"""S24 情境因子 —— 让元经验长出「类别」这一维。

### 病（S22 / S23 量出来的）

元经验恒为 **4 条**：`MetaLedger._book` 的键是**动作**，一个动作最多一条。
S23 的字层只在它的**上游**分流（收进的情境数砍半），**没有让它变多**。

### 方子（评审给的）

    _book[action]  →  _book[(action, factor)]

`factor` = 情境的「**处境**」：它自己的状态 + 天气，**不含词**（那是 S23 的活）。

    rich+calm+兽果#full      → full
    rich+danger+兽果#hungry  → hungry+danger
    rich+calm+兽果           → any

★ 因子与字层**正交**：字层管「**东西**像不像」（`兽*`），因子管「**处境**像不像」（`hungry+danger`）。
★ 只从 `state` 提取一次 —— **禁自我级联**（旧架构 §25.2：放行会一小时裂出碎桶）。

### 判据（三条缺一不可 —— **第三条才是这台子存在的理由**）

    R1 曲线再涨（12 万拍，80% 往上）
    R2 拔掉就回落（factor_on=False → 掉回 80% 以下）
    R3 **元经验条数从 4 往上走** ← S23 让条数不变，S24 必须让它变；不变就是没做成

★ 风险（评审点出的，这台子自己带对照）：**因子粒度太粗会误截**（和字层同一个病根）——
  所以 R1+R2 是一对：**差大 = 因子有效；差小 = 因子没用**。

用法：

    python run/factor.py
    python run/factor.py --ticks 200000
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


def _load_school():
    spec = importlib.util.spec_from_file_location("schoolmod", ROOT / "run" / "school.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


school = _load_school()

from core.rand import Rand                                # noqa: E402
from ledger.experience import factor_of                   # noqa: E402

TICKS = 120_000


def hr(n: int = 100) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def factors_in(being) -> Counter:
    """它把元经验分成了哪些「类别」（`(动作, 因子)` 的因子那一半）。"""
    return Counter(f for (_a, f) in being.meta._book) if being.meta.factor_on else Counter()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=TICKS)
    args = ap.parse_args()

    hr()
    print("  S24 情境因子 —— 让元经验长出「类别」这一维")
    hr()
    print("  病：S22/S23 都量到元经验恒为 4 条（`_book` 的键是动作，一个动作最多一条）")
    print("  方子：键换成 `(动作, 因子)` —— 因子 = 它自己的状态 + 天气（**不含词**）")
    print("  ★ 因子与字层正交：字层管「东西像不像」，因子管「处境像不像」")

    head(f"① 两臂（seed={args.seed}，各 {args.ticks:,} 拍　★ 两臂都带字层）")
    arms = {"甲 字层+因子": True, "乙 只字层（基线）": False}
    res = {}
    for name, fo in arms.items():
        env, being, lex, tb, curve, paper = school.live(
            seed=args.seed, ticks=args.ticks, char_level=True, factor_on=fo)
        res[name] = (being, lex, curve, paper)
    print(f"  {'臂':<17}{'末了分':>9}{'元经验':>8}{'类别数':>8}{'模式C':>9}"
          f"{'精确':>9}{'收进个案':>10}{'活跃个案':>10}")
    for name, (being, _lex, curve, _paper) in res.items():
        fs = factors_in(being)
        mt = being.meta
        tot = mt.mode_exact + mt.mode_abstract
        print(f"  {name:<17}{curve[-1][1]:>9.0%}{mt.count:>8}{len(fs):>8}"
              f"{mt.mode_abstract:>9}{mt.mode_exact:>9}{mt.subsumed:>10}"
              f"{being.experience.live_count:>10}")
        if tot:
            print(f"      → **模式 C（抽象独立作答）占比 {mt.mode_abstract / tot:.0%}**"
                  f"　（对照：精确 {mt.mode_exact / tot:.0%}）")

    b_a, lex_a, curve_a, paper_a = res["甲 字层+因子"]
    b_b, lex_b, curve_b, paper_b = res["乙 只字层（基线）"]
    gap = curve_a[-1][1] - curve_b[-1][1]

    head("② ★ 它长出来的「类别」（元经验的第二维 —— 这就是抽象的下一层）")
    fs_a = factors_in(b_a)
    if not fs_a:
        print("  （一个类别都没有 —— 因子没长出来？）")
    for f, n in fs_a.most_common(12):
        print(f"  {f:<22} 有 {n} 条元经验")
    print(f"  （共 {len(fs_a)} 个类别；元经验 {b_a.meta.count} 条）")

    head("③ 判据（R1+R2 是一对；**R3 才是这台子存在的理由**）")
    # ★ 误截对照（评审点出的风险一）：因子粒度太粗会被平均掉 ——
    #   所以看的是「带因子 vs 不带因子」的差，不是绝对分。
    r1 = curve_a[-1][1] > curve_b[-1][1]
    r2 = gap >= 0.03
    r3 = b_a.meta.count >= 15           # ★ 阶段一：条数**保持**（机制没变，不是让它变多）
    r5 = b_a.meta.mode_abstract > 0     # ★★ 模式 C 真的被用上了（抽象被当第一手判断）
    a1 = school.live(seed=args.seed, ticks=20_000, char_level=True, factor_on=True)[4][-1][1]
    a2 = school.live(seed=args.seed, ticks=20_000, char_level=True, factor_on=True)[4][-1][1]
    r4 = a1 == a2
    checks = [
        ("R1 ★ 曲线**再涨**（基线 = 只字层 80%）",
         r1, f"甲 {curve_a[-1][1]:.0%} vs 乙 {curve_b[-1][1]:.0%}　差 {gap:+.0%}"),
        ("R2 ★★ **拔掉就回落**（对照 —— 差大 = 因子有效，差小 = 因子没用）",
         r2, f"差 {gap:+.0%}（门槛 3%）"),
        ("R3 ★ 元经验条数**保持在 21 上下**（阶段一不改机制）",
         r3, f"甲 {b_a.meta.count} 条 vs 乙 {b_b.meta.count} 条"),
        ("R4 同 seed 逐字复现", r4, "两次末了分一致"),
        ("R5 ★★★ **模式 C 使用率 > 0**（抽象独立作答真的发生了）",
         r5, f"抽象独立作答 {b_a.meta.mode_abstract} 次"
             f"（精确 {b_a.meta.mode_exact} 次）"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    print()
    if not r3 or not r5:
        print("  ★★ **抽象层没被真正用上（或条数变了）—— 阶段一没做成。**")
        print("     别改考法：R3/R5 就是阶段一存在的理由（评审原话）。")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
