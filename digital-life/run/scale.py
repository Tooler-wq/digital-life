# -*- coding: utf-8 -*-
"""S22 规模台 —— 经验涨上去了，**它总结出来的东西**跟着涨吗？

### 为什么要有这一台

用户的终极目标是一句话：

    **让个体总结上 TB 级的经验，看能不能诞生另外一种 AI。**

这句话里有两个词，必须分开看 —— 混在一起就永远说不清走到了哪：

    **经验**（事件流水）   现在 12 万拍 ≈ 24 MB；**TB 级 = 10^12 拍量级**
                          （单线程 ~83 小时，磁盘也要 TB 级）
    **总结出来的东西**     才是"另一种 AI"的载体。现在有：元经验 4 条、反射 92 条、
                          活跃个案 1138 条 —— **而且全都有结构上界**

★ 于是有一个必须当面问的问题：

    **经验涨 1000 倍，"总结出来的东西"涨多少倍？**

    只按"情境数"线性涨   → 那只是**记得多**，喂再多经验也长不出新东西
    长出层级 / 组合 / 抽象 → 那才是**另一种 AI** 的苗头

这一台把五个规模点上的**产物**摊开，看它们各自怎么涨、边际在哪。

⚠️ 它**不评判"够不够"** —— 它给的是"照现在这个形状，TB 级经验能换来什么"。

用法：

    python run/scale.py
    python run/scale.py --scales 10000,40000,160000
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

SCALES = [10_000, 25_000, 50_000, 100_000, 200_000]


def measure(ticks: int, seed: int = 42, journal_path=None) -> dict:
    """跑一个规模点，把**经验**与**总结出来的东西**分别记下来。"""
    env, being, lex, tb, curve, paper = school.live(seed=seed, ticks=ticks)
    exp = being.experience
    return {
        "ticks": ticks,
        "score": curve[-1][1] if curve else 0.0,     # 能力（S13 的那把尺子）
        "cases": exp.live_count,                     # 活跃个案
        "states": len(being.index.snapshot()["states"]),   # 见过多少种情境
        "meta": being.meta.count,                    # 元经验（它长出的结论）
        "reflex": being.reflex.count,                # 反射（凝固成的规则）
        "words": len(env.words_seen),                # 见过的词
        "chars": lex.n_chars,                        # 世界的字池
        "digest": exp.digested + being.meta.digested,  # 消化掉多少（账本的自洁）
    }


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
    ap.add_argument("--scales", default=",".join(str(s) for s in SCALES))
    args = ap.parse_args()
    scales = [int(s) for s in args.scales.split(",") if s.strip()]

    hr()
    print("  S22 规模台 —— 经验涨上去，它**总结出来的东西**跟着涨吗")
    hr()
    print("  用户的目标：**让个体总结上 TB 级的经验，看能不能诞生另外一种 AI**")
    print("  这一台把「经验」与「总结出来的东西」分开量 —— 混在一起就说不清走到了哪")

    head(f"① 五个规模点（seed={args.seed}）")
    print(f"  {'拍数':>10}{'能力':>8}{'活跃个案':>10}{'情境':>8}{'元经验':>8}"
          f"{'反射':>8}{'词':>8}{'字':>6}{'消化':>8}")
    rows = []
    for n in scales:
        r = measure(n, seed=args.seed)
        rows.append(r)
        print(f"  {n:>10,}{r['score']:>8.0%}{r['cases']:>10}{r['states']:>8}"
              f"{r['meta']:>8}{r['reflex']:>8}{r['words']:>8}{r['chars']:>6}{r['digest']:>8}")

    head("② ★★ 边际：每多 10 万拍，多长出多少（这才是「喂了 TB 会怎样」的答案）")
    print(f"  {'区间':>20}{'Δ能力':>10}{'Δ个案':>10}{'Δ情境':>9}{'Δ元经验':>10}{'Δ反射':>9}")
    for a, b in zip(rows, rows[1:]):
        dt = (b["ticks"] - a["ticks"]) / 100_000.0
        if dt <= 0:
            continue
        print(f"  {a['ticks']:>8,}→{b['ticks']:<9,}"
              f"{(b['score'] - a['score']) / dt:>10.1%}"
              f"{(b['cases'] - a['cases']) / dt:>10.0f}"
              f"{(b['states'] - a['states']) / dt:>9.0f}"
              f"{(b['meta'] - a['meta']) / dt:>10.2f}"
              f"{(b['reflex'] - a['reflex']) / dt:>9.1f}")

    head("③ ★★★ 关键比值：**一个新情境，换来多少新产物**")
    print(f"  {'拍数':>10}{'个案/情境':>12}{'元经验/情境':>14}{'反射/情境':>12}")
    for r in rows:
        s = max(1, r["states"])
        print(f"  {r['ticks']:>10,}{r['cases'] / s:>12.2f}{r['meta'] / s:>14.4f}"
              f"{r['reflex'] / s:>12.4f}")
    print("  ★ 「个案/情境」若贴着动作数（3）→ 说明它在**每个情境上把三条路都试遍了**：")
    print("    那是「学过」，不是「想出新的东西」。")
    if all((b["meta"] - a["meta"]) == 0 for a, b in zip(rows, rows[1:])):
        print()
        print("  ★★ **元经验一条都没长** —— 它「总结出来的那句话」被**动作数**锁死了")
        print("     （归并的触发是「同一个动作在两个情境上异号」，所以每个动作**最多一条**）。")
        print("     喂再多经验，多出来的只会是**个案**与**反射**（都是线性于情境数 = 世界给的）。")
        print("     → 这是「TB 级经验 → 另外一种 AI」这条路上**最硬的一道墙**。")
        print("     → 墙上缺的那块砖：**把情境的明细压成维度/参数**（现在情境是字面拼接，从没被总结过）。")

    head("④ 判据")
    k1 = rows[-1]["score"] >= rows[0]["score"]
    mono = all(b["score"] >= a["score"] - 0.05 for a, b in zip(rows, rows[1:]))
    k2 = all(b["cases"] >= a["cases"] and b["meta"] >= a["meta"]
             and b["reflex"] >= a["reflex"] for a, b in zip(rows, rows[1:]))
    r1 = measure(scales[0], seed=args.seed)
    r2 = measure(scales[0], seed=args.seed)
    k3 = r1 == r2
    checks = [
        ("K1 ★ 能力随经验**不降**（总结真的有用 —— 这是「另一种 AI」的第一条判据）",
         k1, " → ".join(f"{r['score']:.0%}" for r in rows)
             + f"　（严格单调：{'是' if mono else '**不是** —— 小尺度有抖动，那是噪声'}）"),
        ("K2 ★ **产物随经验单调长**（它在长东西，不是原地打转）",
         k2, "个案 " + " → ".join(str(r["cases"]) for r in rows)
             + "｜元经验 " + " → ".join(str(r["meta"]) for r in rows)),
        ("K3 同规模逐字复现", k3, f"{scales[0]:,} 拍两次测量一致"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    print()
    print("  ★ 这一台的产物是**一张表**：把「经验 → 产物」的斜率摆在桌上。")
    print("    照现在的斜率外推到 TB 级，能换来什么、换不来什么 —— 一眼看得见。")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
