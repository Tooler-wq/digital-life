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
    else:
        print("  → 本轮没有长出来的候选。")

    # ★★★★ 洞一的检验（评审精确化）：**「字:霜」是不是「词」的影子**
    #
    #   ⚠️ 评审指出的错：说「在词给定的条件下，字:霜 还有判别力吗」**做不了** ——
    #      在**一个给定的词内**，`字:霜` 是**常量**（含霜→1，不含→0）→ **没有方差**。
    #   ⚠️ 同理，「模型 B = 词 + 字:霜」也**恒等于**模型 A（词内它不变）。
    #
    #   ★ 正确的增量检验：**用「词」分组 vs 用「字:霜」分组**，比留出集精度 ——
    #      如果「词」拆得比「字:霜」细，而「字:霜」的精度**不低于**它 → 它携带了词之外的东西。
    #      如果「字:霜」只是**个别词的别名**（覆盖率极低）→ 那它是影子。
    head("④ 洞一：`字:霜` 是不是「词」的影子（评审精确化后的检验）")
    for e in [x[0] for x in grown]:
        if not e.startswith("字:"):
            continue
        ch = e[2:]
        # ① 它覆盖多少个**不同的词**
        words_with = set()
        words_without = set()
        for s, _o, _b in rows:
            w = None
            for d, v in ex.parts_of(s):
                if d == "词":
                    w = v
                    break
            if w is None:
                continue
            (words_with if ch in w else words_without).add(w)
        print(f"  `{e}`：覆盖 **{len(words_with)}** 个词"
              f"（全部词 {len(words_with | words_without)} 个）"
              f"　→ 占比 {len(words_with) / max(1, len(words_with | words_without)):.0%}")

        # ② 两种分组的**留出集精度**：细的（词）vs 粗的（含霜/不含霜）
        def acc_by(keyf, tr_rows, ev_rows) -> float:
            acc: dict[str, list[int]] = defaultdict(lambda: [0, 0])
            for s, o, b in tr_rows:
                k = keyf(s)
                acc[k][0] += o
                acc[k][1] += b
            maj = {k: (v[0] >= v[1]) for k, v in acc.items()}
            ok_e = sum(r[1] for r in ev_rows)
            bad_e = sum(r[2] for r in ev_rows)
            base = max(ok_e, bad_e) / max(1, ok_e + bad_e)
            hit = tot = 0
            for s, o, b in ev_rows:
                k = keyf(s)
                if k not in maj:
                    continue
                hit += o if maj[k] else b
                tot += o + b
            return (hit / tot - base) if tot else 0.0, tot

        def key_word(s):
            for d, v in ex.parts_of(s):
                if d == "词":
                    return "词=" + v
            return "（无词）"

        def key_char(s):
            for d, v in ex.parts_of(s):
                if d == "词":
                    return f"含{ch}" if ch in v else f"不含{ch}"
            return "（无词）"

        g_w, t_w = acc_by(key_word, f_tr + g_tr, f_va + g_va)
        g_c, t_c = acc_by(key_char, f_tr + g_tr, f_va + g_va)
        print(f"  · 用**词**分组（细）：留出提升 {g_w:+.1%}（覆盖 {t_w}）")
        print(f"  · 用**{e}**分组（粗）：留出提升 {g_c:+.1%}（覆盖 {t_c}）")
        if g_c >= g_w:
            print(f"  → ★ **粗的没输给细的**：它携带了「词」之外的东西（或至少是有效的粗化）")
        else:
            print(f"  → **粗的输给细的**：它更像「词的影子」，增量是负的")
        print()

    head("⑥ 把长出来的元素**当新维度**：它能切开第一层的叶子吗（S1/S2/S3）")
    node2 = being.meta._cond_root.get(args.action)
    tr_all = [r for r in rows if part_of(r[0]) == "TRAIN"]
    va_all = [r for r in rows if part_of(r[0]) in ("VALID", "TEST")]
    ok_a = sum(r[1] for r in va_all)
    bad_a = sum(r[2] for r in va_all)
    p_root = ok_a / max(1, ok_a + bad_a)
    print(f"  留出集根的对/错比 **{p_root:.0%}**　（S2 = 叶内对错比显著偏离**父叶子**，不是偏离根）")
    print(f"  {'元素':<12}{'节点数':>7}{'叶内显著':>9}{'留出提升':>10}{'判定':>10}")
    for e, _lt, _hl, _f, _o in grown:
        if not e.startswith("字:"):
            continue
        ch = e[2:]

        def keyf(s, ch=ch):
            lf = ex.match(node2, s)
            parts = [f"{d}={v}" for d, v in lf.path]
            for d, v in ex.parts_of(s):
                if d == "词":
                    parts.append(f"含{ch}" if ch in v else f"不含{ch}")
                    break
            return "|".join(parts) or "（根）"

        def parf(s):
            lf = ex.match(node2, s)
            return "|".join(f"{d}={v}" for d, v in lf.path) or "（根）"

        acc: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for s, o, b in tr_all:
            k = keyf(s)
            acc[k][0] += o
            acc[k][1] += b
        maj = {k: (v[0] >= v[1]) for k, v in acc.items()}
        n_nodes = len(acc)
        n1 = len(ex.leaves(node2))
        # 留出提升
        ok_e = sum(r[1] for r in va_all)
        bad_e = sum(r[2] for r in va_all)
        base = max(ok_e, bad_e) / max(1, ok_e + bad_e)
        hit = tot = 0
        for s, o, b in va_all:
            k = keyf(s)
            if k not in maj:
                continue
            hit += o if maj[k] else b
            tot += o + b
        gain = (hit / tot - base) if tot else 0.0
        # S2：叶内显著偏离（vs 父叶子）
        na: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        pa: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for s, o, b in va_all:
            k = keyf(s)
            if k not in maj:
                continue
            na[k][0] += o
            na[k][1] += b
            p = parf(s)
            pa[p][0] += o
            pa[p][1] += b
        dev = 0
        for k, (o, b) in na.items():
            n = o + b
            if n < 5:
                continue
            par = "|".join(k.split("|")[:-1]) or "（根）"
            po, pb = pa.get(par, (0, 0))
            if po + pb < 5:
                continue
            se = math.sqrt(0.25 / n + 0.25 / max(1, po + pb))
            if abs(o / n - po / (po + pb)) > se:
                dev += 1
        s3 = (n_nodes > n1) and (n_nodes <= len(rows) / 10)
        ok = dev > 0 and gain > 0 and s3
        print(f"  {e:<12}{n_nodes:>7}{dev:>9}{gain:>+10.1%}"
              f"{('★ 切开失败' if ok else '✗'):>12}")

    head("⑧ 查：含霜/雾/岩的那批词，到底共享什么")
    words: dict[str, list[int]] = {}
    for s, o, b in rows:
        for d, v in ex.parts_of(s):
            if d == "词":
                cur = words.setdefault(v, [0, 0])
                cur[0] += o
                cur[1] += b
                break
    allw = set(words)
    print(f"  词表共 {len(allw)} 个词（在有记录的个案里）")
    sets = {}
    for ch in ("霜", "雾", "岩"):
        sets[ch] = {w for w in allw if ch in w}
        print(f"  `{ch}`：{len(sets[ch])} 个词（{len(sets[ch]) / max(1, len(allw)):.0%}）")
    inter = sets["霜"] & sets["雾"] & sets["岩"]
    print(f"  ★ **三个字集的交集**：{len(inter)} 个词"
          f"（占含霜词的 {len(inter) / max(1, len(sets['霜'])):.0%}）")
    if inter:
        print(f"    例：{'、'.join(sorted(inter)[:8])}")

    head("⑨ 霜/雾/岩 出现在词的哪个位置")
    for ch in ("霜", "雾", "岩"):
        pos = [0, 0, 0]      # 首 / 中 / 末
        for w in sets[ch]:
            i = w.find(ch)
            if i == 0:
                pos[0] += 1
            elif i == len(w) - 1:
                pos[2] += 1
            else:
                pos[1] += 1
        n = max(1, sum(pos))
        print(f"  `{ch}`：首 {pos[0] / n:.0%}　中 {pos[1] / n:.0%}　末 {pos[2] / n:.0%}")
    print()
    print("  ★ 如果三个字**都在同一个位置** → 真正的元素可能是「**那个位置上的那一类字**」，")
    print("    而「霜」只是那一类里的一个 —— 那才是**共同点**。")

    head("⑩ 那批词按失败率排（可读）")
    ranked = sorted(sets["霜"], key=lambda w: -(words[w][1] / max(1, sum(words[w]))))
    print(f"  {'词':<10}{'对/错':>12}{'失败率':>9}")
    for w in ranked[:10]:
        o, b = words[w]
        print(f"  {w:<10}{f'{o}/{b}':>12}{b / max(1, o + b):>9.0%}")
    print("  ...")
    for w in ranked[-6:]:
        o, b = words[w]
        print(f"  {w:<10}{f'{o}/{b}':>12}{b / max(1, o + b):>9.0%}")

    head("⑪ 本轮真正的意义（评审）")
    print("  ★ **「不是找到了字:霜，是找到了从数据里找东西的机制。」**")
    return 0


if __name__ == "__main__":
    sys.exit(main())
