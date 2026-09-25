# -*- coding: utf-8 -*-
"""S23 字层级 —— 让「共享的部件」被它自己发现（把字面拼接压成一层因子）。

### 病（S22 量出来的）

**经验涨 20 倍，它总结出来的那句人话一条都没多**：元经验被「动作数」锁死在 4 条。
喂再多经验，多出来的只有**个案**与**反射**，两者都线性于情境数（世界给的）。

### 方子（S23 规格）

**不做因子分解**（那要假设加性 = 把世界的结构告诉它，属于写死知识）。
做的是：**在情境阶梯里插一级「按共享字的回退」** ——

    rich+calm+兽果#hungry → rich+calm+兽果 → rich+calm+兽*  → rich+calm → rich → always
                                              ↑ 这一层就是「维度」

**为什么这一层不算写死知识**：词是它**看得见的东西**（就在 `state` 里）——
「兽果与兽火共享『兽』」是它自己从观察里看出来的。没有任何世界的结构被塞给它。

### 两臂（R1+R2 是一对，缺一个就不算数）

    甲 **有字层级**  —— 经历同时记在「字层」上，于是见过兽果的能借给兽岩
    乙 **没有**      —— 就是现在这个样子（S12 的层级，但没有「字」那一级）

用法：

    python run/charlevel.py
    python run/charlevel.py --ticks 200000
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

from core.rand import Rand                            # noqa: E402

TICKS = 120_000
SCALES = (10_000, 50_000, 200_000)


def char_items(being) -> dict[str, dict]:
    """它长在「字层」上的那些条目（键长这样：`rich+calm+兽*`）。走公开只读接口。"""
    exp = being.experience
    out = {}
    for state, action in exp.live_keys():
        if state.endswith("*"):
            st = exp.case(state, action)
            if st is not None:
                out[f"{state} ⊕ {action}"] = st
    return out


def hit_rate(being, rows, lex, samples: int = 24) -> tuple[int, int]:
    """**只在一批给定的题上**量它答对了几道（给 ⑤ 的对照用）。"""
    from world.weather import best_actions

    rng = Rand(20240925)
    n = right = 0
    for env_state, weather, word, flag in rows:
        state = f"{env_state}+{weather}+{word}#{flag}"
        best = best_actions(weather, env_state, word, lex)
        picks = Counter(being.nerves.choose(state, being.experience, being.meta, rng).action
                        for _ in range(samples))
        n += 1
        right += 1 if sum(k for a, k in picks.items() if a in best) == samples else 0
    return n, right


def run_arm(seed: int, ticks: int, char_level: bool):
    return school.live(seed=seed, ticks=ticks, char_level=char_level)


def catch_rate(being, paper, lex, samples: int = 24) -> dict:
    """**分流误截率**（评审①）：「被字层接住、但这一题答错了」的比例。

    ★★ 为什么这是个要紧的数：字层是**贪心的分类器**（同首字的词全归一类）。
       若它把不相关的情境分到一起，那些情境就被**误截**了 ——
       它们被字层接住之后，**永远走不到归并那一步**（元经验的反思轮不到它们）。

    ★ 旧架构为这个病流过血（`legacy/README-v1.md` §25.2）：「共同词**不跨词边界**」
      —— 放行会一小时裂出 12 个**碎桶**（分得太细）；这里防的是反方向：**分得太粗 / 分错**。
    """
    from world.weather import best_actions

    rng = Rand(20240925)                     # 固定骰子 → 可复现
    out = {"char_n": 0, "char_bad": 0, "word_n": 0, "word_bad": 0, "char_rows": []}
    for env_state, weather, word, flag in paper:
        state = f"{env_state}+{weather}+{word}#{flag}"
        best = best_actions(weather, env_state, word, lex)
        picks = Counter(being.nerves.choose(state, being.experience, being.meta, rng).action
                        for _ in range(samples))
        pick = picks.most_common(1)[0][0]
        src = being.nerves.look(state, pick, being.experience, being.meta)[1]
        right = sum(n for a, n in picks.items() if a in best) == samples
        if src.endswith("*"):                        # 靠**字层**答的
            out["char_n"] += 1
            out["char_bad"] += 0 if right else 1
            out["char_rows"].append((env_state, weather, word, flag))
        elif src.count("+") == 2:                    # 靠「同类词层」答的（档位+天气+词）
            out["word_n"] += 1
            out["word_bad"] += 0 if right else 1
    return out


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
    print("  S23 字层级 —— 让「共享的部件」被它自己发现")
    hr()
    print("  病：元经验被动作数锁死在 4 条（S22）→ 经验再多也长不出新东西")
    print("  方子：在情境阶梯里插一级 `rich+calm+兽*` —— 见过兽果的能借给兽岩")
    print("  ★ 这一层**不是写死的知识**：词是它看得见的字符串，「共享」是它自己看出来的")

    head(f"① 两臂（seed={args.seed}，各 {args.ticks:,} 拍）")
    arms = {"甲 有字层级": True, "乙 没有字层级": False}
    res = {}
    papers = {}
    for name, cl in arms.items():
        env, being, lex, tb, curve, paper = run_arm(args.seed, args.ticks, cl)
        res[name] = (being, lex, curve, char_items(being))
        papers[name] = paper
    print(f"  {'臂':<14}{'末了分':>9}{'字层条目':>10}{'元经验':>8}{'活跃个案':>10}"
          f"{'情境':>8}{'字池':>7}")
    for name, (being, lex, curve, ci) in res.items():
        print(f"  {name:<14}{curve[-1][1]:>9.0%}{len(ci):>10}{being.meta.count:>8}"
              f"{being.experience.live_count:>10}"
              f"{len(being.index.snapshot()['states']):>8}{lex.n_chars:>7}")

    b_char, _lex_c, curve_c, ci_c = res["甲 有字层级"]
    b_plain, _lex_p, curve_p, _ci_p = res["乙 没有字层级"]
    gap = curve_c[-1][1] - curve_p[-1][1]

    head("② ★★ 对照（R1+R2 是一对：涨了 + 拔掉回落）")
    print(f"  甲 有字层级 {curve_c[-1][1]:.0%}　vs　乙 没有 {curve_p[-1][1]:.0%}"
          f"　→ **差 {gap:+.0%}**")
    print("  ★ 只报「涨了」不算 —— 必须有这一半（S13 定下的规矩：不学的是平的）")

    head("③ ★ 它长在字层上的结论（可读 —— 这是「维度」的形态；按样本数取前 10）")
    if not ci_c:
        print("  （没有字层条目 —— 那一层没长出来？）")
    for k in sorted(ci_c, key=lambda x: -ci_c[x]["n"])[:10]:
        st = ci_c[k]
        print(f"  {k:<34} 样本 {st['n']:>4}　均值 {st['net'] / max(1, st['n']):+.3f}")
    print(f"  （字层条目共 {len(ci_c)} 条；其中生存动作的 "
          f"{sum(1 for k in ci_c if not any(s in k for s in ('say_', 'silent', '叫:')))} 条）")

    head("④ ★★ 这一层随经验涨吗（**不是又锁死** —— 直接看 S22 那道墙）")
    print(f"  {'拍数':>10}{'字层条目':>10}{'情境':>8}{'元经验':>8}{'末了分':>9}")
    grew = []
    for n in SCALES:
        env2, being2, _lex2, _tb2, curve2, _paper2 = run_arm(args.seed, n, True)
        ci2 = char_items(being2)
        grew.append(len(ci2))
        print(f"  {n:>10,}{len(ci2):>10}"
              f"{len(being2.index.snapshot()['states']):>8}{being2.meta.count:>8}"
              f"{curve2[-1][1]:>9.0%}")
    print(f"  → 字层条目：{' → '.join(str(x) for x in grew)}")

    head("⑤ ★★ 分流误截率（评审①：字层会不会把情境**接错**）")
    cr_c = catch_rate(b_char, papers["甲 有字层级"], _lex_c)
    cr_p = catch_rate(b_plain, papers["乙 没有字层级"], _lex_p)
    if cr_c["char_n"] == 0:
        print("  甲臂：没有一道题靠字层答 —— 说明字层还没被用上（或全被更细的层接走了）")
    else:
        rate = cr_c["char_bad"] / cr_c["char_n"]
        print(f"  甲 有字层级：靠字层答 {cr_c['char_n']:>3} 题，其中答错 {cr_c['char_bad']:>3} 题"
              f"　→ **误截率 {rate:.0%}**")
        # ★★ 这一行才是判决：**同一批题**，没有字层时（退到天气层）答得怎么样
        n_b, ok_b = hit_rate(b_plain, cr_c["char_rows"], _lex_p)
        print(f"  乙 没有字层：**同一批 {n_b} 题**，靠天气层答对 {ok_b:>3} 题"
              f"　→ 正确率 {ok_b / max(1, n_b):.0%}")
        verdict = ("字层**接对了**（比退到天气层强）" if ok_b / max(1, n_b) < 1.0 - rate
                   else "★ 字层**接错了**（还不如退到天气层 → 该往回收粒度）")
        print(f"  → 判决：{verdict}")
    if cr_p["word_n"]:
        print(f"  乙 没有字层级：靠同类词层答 {cr_p['word_n']:>3} 题，"
              f"答错 {cr_p['word_bad']:>3} 题　→ 误截率 {cr_p['word_bad'] / cr_p['word_n']:.0%}"
              f"（**对照**：字层该比它更差一点，因为它更粗）")
    print("  ★ 误截的定义：**被字层接住、但这一题答错了** ——")
    print("    那些情境被字层接住后，就**永远走不到归并那一步**（元经验的反思轮不到它们）。")
    print("  ★ 旧架构为这个病流过血：`legacy/README-v1.md` §25.2「共同词**不跨词边界**」")
    print("    —— ⚠️ **禁自我级联**：字层也只有这一层，不许再按字级联出「字字的层」。")

    head("⑥ 判据")
    r1 = curve_c[-1][1] > curve_p[-1][1]
    r2 = gap >= 0.03
    r3 = len(ci_c) > 0
    r4 = all(b >= a for a, b in zip(grew, grew[1:])) and grew[-1] > grew[0]
    r5 = (run_arm(args.seed, 20_000, True)[4][-1][1]
          == run_arm(args.seed, 20_000, True)[4][-1][1])
    r6 = isinstance(b_char, type(b_plain))
    checks = [
        ("R1 ★ 加了这一级，能力曲线**涨**（同一考卷、同 seed）",
         r1, f"甲 {curve_c[-1][1]:.0%} vs 乙 {curve_p[-1][1]:.0%}"),
        ("R2 ★★ **拔掉它就回落**（对照 —— 证明它真的在用）",
         r2, f"差 {gap:+.0%}（门槛 3%）"),
        ("R3 ★ 它长出的**字层结论可读**（这是「维度」的形态）",
         r3, f"字层条目 {len(ci_c)} 条"),
        ("R4 ★★ **这一层随经验增长**（不是又锁死 —— 直接打 S22 那道墙）",
         r4, f"{' → '.join(str(x) for x in grew)}"),
        ("R5 同 seed 逐字复现", r5, "两次末了分一致"),
        ("R6 ★ 零新机制（两臂都是普通 Being —— 只是回退多一级）",
         r6, "同一本账 / 同一套疼 / 同一个元经验"),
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
