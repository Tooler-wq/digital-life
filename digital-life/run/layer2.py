# -*- coding: utf-8 -*-
"""S49 第二层台 —— 「条件的条件」：把第一层的**路径**当新情境，再建一层树。

### 用户给的定义（我原来理解错了）

> 「原因」不是外部给的，是**系统自己从经历里推出来的**。
> **条件树的节点本身，就是「为什么」。把它当作新的情境元素，再建一层条件树。**

```
第一层：档位=lean → grab 全错        ← 这个节点本身就是"为什么"
第二层：情境 = (档位=lean, 状态=full) → 为什么还是错？
       ↑ 输入不是「原始情境+原因」，是**第一层拆出来的条件本身**（递归，不是新数据）
```

### 判据（用户的风险三 → 我加严的那条）

    ★★ **第二层的留出集提升，必须超过「第一层再切一刀」。**
       否则它只是**同一层的补漏**，不是新层级。

（用户原本给的判据是「第二层拆出的条件必须是**第一层没有的维度**」——
 但那**自动成立**：第二层的可选维度就是第一层的路径段。）

### 怎么算（不改内核）

    第二层的「情境」 = `"|".join(f"{d}={v}" for d, v in match(layer1, state).path)`
    → 把每个 (state, action) 个案，按它的**路径**重新归并 → 在归并后的账上再建一层树

用法：

    python run/layer2.py
    python run/layer2.py --action grab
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


def hold_of(key: str) -> bool:
    """★ 稳定切分（**不能用 `hash()`** —— 它对字符串随机化，会让"复现"变成假的）。"""
    return zlib.crc32(key.encode("utf-8")) % 5 == 0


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


def acc(node, rows) -> tuple[float, float]:
    """(提条件版精度, 概率版精度) —— 在给定的一批个案上。"""
    ok = sum(r[1] for r in rows)
    bad = sum(r[2] for r in rows)
    base = max(ok, bad) / max(1, ok + bad)
    hit = tot = 0
    for key, o, b in rows:
        lf = ex.match(node, key)
        guess_ok = lf.ok >= lf.bad
        hit += o if guess_ok else b
        tot += o + b
    return hit / max(1, tot), base


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=60_000)
    ap.add_argument("--action", type=str, default="grab")
    # ★ S51：粗化维度（解释 A）—— "全部" 会退回"键 ≈ 原情境"那一版
    ap.add_argument("--coarse", type=str, default="天气")
    args = ap.parse_args()

    hr()
    print("  S49 第二层台 —— 「条件的条件」")
    hr()
    print("  ★ 定义（用户）：「原因」不是外部给的，是**系统自己推出来的** ——")
    print("     **条件树的节点本身就是「为什么」**，把它当新情境再建一层（递归，不是新数据）")
    print("  ★ 判据加严：**第二层的提升必须超过「第一层再切一刀」**（否则只是补漏）")

    _e, being, _l, _t, _c, _p = school.live(
        seed=args.seed, ticks=args.ticks, merge_on=False, extract_on=True)
    exp = being.experience
    layer1 = being.meta._cond_root.get(args.action)
    if layer1 is None:
        print(f"  （{args.action} 的第一层树没建出来）")
        return 1
    rows1 = cases_of(exp, args.action)
    if not rows1:
        print(f"  （{args.action} 没有个案）")
        return 1

    head(f"① 第一层（原始情境，动作 = {args.action}）")
    tr1 = [r for r in rows1 if not hold_of(r[0])]
    ho1 = [r for r in rows1 if hold_of(r[0])]
    a1, b1 = acc(layer1, tr1)
    h1, _seen = acc(layer1, ho1)
    print(f"  训练提升 {a1 - b1:+.0%}　**留出提升 {h1 - acc(layer1, ho1)[1]:+.0%}**"
          f"　叶子 {len(ex.leaves(layer1))} 个")

    head("② 对照：第一层「再切一刀」（放松 MIN_GAIN）")
    ex.MIN_GAIN = 0.002
    l2 = ex.harvest(exp, args.action)
    ex.MIN_GAIN = 0.02
    if l2 is not None:
        a_, b_ = acc(l2, tr1)
        hh, bb = acc(l2, ho1)
        print(f"  训练提升 {a_ - b_:+.0%}　**留出提升 {hh - bb:+.0%}**　"
              f"叶子 {len(ex.leaves(l2))} 个")
        loose_ho = hh - bb
    else:
        print("  （拆不动）")
        loose_ho = 0.0

    head("③ 第二层：把第一层的**路径**当新情境")
    # ★★ 修正：留出必须切「**原始个案**」，**不能切「类」** ——
    #   键只有 8 种，`crc32 % 5` 会把同一类的所有个案分到同一侧 →
    #   留出的类训练集没见过 → **覆盖必然 0%**（实测 grab / hide 都是 0%）。
    ho_state = {s for s, _o, _b in rows1 if hold_of(s)}
    tr_state = {s for s, _o, _b in rows1 if not hold_of(s)}

    def _agg(states):
        d: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for state, o, b in rows1:
            if state not in states:
                continue
            lf = ex.match(layer1, state)
            used = {dd for dd, _v in lf.path}
            rest = [(dd, v) for dd, v in ex.parts_of(state) if dd not in used]
            if args.coarse != "全部":
                rest = [(dd, v) for dd, v in rest if dd == args.coarse][:1]
            k = "|".join([f"{dd}={v}" for dd, v in lf.path]
                         + [f"{dd}={v}" for dd, v in rest]) or "（根）"
            d[k][0] += o
            d[k][1] += b
        return d

    tr2 = [(k, v[0], v[1]) for k, v in _agg(tr_state).items()]
    ho2 = [(k, v[0], v[1]) for k, v in _agg(ho_state).items()]
    agg = _agg({s for s, _o, _b in rows1})
    rows2 = [(k, v[0], v[1]) for k, v in agg.items()]
    print(f"  键 = 「第一层路径 ⊕ 粗化维度({args.coarse})」"
          f"　【解释 A】：训练 {len(tr2)} 类 / 留出 {len(ho2)} 类 / 全体 {len(rows2)} 类")
    for k, v in sorted(agg.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:6]:
        print(f"    {k:<44} 对/错 {v[0]}/{v[1]}"
              f"（{v[0] / max(1, v[0] + v[1]):.0%}）")

    # ★ 第二层树：在「路径」上再拆。⚠️ 维度不能再是 档位/天气/状态（那些在路径里已固定），
    #   所以第二层的可选维度 = **路径里"没出现"的那个维度**。
    if len(rows2) < 2 or not ho2 or not tr2:
        print("  ⚠️ 归并后的类太少（或留出/训练为空）—— 第二层没有可拆的东西")
        layer2_ho = 0.0
        tot_h = 0
    else:
        # ★★ 严格留出（和 ①② 同口径 —— `crc32 % 5` 切）：
        #   在**训练集**上学"每组取多数"，只在**留出集**上算精度。
        maj = {k: (o >= b) for k, o, b in tr2}
        ok_h = sum(r[1] for r in ho2)
        bad_h = sum(r[2] for r in ho2)
        base_h = max(ok_h, bad_h) / max(1, ok_h + bad_h)
        hit_h = tot_h = 0
        for k, o, b in ho2:
            g = maj.get(k)               # ★ 用**训练集**学出来的多数
            if g is None:
                continue                 # 留出里没见过的键 → 不计（同时报出覆盖率）
            hit_h += o if g else b
            tot_h += o + b
        layer2_ho = hit_h / max(1, tot_h) - base_h
        print(f"  严格留出：留出个案 {ok_h + bad_h}，"
              f"其中**被训练集覆盖的 {tot_h}**（覆盖 {tot_h / max(1, ok_h + bad_h):.0%}）")
        print(f"  第二层精度 {hit_h / max(1, tot_h):.0%} − 基线 {base_h:.0%} "
              f"= **留出提升 {layer2_ho:+.0%}**")

    head("④ 判据")
    checks = [
        ("L1 第二层的提升 > 0（路径确实携带信息）",
         layer2_ho > 0, f"{layer2_ho:+.0%}"),
        ("L2 ★★ **第二层 > 「第一层再切一刀」**（否则只是补漏，不是新层级）",
         layer2_ho > loose_ho, f"第二层 {layer2_ho:+.0%} vs 再切一刀 {loose_ho:+.0%}"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")

    # ★★★ 残差假说的三分支 —— **台子自己判**（评审要求：「别跑完再解释」）
    head("⑤ 残差假说（B 的收益 = 第一层没吃掉的残差）：三分支**自动判定**")
    cover = tot_h / max(1, sum(r[1] + r[2] for r in ho2))
    print(f"  覆盖 {cover:.0%}　键数（全体）{len(rows2)}　"
          f"第一层留出 {h1 - acc(layer1, ho1)[1]:+.0%}　第二层留出 {layer2_ho:+.0%}")
    if tot_h == 0 or len(rows2) < 2:
        verdict = ("★ **解释 B：没原料**（覆盖 0 或键数太少）→ "
                   "**0 增益不是残差假说的反例**")
    elif layer2_ho > 0:
        verdict = "★ **残差假说成立**（覆盖 > 0 且增益 > 0）"
    else:
        verdict = "★ **解释 A：残差大，但 B 没用**（覆盖 > 0 且增益 ≈ 0）"
    print(f"  → {verdict}")

    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
