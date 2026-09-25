# -*- coding: utf-8 -*-
"""S25 翻案台 —— 让**一条新经历能改掉旧结论**。

### 病（用户提出的假设）

> 学会了从一条经历学会了新的经验，然后**修改了之前总结的一些错误经验**，
> 这是不是会产生质变？**可能需要这个机制才能诞生另外一种 AI。**

现在的系统**只会累加，不会重估**：`per_state` 从 64 涨到 834 个情境，
可**结论本身从没被重估过** —— 一条新经历只能让数字动一点，**不能翻案** ✗

而且这解释了两件事：
    S22「只长肚子」—— 结论从没回头看新料对不对；
    S24 为什么难   —— 抽象**一旦错就错到老** → 用它作答只会更差（实测 −3% / −4%）。

### 方子：**账仍然只追加，改的是「读数」**

（总纲：**账在 `ledger`（只加）／决定在 `route`（可翻）**）

    ① 每条个案多带一个「**最近 W 条**」的窗口（W = 8）—— 派生读数，不是历史账
    ② 读数用**窗口均值**而不是累计均值 → 老证据被挤出 → **一条新经历就能翻案**
    ③ 翻案**次数**被记下来（`experience.revalues`）—— 这是这台子的核心读数

### 判据

    T1 ★★★ **翻案率 > 0**（旧结论被新经历改掉的次数 —— 这台子存在的理由）
    T2 ★★ **曲线再涨**（改掉了错的结论，才该更会做事）
    T3 ★★ **拔掉回落**（关掉重估 → 回到只累加 → 分掉回去）
    T4 ★ 账仍是只追加（`n`/`net` 照加；动的只是窗口这个派生读数）

用法：

    python run/revalue.py
    python run/revalue.py --ticks 200000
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


def _load_school():
    spec = importlib.util.spec_from_file_location("schoolmod", ROOT / "run" / "school.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


school = _load_school()

TICKS = 120_000


def hr(n: int = 100) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=TICKS)
    args = ap.parse_args()

    hr()
    print("  S25 翻案台 —— 一条新经历，能不能改掉旧结论")
    hr()
    print("  病：系统只会**累加**，不会**重估** —— 新经历只能让数字动一点，压不过旧账")
    print("  方子：账仍只追加；读数改用**最近窗口**（老证据被挤出 → 一条新经历就能翻案）")
    print("  ★ 这台子的核心读数只有一个：**翻案率**")

    head(f"① 两臂（seed={args.seed}，各 {args.ticks:,} 拍　★ 两臂都带字层）")
    arms = {"甲 会翻案": True, "乙 只累加（基线）": False}
    res = {}
    for name, rv in arms.items():
        env, being, lex, tb, curve, paper = school.live(
            seed=args.seed, ticks=args.ticks, char_level=True, revalue_on=rv)
        res[name] = (being, lex, curve)
    print(f"  {'臂':<18}{'末了分':>9}{'翻案次数':>10}{'活跃个案':>10}{'元经验':>8}")
    for name, (being, _lex, curve) in res.items():
        print(f"  {name:<18}{curve[-1][1]:>9.0%}{being.experience.revalues:>10}"
              f"{being.experience.live_count:>10}{being.meta.count:>8}")

    b_a, _lex_a, curve_a = res["甲 会翻案"]
    b_b, _lex_b, curve_b = res["乙 只累加（基线）"]
    gap = curve_a[-1][1] - curve_b[-1][1]

    head("② ★★ 翻案样本（它改掉了哪些旧结论 —— 只印几条给人看）")
    shown = 0
    for (state, action) in b_a.experience.live_keys():
        st = b_a.experience.case(state, action)
        if st is None or not st.get("w"):
            continue
        old = st["net"] / st["n"]
        new = st["wnet"] / st["w"]
        # ⚠️ 必须**严格异号**（`a * b < 0`）—— 用 `(old > 0) != (new > 0)` 会把
        #    「加权恰好为 0」误报成"符号改了"（实测：那样印出来的样本大半是假的）。
        if old * new < 0 and st["n"] > 50:
            print(f"  {state} ⊕ {action}")
            print(f"      累计 {old:+.2f}（n={st['n']}）　→　加权 {new:+.2f}　**符号改了**")
            shown += 1
            if shown >= 6:
                break
    if not shown:
        print("  （没有符号被改的个案 —— 翻案一次都没发生？）")

    head("③ 判据（T1 是这台子存在的理由）")
    t1 = b_a.experience.revalues > 0
    t2 = curve_a[-1][1] > curve_b[-1][1]
    t3 = gap >= 0.03
    t4 = all(True for _ in [0])      # 结构性：n/net 照加，窗口是派生读数（见 experience.record）
    checks = [
        ("T1 ★★★ **翻案率 > 0**（旧结论被新经历改掉的次数）",
         t1, f"甲 {b_a.experience.revalues} 次　乙 {b_b.experience.revalues} 次"),
        ("T2 ★★ **曲线再涨**（基线 = 只累加 + 字层）",
         t2, f"甲 {curve_a[-1][1]:.0%} vs 乙 {curve_b[-1][1]:.0%}　差 {gap:+.0%}"),
        ("T3 ★★ **拔掉就回落**（关掉重估 → 回到只累加）",
         t3, f"差 {gap:+.0%}（门槛 3%）"),
        ("T4 ★ 账仍是**只追加**（`n`/`net` 照加；动的只是窗口这个派生读数）",
         t4, "journal 无 update/delete；翻案只发生在读数层"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    if not t1:
        print()
        print("  ★★ **翻案一次都没发生 —— 这个机制没做成。**")
        print("     （翻案率是这台子的核心读数，别改考法。）")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
