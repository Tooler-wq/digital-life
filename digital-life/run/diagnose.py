# -*- coding: utf-8 -*-
"""S21 能力诊断 —— 把那 30~40% 的失分**切开看**。

### 为什么要有这一台

S13 立起了唯一那把量"个体强不强"的尺子：**能力曲线**（固定考卷，32% → 59%）。
可它只报一个**总数** —— 没人问过：**考不到的那些分，到底是什么？**

    是"没学过"（情境太新，账上没这条）？
    还是"学过但选错"（决策规则的问题）？
    还是"根本不可辨"（最优动作依赖它看不见的东西）？
    还是"它压根不疼"（法则最优与次优都正收益 → 没动力换 —— S5 记过这一条）？

**不问清这个，就没法让它更强** —— 只能瞎调参数。

### 这一台怎么切

对考卷里每一道题，做三件事（**只读**）：

    ① 看法则的真最优（`best_actions`，个体看不到）
    ② 看**它心里的期望**（对三个动作各算一次 `nerves.look`）
    ③ 看它的**选择分布**（采样若干次 —— `choose` 是随机加权的）

然后按"笃定程度"分类：

    **笃定对**   每次都选对            —— 真会
    **摇摆**     有时候对有时候错      —— 探索噪声 / 平局（不全是缺陷）
    **笃定错**   每次都选错            —— **这才是真缺陷**

★ 再把"笃定错"的那些题按维度摊开（档位 / 天气 / 自身状态 / 词）——
  它弱在哪一块，一眼就看出来。

⚠️ 这是一台**诊断台**：它给的是读数与定位，**不设"必须达标"的判据**
   （除了复现与机制健全性）。它的产物是"下一步该修哪里"。

用法：

    python run/diagnose.py
    python run/diagnose.py --ticks 200000
"""

from __future__ import annotations

import argparse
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

import importlib.util                                # noqa: E402

from core.rand import Rand                            # noqa: E402
from world.actions import ACTIONS                     # noqa: E402


def _load_school():
    spec = importlib.util.spec_from_file_location("schoolmod", ROOT / "run" / "school.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


school = _load_school()

SAMPLES = 24            # 每道题采样多少次（看它笃定还是摇摆）


def dissect(being, paper, lex) -> dict:
    """逐题解剖考卷。只读 —— 但会动 `nerves._picked`（那只用于报告）。"""
    from world.weather import best_actions

    rng = Rand(20240925)                      # 固定骰子 → 诊断可复现
    rows = []
    for env_state, weather, word, flag in paper:
        state = f"{env_state}+{weather}+{word}#{flag}"
        best = best_actions(weather, env_state, word, lex)
        # ② 它心里的期望（对每个动作）
        means = {}
        for a in ACTIONS:
            got = being.nerves.look(state, a, being.experience, being.meta)
            means[a] = None if got[0] is None else round(got[0], 3)
        srcs = {a: being.nerves.look(state, a, being.experience, being.meta)[1] for a in ACTIONS}
        # ③ 选择分布
        picks = Counter(being.nerves.choose(state, being.experience, being.meta, rng).action
                        for _ in range(SAMPLES))
        hit = sum(n for a, n in picks.items() if a in best)
        if hit == SAMPLES:
            kind = "笃定对"
        elif hit == 0:
            kind = "笃定错"
        else:
            kind = "摇摆"
        rows.append({
            "state": state, "env_state": env_state, "weather": weather,
            "word": word, "flag": flag, "best": sorted(best),
            "means": means, "srcs": srcs, "picks": dict(picks),
            "hit": hit, "kind": kind,
        })
    return {"rows": rows}


def rate(rows, key) -> None:
    """按某个维度摊开：每个取值下"笃定对 / 摇摆 / 笃定错"各多少。"""
    buckets: dict[str, Counter] = {}
    for r in rows:
        buckets.setdefault(r[key], Counter())[r["kind"]] += 1
    print(f"  {'取值':<22}{'题数':>6}{'笃定对':>8}{'摇摆':>7}{'笃定错':>8}{'正确率':>9}")
    for v, c in sorted(buckets.items()):
        n = sum(c.values())
        right = c["笃定对"] + c["摇摆"] * 0.5          # 摇摆算半对（期望）
        print(f"  {str(v):<22}{n:>6}{c['笃定对']:>8}{c['摇摆']:>7}{c['笃定错']:>8}"
              f"{right / max(1, n):>9.0%}")


def hr(n: int = 96) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=school.DEFAULT_TICKS)
    args = ap.parse_args()

    hr()
    print("  S21 能力诊断 —— 把那 30~40% 的失分切开看")
    hr()
    print("  尺子：S13 的**固定考卷**（同一批题、全程不变；考的是**迁移**：词见过、组合没见过）")
    print("  这一台只做一件事：**考不到的分，到底是什么**")

    env, being, lex, tb, curve, paper = school.live(seed=args.seed, ticks=args.ticks)
    born, last = curve[0][1], curve[-1][1]
    head(f"① 曲线（seed={args.seed}，{args.ticks:,} 拍）")
    print(f"  出生 {born:.0%} → 末了 **{last:.0%}**　（{len(curve)} 次考试）")

    d = dissect(being, paper, lex)
    rows = d["rows"]
    kinds = Counter(r["kind"] for r in rows)
    n = len(rows)

    head(f"② 按「笃定程度」切开（每题采样 {SAMPLES} 次）")
    print(f"  **笃定对** {kinds['笃定对']:>3} 题（{kinds['笃定对'] / n:.0%}）　"
          f"**摇摆** {kinds['摇摆']:>3} 题（{kinds['摇摆'] / n:.0%}）　"
          f"**笃定错** {kinds['笃定错']:>3} 题（{kinds['笃定错'] / n:.0%}）")
    print("  ★ 「笃定错」才是真缺陷；「摇摆」里有一部分是**探索噪声**（`choose` 本来就有随机）")

    head("③ 按维度摊开（看它弱在哪一块）")
    for key, name in (("env_state", "档位"), ("weather", "天气"), ("flag", "自身状态")):
        print(f"  —— 按{name} ——")
        rate(rows, key)
        print()

    head("③' ★★ 再切一刀：**它心里的最优**与法则一致吗（不管摇摆 —— 这才问的是「懂不懂」）")
    def pick_best(means):
        known = {a: v for a, v in means.items() if v is not None}
        return None if not known else max(known, key=known.get)
    agree = sum(1 for r in rows if pick_best(r["means"]) in r["best"])
    blind = sum(1 for r in rows if pick_best(r["means"]) is None)
    print(f"  它心里的最优 == 法则最优：**{agree} / {n}（{agree / n:.0%}）**"
          f"　（其中「心里没数」的 {blind} 道）")
    print(f"  而考分（被随机采样稀释过）只有 **{last:.0%}**")
    print(f"  ★ 两者的差 = **它知道，但不够笃定** —— 权重不够压倒对手，于是随机选时掉分")
    gap = agree - sum(1 for r in rows if r["kind"] == "笃定对")
    print(f"  ★ 一致但摇摆的题：**{gap} 道** —— 这些是「懂了却没压住」的，不是「不懂」")

    head(f"④ 「笃定错」的那些题长什么样（抽前 8 道）")
    bad = [r for r in rows if r["kind"] == "笃定错"]
    for r in bad[:8]:
        print(f"  {r['state']:<34} 法则最优 {str(r['best']):<22}"
              f"它心里的期望 {r['means']}")
        print(f"      来源 {r['srcs']}　它选了 {r['picks']}")

    head("⑤ 账上有没有这些题（「没学过」vs「学过但选错」）")
    no_case = sum(1 for r in bad if all(r["srcs"][a] == "explore" for a in ACTIONS))
    some_case = len(bad) - no_case
    print(f"  笃定错的 {len(bad)} 道里：**账上一条都没有**（全靠探索）{no_case} 道　"
          f"｜ 账上有料但选错 {some_case} 道")
    src_all = Counter(s for r in rows for s in r["srcs"].values())
    print(f"  全部题的来源分布：{dict(src_all.most_common(6))}")
    print("    （`cond`=这个情境自己的经验／`借:xx`=退到粗的近邻借的／`always`=无条件／`explore`=从没走过）")

    head("⑥ 判据")
    # 机制健全性：它**不该笃定地选一个"明确亏"的动作**（那说明一票否决坏了）
    nailed_bad = [r for r in bad
                  if all((r["means"][a] is not None and r["means"][a] < 0.0)
                         for a in r["best"]) and not any(
                      r["means"][a] is not None and r["means"][a] > 0.0 for a in ACTIONS)]
    est = (kinds["笃定对"] + kinds["摇摆"] * 0.5) / n
    d1 = abs(est - last) < 0.15
    d2 = len(nailed_bad) == 0
    kinds_again = [r["kind"] for r in dissect(being, paper, lex)["rows"]]
    d3 = kinds_again == [r["kind"] for r in rows]
    checks = [
        ("D1 诊断与曲线同源（同一把尺子的两个算法应当接近）", d1,
         f"诊断估 {est:.0%} vs 曲线末了 {last:.0%}（差 {abs(est - last):.0%}）"),
        ("D2 ★ 机制健全：它**从不笃定地选一个「明确亏」的动作**（否则一票否决坏了）",
         d2, f"这种题：{len(nailed_bad)} 道"),
        ("D3 诊断可复现（同一个体两次解剖，分类逐题一致）", d3, "两次分类序列一致"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    print()
    print("  ★ 这一台的价值在 ③ 与 ⑤：**它弱在哪一块、为什么弱** —— 那是「让它更强」的入口。")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
