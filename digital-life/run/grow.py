# -*- coding: utf-8 -*-
"""S62 「长」—— 从**失败样本**里提取元素（不是从写死的维度集里挑）。

### 评审钉的方向（S61）

> **不是**「哪个维度有信息」（**选**）；
> **是**「**从哪些失败里，能长出一个新维度**」（**长**）。

### 「长」的三步

1. **找出「错得最多」的一组情境** —— `bad` 占多数的那些个案；
2. ★ **提取它们的「共同元素」** —— 而且**必须是现有维度集里没有的元素**；
3. **那个共同元素，就是长出来的新维度。**

### 怎么「提取」（关键：这不是「选」）

    ★ 候选元素**不来自**任何写死的维度集 —— 而是**从情境串本身枚举**：
        · 单个汉字
        · 连续两字
        · 分隔出的整段
      → 然后看：**谁在失败样本里出现得比在成功样本里多得多**。

→ **元素是"发现"出来的，不是"挑"出来的** ✓
→ 台子还会标出：**这个元素是不是已经等于某个写死的维度**（是 → 那只是「选」）。

用法：`python run/grow.py --action hide --ticks 240000`
"""

from __future__ import annotations

import argparse
import importlib.util
import math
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

# ★ 写死的维度集（用来判断"这个元素是不是只是「选」"）
FIXED_DIMS = ("档位", "天气", "状态", "词", "变化数", "阶段")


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


def part_of(key: str) -> str:
    h = zlib.crc32(key.encode("utf-8")) % 5
    return "TEST" if h == 0 else ("VALID" if h in (1, 2) else "TRAIN")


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


def elements_of(state: str) -> set:
    """★ **从串本身枚举元素**（不从任何维度集里挑）。"""
    out = set()
    # 整段（`档位=rich`）与每段的键和值
    for seg in state.split("|"):
        if not seg:
            continue
        out.add("段:" + seg)
        if "=" in seg:
            k, _s, v = seg.partition("=")
            out.add("键:" + k)
            out.add("值:" + v)
    # 单字 + 连续两字（只看汉字，忽略分隔符）
    han = [c for c in state if "\u4e00" <= c <= "\u9fff"]
    for i, c in enumerate(han):
        out.add("字:" + c)
        if i + 1 < len(han):
            out.add("字2:" + han[i] + han[i + 1])
    return out


def rate_in(elem: str, rows: list) -> tuple[int, int]:
    """(含这个元素的个案数, 总个案数)"""
    hit = 0
    for s, _o, _b in rows:
        if elem in elements_of(s):
            hit += 1
    return hit, len(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=240_000)
    ap.add_argument("--action", type=str, default="hide")
    ap.add_argument("--min-cover", type=int, default=40)
    args = ap.parse_args()

    hr()
    print("  S62 「长」—— 从**失败样本**里提取元素（不是从写死的维度集里挑）")
    hr()
    print("  ★ 评审：不是「哪个维度有信息」（选），是「**从失败里能长出什么**」（长）")
    print(f"  ★ 候选元素**从情境串本身枚举**：段 / 键 / 值 / 单字 / 连续两字")

    _e, being, _l, _t, _c, _p = school.live(
        seed=args.seed, ticks=args.ticks, merge_on=False, extract_on=True)
    rows = cases_of(being.experience, args.action)
    if not rows:
        print(f"  （{args.action} 没有个案）")
        return 1

    # ★ 失败 / 成功 两组（按"这个个案的主流结果"分）
    fail = [(s, o, b) for s, o, b in rows if b > o]
    good = [(s, o, b) for s, o, b in rows if o >= b]
    print(f"  个案 {len(rows)}（{args.action}）→ **失败 {len(fail)}** / 成功 {len(good)}"
          f"　（个案级失败率基线 {len(fail) / len(rows):.0%}）")
    print(f"  第一层叶子 {len(ex.leaves(being.meta._cond_root.get(args.action)))} 个")

    # 训练集上学元素，留出集上验（不许只在训练集上看）
    f_tr = [r for r in fail if part_of(r[0]) == "TRAIN"]
    g_tr = [r for r in good if part_of(r[0]) == "TRAIN"]
    f_va = [r for r in fail if part_of(r[0]) in ("VALID", "TEST")]
    g_va = [r for r in good if part_of(r[0]) in ("VALID", "TEST")]
    print(f"  元素在 **TRAIN** 上学（失败 {len(f_tr)} / 成功 {len(g_tr)}），"
          f"在 **VALID+TEST** 上验（{len(f_va)} / {len(g_va)}）")

    head("① 从训练集枚举元素，看谁在「失败」里特别多")
    cands = set()
    for s, _o, _b in f_tr + g_tr:
        cands |= elements_of(s)
    base_f = len(f_tr) / max(1, len(f_tr) + len(g_tr))
    scored = []
    for e in cands:
        hf, nf = rate_in(e, f_tr)
        hg, ng = rate_in(e, g_tr)
        if hf < args.min_cover or (hf + hg) == 0:
            continue
        pf = hf / max(1, nf)
        pg = hg / max(1, ng)
        lift = pf - pg
        scored.append((lift, e, pf, pg, hf))
    scored.sort(reverse=True)
    print(f"  基线失败率 {base_f:.0%}　候选元素 {len(scored)} 个（覆盖 ≥ {args.min_cover}）")
    print(f"  {'元素':<22}{'失败率':>8}{'成功率':>8}{'提升':>8}{'训练覆盖':>9}{'类型':>8}")
    for lift, e, pf, pg, hf in scored[:14]:
        kind = "**段**" if e.startswith("段:") else (
            "**键**" if e.startswith("键:") else (
                "值" if e.startswith("值:") else "字"))
        print(f"  {e:<22}{pf:>8.0%}{pg:>8.0%}{lift:>+8.0%}{hf:>9}{kind:>8}")

    head("② 留出集验证（不许只在训练集上看）")
    print(f"  {'元素':<22}{'训练提升':>10}{'留出提升':>10}{'在写死维度里?':>14}{'判定':>10}")
    final = []
    for lift, e, pf, pg, hf in scored[:10]:
        if e.startswith(("段:", "键:", "值:")):
            fixed = any(e[2:].startswith(d) for d in FIXED_DIMS)
        else:
            fixed = False
        hf2, nf2 = rate_in(e, f_va)
        hg2, ng2 = rate_in(e, g_va)
        if nf2 == 0 or ng2 == 0:
            continue
        ho_lift = hf2 / nf2 - hg2 / ng2
        ok = (not fixed) and ho_lift > 0.05
        final.append((e, lift, ho_lift, fixed, ok))
        print(f"  {e:<22}{lift:>+10.0%}{ho_lift:>+10.0%}"
              f"{('是（那是选）' if fixed else '否（这是长）'):>14}"
              f"{('★ 候选' if ok else ''):>10}")

    head("③ 结论：**长出来的候选元素**（不在写死维度集里的）")
    grown = [x for x in final if x[4]]
    if grown:
        for e, lt, hl, _f, _o in grown:
            print(f"  ★ **{e}**　训练提升 {lt:+.0%}　留出提升 {hl:+.0%}")
        print()
        print("  → 这些元素**不是从维度集里选的**，是**从失败样本里长出来的**。")
        print("  → 下一步：把它们**当作新维度**，看它们能把失败切开多少。")
    else:
        print("  → 本轮没有长出来的候选（留出集上提升不够）。")
        print("  ★ 但要如实说：这只证明了「**用这套元素枚举方式**、在这个动作上**没长出来**」，")
        print("    **不能**推广成「长不出来」——元素枚举方式（字/字对）本身可能不够。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
