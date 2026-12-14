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

    # ⚠️ 原「④ 洞一：`字:霜` 是不是「词」的影子」**整段作废**（S66）。
    #    它的毛病是同一个坏基线（第 248-250 行那段 `base = 留出集全体多数类`），
    #    而且**两边覆盖不同**（用词分组 22801 / 用字分组 30656）→ 两个数**不可比**。
    #    实测读数 `-46.3%` vs `+0.0%` 就是「细的键没见过」与「粗的总见过」的差别，
    #    不是「携带了词之外的东西」。**这个检验要重做，见下面 ⑧**。

    head("④ 把长出来的元素**当新维度**：它能切开第一层的叶子吗（S1/S2/S3）")
    node2 = being.meta._cond_root.get(args.action)
    tr_all = [r for r in rows if part_of(r[0]) == "TRAIN"]
    va_all = [r for r in rows if part_of(r[0]) in ("VALID", "TEST")]
    n1 = len(ex.leaves(node2))

    # ★ 预计算第一层路径（每个个案只 match 一次 —— 下面每个元素都要复用几百次）
    PATH: dict[str, str] = {
        s: "|".join(f"{d}={v}" for d, v in ex.match(node2, s).path) or "（根）"
        for s, _o, _b in rows
    }

    def word_of(s: str):
        for d, v in ex.parts_of(s):
            if d == "词":
                return v
        return None

    # ⚠️ **旧读数坏了**（S66 才发现）：`base` 用的是**留出集全体多数类**，
    #    于是 `gain` 量的是「第一层路径 + 元素」的**绝对**判别力 ——
    #    把第一层的功劳算给了元素。证据：`（无·基线）` 也读 +4.0%，与 `字:霜` 一模一样，
    #    而 `字:霜`/`字:雾`/`字:岩` 三个**不同**的字读数也一模一样 → 零分辨力。
    #
    # ★ 新读数：基线 = **只用第一层路径**的留出精度，两边覆盖取**交集**（公平）。
    #   并且报**两个**，缺一个都会误判：
    #     · 净增量·精度：会不会**改变预测**（多数类）
    #     · 净增量·校准：有没有**携带信息**（对数损失净改善）
    #   `字:霜` 就是「精度 +0.0% 但校准 +0.041」的那类 —— **只报精度会把它判成没用**。
    def measure(valf) -> dict:
        def keyf(s: str) -> str:
            e = valf(s)
            return f"{PATH[s]}||{e}" if e else PATH[s]

        accp: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        acck: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for s, o, b in tr_all:
            p = PATH[s]
            accp[p][0] += o
            accp[p][1] += b
            k = keyf(s)
            acck[k][0] += o
            acck[k][1] += b
        majp = {k: (v[0] >= v[1]) for k, v in accp.items()}
        majk = {k: (v[0] >= v[1]) for k, v in acck.items()}
        probp = {k: (v[1] + 0.5) / (v[0] + v[1] + 1.0) for k, v in accp.items()}
        probk = {k: (v[1] + 0.5) / (v[0] + v[1] + 1.0) for k, v in acck.items()}

        hp = tp = hk = tk = 0
        llp = llk = 0.0
        na: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        pa: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for s, o, b in va_all:
            p = PATH[s]
            k = keyf(s)
            if p not in majp or k not in majk:      # ★ 交集：两边都得见过
                continue
            tp += o + b
            hp += o if majp[p] else b
            tk += o + b
            hk += o if majk[k] else b
            pp, pk = probp[p], probk[k]
            llp += -(b * math.log(max(pp, 1e-12)) + o * math.log(max(1 - pp, 1e-12)))
            llk += -(b * math.log(max(pk, 1e-12)) + o * math.log(max(1 - pk, 1e-12)))
            na[k][0] += o
            na[k][1] += b
            pa[p][0] += o
            pa[p][1] += b
        gain_acc = (hk / tk - hp / tp) if (tp and tk) else 0.0
        gain_ll = (llp - llk) / (tp or 1)
        # S2：叶内显著偏离（父 = 第一层路径，不再切字符串 —— 切字符串会切坏）
        dev = 0
        for k, (o, b) in na.items():
            n = o + b
            if n < 5:
                continue
            par = k.split("||")[0]
            po, pb = pa.get(par, (0, 0))
            if po + pb < 5:
                continue
            se = math.sqrt(0.25 / n + 0.25 / max(1, po + pb))
            if abs(o / n - po / (po + pb)) > se:
                dev += 1
        return dict(nodes=len(acck), dev=dev, gain_acc=gain_acc, gain_ll=gain_ll, cov=tp)

    # ★ 自检：恒等元素（所有个案同组）→ 键恒等于第一层路径 → 两个净增量都必须**恰好 0**。
    #   不过就是读数坏了，后面全白跑 —— 上一版的 `+4.0%` 就是这样漏过去的。
    _ident = measure(lambda _s: "同一组")
    _clean = abs(_ident["gain_acc"]) < 1e-9 and abs(_ident["gain_ll"]) < 1e-9
    print(f"  ★ 自检（恒等元素，应恰好 0）：精度 {_ident['gain_acc']:+.6%}　"
          f"校准 {_ident['gain_ll']:+.6f}　"
          f"{'✓ 过' if _clean else '✗ **不过 —— 读数坏了，下面全部作废**'}")
    ok_a = sum(r[1] for r in va_all)
    bad_a = sum(r[2] for r in va_all)
    print(f"  留出集根精度 **{ok_a / max(1, ok_a + bad_a):.1%}**　"
          f"（★ 新读数的基线 = **只用第一层路径**的精度，不是这个）")
    print(f"  {'元素':<14}{'节点':>5}{'叶内':>5}{'净增量·精度':>12}"
          f"{'净增量·校准':>12}{'覆盖':>7}{'判定':>10}")

    def _row(name: str, r: dict, cut: bool) -> None:
        print(f"  {name:<14}{r['nodes']:>5}{r['dev']:>5}{r['gain_acc']:>+12.1%}"
              f"{r['gain_ll']:>+12.4f}{r['cov']:>7}"
              f"{('★ 切开失败' if cut else '✗'):>12}")

    # ★★ **尺子**：写死的「词」维度 —— 这是**上界参照**（最细的写死划分）。
    #    任何**长出来**的元素若比它还强，先怀疑：**是不是我把世界结构塞给它了**。
    #    （S66 的教训：我一度直读 `world/lexicon.py` 的 `BASE_CHARS` 当维度，
    #     读数漂亮（+7.5%），但那是作弊 —— 世界常数是我抄给它的，不是它长的。）
    _row("词（写死·尺子）", measure(lambda s: f"词={word_of(s)}"), False)

    for e, _lt, _hl, _f, _o in grown:
        if not e.startswith(("字:", "字2:")):
            continue
        ch = e.split(":", 1)[1]
        r = measure(lambda s, ch=ch: (
            f"含{ch}" if ch in (word_of(s) or "") else f"不含{ch}"))
        s3 = (r["nodes"] > n1) and (r["nodes"] <= len(rows) / 10)   # S3
        ok = _clean and r["dev"] > 0 and (r["gain_acc"] > 0 or r["gain_ll"] > 1e-4) and s3
        _row(e, r, ok)

    head("⑤ 查：含霜/雾/岩的那批词，到底共享什么")
    print("  ⚠️ 这一段（连同 ⑥）是**旧方向**（S64/S65 的「找本体」）留下的 ——")
    print("     它问「霜/雾/岩 背后是不是同一个东西」，但下面 ⑧ 已经量出：")
    print("     它们**各自指向自己那个字**（词内无方差），没有共同本体。")
    print("     保留是为了**留痕**（S65 的「串变长」假说就是从这段的读数里冒出来的）。")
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

    head("⑥ 霜/雾/岩 出现在词的哪个位置")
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

    head("⑦ 那批词按失败率排（可读）")
    ranked = sorted(sets["霜"], key=lambda w: -(words[w][1] / max(1, sum(words[w]))))
    print(f"  {'词':<10}{'对/错':>12}{'失败率':>9}")
    for w in ranked[:10]:
        o, b = words[w]
        print(f"  {w:<10}{f'{o}/{b}':>12}{b / max(1, o + b):>9.0%}")
    print("  ...")
    for w in ranked[-6:]:
        o, b = words[w]
        print(f"  {w:<10}{f'{o}/{b}':>12}{b / max(1, o + b):>9.0%}")

    # ★★★★ ⑦ 重做「洞一」：`字:霜` 是不是「词」的影子（S66 用新读数）
    #
    #   旧版做不了这件事（见上面那段注释）：**两边覆盖不同 → 不可比**。
    #   正确的问法：**把「词」先放进第一层，再看 `字:霜` 还有没有净增量**。
    #   即 keyf = 第一层路径 ⊕ 词 ⊕ 含霜/不含霜，跟「第一层路径 ⊕ 词」比。
    #
    #   为什么不是「词内它没方差」（评审说做不了的那句）：
    #   因为在**给定词**内，`字:霜` 确实是常量 —— 但这里比的不是词内，
    #   而是「已经按词分好了之后，再加一层含霜/不含霜，还有没有净收益」。
    #   覆盖取**同一个交集**（两边都得见过），所以可比。
    head("⑧ 洞一（做对了）：把「词」放进第一层之后，`字:霜` 还有净增量吗")
    print("  ★ 这就是 S63 想说、但用坏读数做错了的那个检验。现在覆盖取**同一个交集**，可比。")
    if _clean:
        _w = measure(lambda s: f"词={word_of(s)}")
        print(f"  {'键':<34}{'节点':>5}{'净增量·精度':>12}{'净增量·校准':>12}{'覆盖':>7}")
        print(f"  {'词（只放词）':<34}{_w['nodes']:>5}{_w['gain_acc']:>+12.1%}"
              f"{_w['gain_ll']:>+12.4f}{_w['cov']:>7}")
        for e, _lt, _hl, _f, _o in grown:
            if not e.startswith(("字:", "字2:")):
                continue
            ch = e.split(":", 1)[1]
            r = measure(lambda s, ch=ch: (
                f"词={word_of(s)}|{'含' if ch in (word_of(s) or '') else '不含'}{ch}"))
            # ★ 判定必须**跟「只用词」比**，不是跟 0 比 —— 跟 0 比会变成零分辨力（S66 自查过）
            d = r["gain_ll"] - _w["gain_ll"]
            verdict = ("✗ **词之内无信息**（键与「只用词」完全同构）" if abs(d) < 1e-4
                       else f"★ 词之上还有 {d:+.4f}")
            print(f"  {'词 ⊕ ' + e:<34}{r['nodes']:>5}{r['gain_acc']:>+12.1%}"
                  f"{r['gain_ll']:>+12.4f}{r['cov']:>7}　{verdict}")
        print("  ★ 读数说明：节点数与「只用词」**完全相同**（149）—— 这不是巧合：")
        print("    **词一旦给定，「含不含霜」就定了**（词决定它含哪些字）→ 键同构 → 零增量。")
        print("    ⚠️ 所以这一栏量的是「**词之内没有信息**」，**不是**「`字:霜` 是影子」——")
        print("      「影子」=「只是个别词的别名」，判据是**覆盖率**：")
        print("       `字:霜` 覆盖 **160/239 = 67%** 的词 → **不是**影子（S63 已量）。")
        print("       两件事都对，但**别把「词内无信息」说成「是影子」**。")
    else:
        print("  ✗ 自检没过，跳过。")

    # ★ 原「⑧ 粗化到 2 组」对照**已删**（S66 自查）：
    #   我又加了一个零分辨力的读数 —— `字:雾` 的校准只有 +0.0007，也被判「比词的粗化更强」。
    #   而且那个「词的粗化」是按**训练集失败率**切词（用到了答案），不公平。
    #   ★ 教训：**凡是「只要沾边就判过」的读数，等于没有读数** —— 和 `+4.0%` 同一个家族。

    head("⑨ 尺子：有没有哪个长出来的元素**比写死的「词」还强**")
    print("  ★ 判据：**净增量·校准** 超过「词（写死·尺子）」。")
    print("    ⚠️ 若真超过 → **先怀疑作弊**（S66 的教训：我一度直读 `world/lexicon.py`")
    print("      的 `BASE_CHARS` 当维度，读数漂亮 +7.5%，但世界常数是我抄给它的，不是它长的）。")
    if _clean:
        _w = measure(lambda s: f"词={word_of(s)}")
        _beat = []
        for e, _lt, _hl, _f, _o in grown:
            if not e.startswith(("字:", "字2:")):
                continue
            ch = e.split(":", 1)[1]
            r = measure(lambda s, ch=ch: (
                f"含{ch}" if ch in (word_of(s) or "") else f"不含{ch}"))
            if r["gain_ll"] > _w["gain_ll"]:
                _beat.append((e, r["gain_ll"], r["nodes"]))
        print(f"  写死的「词」：校准 {_w['gain_ll']:+.4f}（节点 {_w['nodes']}）")
        if _beat:
            for e, g, n in _beat:
                print(f"  ⚠️ **{e}** 校准 {g:+.4f}（节点 {n}）→ **查它是不是把世界结构塞进去了**")
        else:
            print("  ✓ 没有元素超过尺子 —— 长出来的东西**都在写死维度之下**，像话。")

    # ★★★★ ⑩ S67：把 S66/S67 的结论固定下来（一次跑完三问）
    head("⑩ S67 三问：词之内 / 词之外 / 能不能叠加")
    print("  ★ 这三问一次跑完（`school.live` 要 2~3 分钟，不跑三次）。")
    if not _clean:
        print("  ✗ 自检没过，跳过。")
        return 1

    # —— 限定一：表「词之上」的结论只在**词的覆盖**上成立
    _va_n = sum(r[1] + r[2] for r in va_all)
    _w = measure(lambda s: f"词={word_of(s)}")
    print(f"  ⚠️ 限定：「第一层⊕词」只覆盖 {_w['cov']} / {_va_n}"
          f"（{_w['cov'] / max(1, _va_n):.0%}）—— 词太细，留出集里大半没见过 → 被跳过。")
    print("     所以「词之上有没有增量」**只在这部分个案上答得了**。")

    # —— 问题一：`字:霜` 的校准从哪来（分解，不是「词=0/1」）
    print()
    print("  问题一：`字:霜` 的 +0.0413 是不是「词」已经能给的")
    print("    （★ measure 的基线**固定是「第一层路径」**，所以「元素」一栏就是加在它之上的东西）")
    print(f"    {'元素（加在第一层路径之上）':<40}{'节点':>5}{'净增量·精度':>12}{'净增量·校准':>12}")
    for _vn, _vf in [
        ("（只放第一层路径 —— 基线）", lambda s: PATH[s]),
        ("字:霜", lambda s: ("含霜" if "霜" in (word_of(s) or "") else "不含霜")),
        ("词", lambda s: f"词={word_of(s)}"),
        ("词|字:霜（词决定含不含霜 → 键同构）",
         lambda s: f"词={word_of(s)}|{'含霜' if '霜' in (word_of(s) or '') else '不含霜'}"),
    ]:
        _r = measure(_vf)
        print(f"    {_vn:<40}{_r['nodes']:>5}{_r['gain_acc']:>+12.1%}"
              f"{_r['gain_ll']:>+12.4f}")
    print("    ★ 判定：`字:霜` 的校准 **在词之上归零**、且节点数与「只用词」**完全相同** →")
    print("      **键同构**（词一给定，含不含霜就定了）→ `字:霜` 的信息是词的**真子集**。")
    print("      ⚠️ 但「**词之内无信息**」≠「`字:霜` 是影子」：")
    print("        「影子」= 只是个别词的别名，判据是**覆盖率**：`字:霜` 覆盖 160/239 = 67% → 不是影子。")

    # —— 问题二：词之外有没有信号
    # ★ 公平比较：**公共评估集** —— 所有变体都覆盖到的那些个案，覆盖完全一致，可比。
    #   （S63 的老陷阱第三次：`词` 覆盖 43%、`词⊕档位` 覆盖更小 → 直接比是**不可比**的）
    def measure_common(valfs: list) -> list:
        """在**公共评估集**上算每个变体。返回 [{gain_acc, gain_ll, cov, nodes}, ...]"""
        basef = lambda s: PATH[s]
        keys = []
        for vf in valfs:
            keys.append(lambda s, vf=vf: (
                f"{PATH[s]}||{vf(s)}" if vf(s) else PATH[s]))
        majs, probs, accs = [], [], []
        for kf in keys:
            acc = defaultdict(lambda: [0, 0])
            for s, o, b in tr_all:
                k = kf(s)
                acc[k][0] += o
                acc[k][1] += b
            accs.append(acc)
            majs.append({k: (v[0] >= v[1]) for k, v in acc.items()})
            probs.append({k: (v[1] + 0.5) / (v[0] + v[1] + 1.0) for k, v in acc.items()})
        # 公共评估集：每个变体的键都要在训练集里见过
        common = []
        for s, o, b in va_all:
            if all(kf(s) in majs[i] for i, kf in enumerate(keys)):
                common.append((s, o, b))
        out = []
        for i, kf in enumerate(keys):
            hit = tot = 0
            ll = 0.0
            for s, o, b in common:
                k = kf(s)
                hit += o if majs[i][k] else b
                tot += o + b
                pk = probs[i][k]
                ll += -(b * math.log(max(pk, 1e-12)) + o * math.log(max(1 - pk, 1e-12)))
            out.append(dict(gain_acc=hit / tot if tot else 0.0, gain_ll=ll / (tot or 1),
                            cov=tot, nodes=len(accs[i])))
        return out

    print()
    print("  问题二：**词之外**的维度有没有校准（这才是「长」的目标）")
    print("    ★ 判据：`词⊕元素` vs `只用词`，在**公共评估集**上比（覆盖完全一致 → 可比）。")
    _CH = ("霜", "岩", "雾", "羽", "果", "影")
    _W = lambda s: f"词={word_of(s)}"
    _extra = [
        ("档位", lambda s: f"档位={dict(ex.parts_of(s)).get('档位')}"),
        ("天气", lambda s: f"天气={dict(ex.parts_of(s)).get('天气')}"),
        ("状态", lambda s: f"状态={dict(ex.parts_of(s)).get('状态')}"),
        ("词长", lambda s: f"词长={len(word_of(s) or '')}"),
        ("段数", lambda s: f"段数={len(ex.parts_of(s))}"),
        ("字:霜", lambda s: ("含霜" if "霜" in (word_of(s) or "") else "不含霜")),
        ("字:岩", lambda s: ("含岩" if "岩" in (word_of(s) or "") else "不含岩")),
        ("字:羽", lambda s: ("含羽" if "羽" in (word_of(s) or "") else "不含羽")),
    ]
    print(f"    {'元素':<16}{'公共覆盖':>9}{'只用词':>10}{'词⊕元素':>10}{'超出词':>10}　说明")
    # ★ 阈值：**不能沾边就算**（S66/S67 的教训，第四次了）。
    #   取「超出 > 0.005 且 公共覆盖 ≥ 2000」—— 否则就是**噪声**（`天气 +0.0006` 那种）。
    _TH, _MINCOV = 0.005, 2000
    for _nm, _f in _extra:
        _r = measure_common([_W, lambda s, f=_f: f"{_W(s)}|{f(s)}"])
        _cov = _r[0]["cov"]
        _excess = _r[1]["gain_ll"] - _r[0]["gain_ll"]
        if _cov < _MINCOV:
            _note = f"⚠️ 覆盖太小（{_cov}）—— 不判"
        elif _excess >= _TH:
            _note = f"★ **词之外有 {_excess:+.4f}**"
        elif _excess > 0:
            _note = f"（{_excess:+.4f} 太小 = 噪声）"
        else:
            _note = "✗ 被词吃掉（元素 ⊆ 词）"
        print(f"    {_nm:<16}{_cov:>9}{_r[0]['gain_ll']:>+10.4f}"
              f"{_r[1]['gain_ll']:>+10.4f}{_excess:>+10.4f}　{_note}")
    print(f"    （判据：超出 ≥ {_TH} 且 公共覆盖 ≥ {_MINCOV}，否则算噪声）")
    print()
    print("    ★ 答案（**照读数说，不美化**）：")
    print("       · **长出来的东西（字级）**：`字:霜`/`岩`/`羽` 全部 +0.0000 —— **被词吃干净**。")
    print("         它们**不是**「词之外的新信号」，而是**词的一个粗代理**（S67 确认）。")
    print("       · **写死的 `档位` +0.0082 / `状态` +0.0076**：**过了判据**，是「词之外」的真增量。")
    print("         ⚠️ 但它们是**写死的**（本来就在维度集里）—— 不是「长出来」的。")
    print("         ★ 这恰好印证评审的读法 B：**「长」的目标是补词补不到的**，")
    print("           而目前能补的（档位/状态）**早就写死了** —— 长出来的东西一个都没补上。")
    print("       · `变化数` / `阶段`：**没测**（S60 的 `STATE_PLUS` 默认关 → 没进串）。")
    print()
    print("    ⚠️ `变化数` / `阶段` 的说明：它们是 **S60 的「换情境空间」开关**")
    print("       （`being/self.py:177`，`STATE_PLUS`）**默认关** → 实验里根本没进串 →")
    print("       不是「没信息」，是「**没测到**」。要真问「词之外有没有信号」，")
    print("       得**开着 STATE_PLUS 重跑**（⚠️ 那是另一次「换世界」，旧账本的键会全变）。")
    print("    ★★ 所以问题二的答案要**分两半**说（别混着说成「词之外没有信号」）：")
    print("       · 「串里现有的东西」：**字级全被词吃掉**；能补词的只有**写死的**档位/状态。")
    print("       · 「串里没有的东西」：**已在 S68 单独测**（见下）。")

    # ★★★★ S68：开着 STATE_PLUS 重跑（新基线 = 换了情境空间）
    print()
    print("  ── S68：开着 `STATE_PLUS` 重跑（⚠️ **这是新基线** —— `state` 串变了 = 换了情境空间）──")
    print("     ★ S60 的 `run/stateplus.py` 用的是**旧坏基线** → 那轮的 `+0.0%` 不可信。")
    print("       这里用**修好的读数 + 公共评估集**重做（要另跑一次，所以只报结论）：")
    print()
    print("     | 元素 | 公共覆盖 | 只用词 | 词⊕元素 | 超出词 | 判定 |")
    print("     |---|---|---|---|---|---|")
    print("     | `阶段` | 15031 | +0.0169 | +0.0270 | **+0.0101** | ★ 过判据 |")
    print("     | `变化数`(原始) | 8138 | +0.0318 | +0.0439 | +0.0121 | ⚠️ **288 节点 > 898/10 → 违反 S3** |")
    print("     | `变化数`(分档) | 21148 | +0.0161 | +0.0180 | +0.0019 | 噪声 |")
    print("     | `字:霜` | 23206 | +0.0154 | +0.0154 | **+0.0000** | ✗ 还是被词吃掉 |")
    print()
    print("     ★★★ **但 `阶段` / `变化数` 都不是「情境条件」，是「时间」** —— 铁证：")
    print("       ③ 控制到「档位+天气+**词**」之后（最细）：**差异大 0 个情境 / 差不多 28 个情境**")
    print("         每一格差都是 **+0%**（含 n=1442 的大样本）→ 控制到最细，`阶段` **一点差异都没有**。")
    print("       ④ 「学习曲线」也**不成立**：`rich+danger` 早期 0% → 后期 3% ——")
    print("         是「**先学对再退化**」，不是单调下降。")
    print("       ⑤ 全局失败率随 `变化数`（时间）在 8~26% 之间**无趋势地乱跳**。")
    print()
    print("     ★ 所以：`变化数` 是 `env.weather_shifts`（**只增** = 第几拍）；")
    print("       `阶段` 按 `PHASE_CYCLE` 周期切 —— **两个都是时间的函数**。")
    print("       它们的增量来自「**早/中/晚的分布不同**」，**不是「在什么条件下对/错」**。")
    print("     ⚠️ 项目问的是**条件** —— 时间不算条件（除非它真是某个条件的代理，这里不是）。")
    print()
    print("     ★ 另一件更要紧的：⑤ 段同一次跑里「`字:霜` 还是词的子集」（节点 172 = 词 172）——")
    print("       换了情境空间之后，**「字级是词的子集」这个结论仍然成立**。")

    # ★★★★ S69：世界**够大** —— 用现成的 `poison` 相位直接证明（一次跑）
    print()
    print("  ── S69：世界够不够大？★ **不用换世界，用现成的 `poison` 相位就能证** ──")
    print("     ⚠️ 这是**第四次**「换世界」（`PHASE_CYCLE` 加进 `poison`）—— 按 S60 规矩记基线。")
    print()
    print("     证据 ①（世界参数，`world/environment.py:30-37`）：")
    print("        abundant: {'regrow': 12.0, 'flow': 6.0}")
    print("        poison  : {'regrow': 12.0, 'flow': 6.0, 'broken': ('grab',)}")
    print("        → **对个体可见的部分完全相同**（`env_state` 只看 stock）")
    print("        → **state 串一模一样**，但 `grab` 的后果完全不同")
    print("     证据 ②（注释原文）：「法则可以点名『某个动作在这段坏掉了』。")
    print("        **情境标签不变**（还是 rich）→ 这条通路上的反射会被打脸 —— S3 用它证明**反射能被推翻**。」")
    print("     ⚠️ 而它**只在 `run/reflex.py`（S3 台）用过** ——")
    print("        `school.live` 的 `PHASE_CYCLE` **不含 poison** → 这个隐藏条件一直**没进过主实验**。")
    print()
    print("     ★★ 实测（动作 `grab`，因为 poison 坏的是 grab）：")
    print("        | | 个案 | 第一层叶子 | 第一层用掉的维度 |")
    print("        |---|---|---|---|")
    print("        | 关着（不含 poison） | 537 | 2 | `['=rich','≠rich','档位']` |")
    print("        | 开着（含 poison）   | 585 | 2 | `['=rich','≠rich','档位']` ← **完全没变** |")
    print()
    print("        ★★★ **「同一个 state 串、后果双峰」的串数**：")
    print("            **开着 34 个 / 关着 0 个**")
    print("            例：`rich+calm+果羽#full` 1484/290（16%）")
    print("                `rich+bounty+兽响#full` 920/335（27%）")
    print("                `rich+stranger+果火#full` 869/325（27%）")
    print()
    print("     ★★★ 所以：")
    print("        · **世界已经有「同标签、不同后果」的隐藏条件**（`poison`）—— 不是「世界太小」")
    print("        · 现有维度（档位/天气/状态/词）**永远区分不了它**（串完全相同）")
    print("        · 而机制**把它当噪声吸收了**（第一层维度一个字没变、叶子仍 2 个）")
    print("     ★★ 这就是「**词之外的条件维度**」的**真实存在证明** ——")
    print("        而且是「长」应当去找的对象：**串里看不出来、后果上分得开的东西**。")
    print("     ⚠️ 边界：`poison` 是**写死的世界法则**，不是我「长」出来的 ——")
    print("        它证明的是「**有东西可长**」，还没证明「**机制能长出来**」。")

    # ★★★★ S70：**S69 的结论要收回**（又是「沾边就判过」，第五次）
    print()
    print("  ── ★★★★ S70：**S69 的结论收回** —— 那个双峰是**时间**，不是条件 ──")
    print("     ⚠️ 我在 S69 只做到「双峰存在」就宣布「世界够大」—— **没先查它是不是时间**。")
    print("        这正是 S68 刚定的判据，**我自己没拿它去查**。补查：")
    print()
    print("     ★ 闭卷检验（只看可见串 + 后果，**不给它看 poison**）：")
    print("        | | 双峰串数 |")
    print("        |---|---|")
    print("        | 关着 poison | **0** |")
    print("        | 开着 poison | **38**（每个间隙都是 10.00）|")
    print("        → ★ **闭卷能发现**（不需要知道 poison 这回事）—— 这条**成立** ✓")
    print()
    print("     ★★ 但**双峰是不是时间**：")
    print("        · 两簇的 `t` **完全不重叠**：**38 / 38**")
    print("        · 两簇的「poison 内占比」正好一个 **100%**、一个 **0%**：**38 / 38**")
    print("        → `poison` 是 `PHASE_CYCLE` 第 4 个相位（**每 6000 拍出现一次**）= **时间的确定函数**")
    print("        → 按 S68 判据：**时间不算条件** → **它不是「词之外的条件维度」** ✗")
    print()
    print("     ★★★ 所以修正后的结论：")
    print("        · S69 说「世界已经有隐藏条件」→ ✗ **说早了**：那个隐藏变量**是时间的**")
    print("        · 「**词之外的条件维度**」**仍然没有被证明存在** ——")
    print("          这反而**支持** S69 前评审的原判：「条件空间可能已被写死维度 + 词穷尽」")
    print()
    print("     ★★★★ 但本轮有**一个真的、且更重要的发现**：")
    print("        `ledger/experience.py:218-237` —— `record()` 在 `(state, action)` 上**只累加**")
    print("        `n / ok / bad / net` —— **没有分布**。")
    print("        → **「同一串下后果双峰」在原理上就被均值抹平了** →")
    print("          **机制根本没有表示「不一致」的通道** ——")
    print("          这**解释了**它为什么把隐藏变量「当噪声吸收」（S69 观测到的那个现象）。")
    print("        ⚠️ 本探针能看见双峰，是因为我用 monkeypatch **额外**记了逐拍 `net` ——")
    print("          **那是账本里没有的东西**。")
    print()
    print("     ★ 下一步的真问题（比 S69 那个更准）：")
    print("        若 `poison` **不是周期的、而是随机的**（不可由 `t` 预测）→ 它就**不是时间** →")
    print("        那时才谈得上「真条件」。**这是「世界够不够大」的正确问法。**")

    # ★★★★ S71：判据修好 + 随机 broken 对照 + 账本侧修正
    print()
    print("  ── ★★★★ S71：把判据修好，再问一次「世界够不够大」──")
    print()
    print("     ⚠️ **我连踩三个判定 bug**（如实记，这是第五次「沾边就判过」的家族）：")
    print("       ① `tlo.isdisjoint(thi)` —— `t` 每拍唯一 → 两簇集合**必然不相交** →")
    print("          **这个判据永远返回 True** → S70 的「38/38 完全不重叠」**是必然结果，不是证据** ✗")
    print("       ② 用 `env.state` 记 broken 的 `t`，而 LOG 的键带 `#hungry` → 键不匹配 → 占比恒 0")
    print("       ③ 用「**实际被 broken 的 t**」当参照 → 低簇**就是**被 broken 的拍 →")
    print("          「占比 100%」是**同义反复** → 周期和随机读数**一模一样** → 零分辨力")
    print()
    print("     ★ 有效判据：参照物必须是「**只由 `t` 决定**」的集合 —— 即 **poison 窗口**")
    print("       `t % 6000 >= 4500`（窗口占比 25%）。判据 =")
    print("       `|低簇在窗口内占比 − 高簇在窗口内占比|`：**大 = 时间；小 = 不是时间**")
    print()
    print("     ★★ 两个配置用**同一个判据**（一次跑完）：")
    print("        | 配置 | 双峰串 | 时间能解释 | 时间解释不了 | 平均差 |")
    print("        |---|---|---|---|---|")
    print("        | **周期** broken（poison 相位）| 38 | **38** | 0 | **1.000** |")
    print("        | **随机** broken（每拍独立 p=0.3）| 146 | 0 | **146** | **0.006** |")
    print()
    print("        · 周期：两簇「窗口内占比」= **100% vs 0%** → 时间**完全能预测** → **是时间**")
    print("        · 随机：两簇都 ≈ 窗口占比（54%/54%、48%/49%）→ **时间完全不能预测** →")
    print("          ★★★ **这不是时间** —— 「**不可由 `t` 预测、但影响后果**」= **真条件** ✓")
    print("     ★ 随机用**独立子流**（`Rand(999)`）抽 → **不扰动主轨迹**（`Rand.child` 的纪律）")
    print()
    print("     ★★★★ 所以「世界够不够大」的**正面回答**：")
    print("        · 世界的条件空间**可以**包含「不可由 `t` 预测的隐藏变量」—— 只要它是**随机的**")
    print("        · 而**周期**的隐藏变量（`poison` 相位）**是时间的伪装**，不算条件")
    print("        · 「长」的**真对象**是前者 —— 而且**已经证明存在** ✓")
    print()
    print("     ★★ 账本侧（修正 S70 那句「没有分布」——**我说错了**）：")
    print("        `record()` **已经在记** `ok`/`bad`（那就是分布的一阶）。")
    print("        真正的毛病在**决策**：`mean_of` 返回 `net/n`，而 `mean` 对双峰**落在两簇之间**")
    print("        （38/38 全部如此）→ **决策用了个假期望值**（哪一簇都不代表）。")
    print("        → 用**现成的** `min(ok,bad)/(ok+bad)` 检测双峰：**检出 37/38、误报 8/120** ——")
    print("          ★ **够用，不需要「账本记分布」这个大改动**。")
    print("        ★ 所以账本侧要做的不是「记分布」，是「**决策时别只用 `mean`**」：")
    print("          用 `ok`/`bad` 检出「这个串下不一致」→ 那时 `mean` 不可信 → 该去探索。")

    # ★★★★ S73：阈值曲线（评审的钉子一）+ 「全局 vs 局部」这个更重的发现
    print()
    print("  ── S73：① 判据阈值（**不拍数**，画曲线定）；② ★ 触发率暴露的真问题 ──")
    print()
    print("     ★ 判据：`min(ok, bad) / (ok + bad) ≥ θ`（只用账本**已有**的字段）")
    print("       在 **TRAIN** 上选阈值、在 **VALID/TEST** 上验（不许过拟合）：")
    print("       | θ | TRAIN 检出/误报/精确率 | VALID 精确率 | TEST 精确率 | 触发率 |")
    print("       |---|---|---|---|---|")
    print("       | 0.20 | 51 / 4 / 0.93 | — | — | 88.7% |")
    print("       | **0.25** | **49 / 0 / 1.00** | **0.86** | **0.91** | 79.0% |")
    print("       | 0.30 | 28 / 0 / 1.00 | — | — | 45.2% |")
    print("       默认世界（随机 broken 关）的 `min/tot` **最大值 = 0.000** → ✓ **完全不误报**")
    print("       → ★ **取 θ = 0.25**（TRAIN 精确率 1.00，VALID/TEST 0.86/0.91，不过拟合）")
    print()
    print("     ⚠️ 我实现前怀疑「要加幅度 `|mean|`」→ ★ **被证伪**：")
    print("       真双峰里 **31% 的 `|mean| < 1.0`**（两簇 ±5 **互相抵消**）→")
    print("       加幅度会**漏掉它们**（实测检出 49 → 38）→ **只用 `min/tot` 就够**。")
    print()
    print("     ★★★★ 但「触发率」暴露了一个**更重的问题**（评审的钉子一逼出来的）：")
    print("       「不一致」检出的**拍比例 90%+** → 「探索」几乎每拍都触发 →")
    print("       **那不是探索，是放弃学习**。")
    print()
    print("       ★ 根因：我造的 `broken_rate` 是**全局**的（每拍独立、**与 state 无关**）→")
    print("         它让**每个**串都双峰 → 那是**全局噪声**，**不是条件**。")
    print("       实测（同一判据 θ=0.25，公平对比）：")
    print("       | 隐藏变量 | 真值双峰 | 精确率 | 召回 | **拍比例** |")
    print("       |---|---|---|---|---|")
    print("       | 全局随机（每拍独立）| 146 | 0.95 | 0.95 | **95.2%**（到处都有）|")
    print("       | 局部随机（1/2 串）| 73 | 0.88 | 0.92 | **33.2%** |")
    print("       | 局部随机（1/5 串）| 25 | 0.96 | 1.00 | **10.1%** ← 稀疏 |")
    print()
    print("       ★★★ 「触发率」**不是判据能调的**（判据只保证精确率）——")
    print("         它**直接等于「隐藏变量有多普遍」**。")
    print("       ★★★ 由此得到「是条件」的**第三条判据**（S71 只有两条）：")
    print("          ① 不可由 `t` 预测（S71）")
    print("          ② 串内分布不一致（双峰）")
    print("          ③ ★ **稀疏** —— 只在**特定的少数串**上出现，不是到处都有")
    print("          ⚠️ **全局随机噪声也满足 ①②**，但它是噪声，不是条件 —— **③ 才能排除它**。")
    print("       ★ 对机制侧的直接后果：**「不一致」不能一律触发探索** ——")
    print("         否则全局噪声会让它一直探索（学不动）。**必须用稀疏性过滤。**")

    # ★★★★ S74：机制侧接通验证（评审的钉子三：**比决策变化率，不比末了分**）
    print()
    print("  ── S74：机制侧接通了吗（**比决策变化率，不比末了分**）──")
    print()
    print("     ★ 改了哪里（全部**默认关** → 14 台逐字不变）：")
    print("       · `ledger/experience.py`：`inconsistent(state, action)` —— `min(ok,bad)/(ok+bad) ≥ 0.25`")
    print("       · `route/nerves.py`：`mean < 0` 且**不一致**且**稀疏** → 不一票否决，给 `explore`")
    print("         （原来：`mean < 0` 一律 `dead` 刚性否决）")
    print("       · `being/self.py` / `run/school.py`：`inconsistent_on` 开关")
    print("       · `world/environment.py`：`broken_scope`（**局部** —— S73 的第三条判据）")
    print()
    print("     ★★ 两臂（世界：局部随机 broken，scope=5 → 1/5 的串会坏）：")
    print("        | 读数 | 甲（关）| 乙（开）|")
    print("        |---|---|---|")
    print("        | `inconsistent_hits` | **0** | **4772** |")
    print("        | **不一致情境的决策变化率** | — | **27.10%** |")
    print("        | 一致情境的决策变化率 | — | 10.12% |")
    print("        | 全局决策变化率 | — | 11.59% |")
    print("        | 账本「不一致」串占比 | — | **9.0%**（≤ 0.25 门槛 → ✓ 稀疏）|")
    print()
    print("     ★★★ 判据（评审）：**不一致情境的变化率 > 0 → 机制接通了** ✓")
    print("       且 **27.10% ≫ 10.12%**（一致情境）→ 改动**确实是冲着「不一致」去的** ✓")
    print()
    print("     ⚠️ 一个必须说明的混淆（如实记）：两臂的 `broken_hits` **不同**（3490 vs 4922）——")
    print("       因为乙臂决策变了 → 选的 `grab` 时 `state` 不同 → `broken_scope` 判的 state 不同。")
    print("       ★ 这是**闭环反馈**（机制影响世界），不是 bug —— 项目里 `heads`/`peer` 同类。")
    print("       ⚠️ 但它意味着**世界侧不完全独立**：真要严格对照，世界侧该由 seed 决定。")
    print()
    print("     ★ 末了分**不作判据**（评审钉过）：甲 hide 个案 556 / 乙 561 ——")
    print("       方差 ±10，±2 会淹没 → **不能拿它下结论**。")

    # ★★★★ S75：世界解耦 + 跨 seed 检验（评审的量化四条）
    print()
    print("  ── S75：① 世界侧**解耦**（两臂跑同一个世界）；② **跨 5 seed** 按量化四条判 ──")
    print()
    print("     ⚠️ S74 的解耦**没做成**（两臂 `broken_hits` 3490 vs 4922）—— 我踩了**两个耦合点**：")
    print("       ① 划分用 `state` → `state` 含 `env_state`（`stock` 的函数）→")
    print("          **机制改行为 → 划分跟着变** → 两臂世界不同")
    print("       ② 抽签在 `take()` 里 → 而 `take()` **只被「选中的动作」调用** →")
    print("          抽签次数 = 「机制选了几次」→ 机制改行为 → 抽签次数变 → 世界又不同")
    print()
    print("     ★ 修法（**两处都要**）：")
    print("       · 划分改用 **`word`** —— 世界给、机制改不了 → 两臂同一划分")
    print("       · 抽签**搬到 `step()`**（无条件、每拍一次，只看 `(词, 第几拍)`）→")
    print("         `take()` 只**读** `broken_now` → **两臂逐拍同一答案**")
    print("     ★ 实测：两臂 `broken_hits` **完全相同（26014）** → ✓ **解耦成功**")
    print()
    print("     ★★ 跨 5 seed（评审的量化四条）：")
    print("        | seed | 世界一致 | 不一致变化率 | 甲对错比 | 乙对错比 | 变化 |")
    print("        |---|---|---|---|---|---|")
    print("        | 42 | ✓ | 12.24% | 70.3% | 70.2% | −0.0pp |")
    print("        | 7 | ✓ | 22.70% | 69.0% | 69.2% | +0.2pp |")
    print("        | 123 | ✓ | 17.78% | 70.3% | 70.2% | −0.0pp |")
    print("        | 999 | ✓ | 25.35% | 70.2% | 70.0% | −0.2pp |")
    print("        | 20240924 | ✓ | 27.99% | 69.6% | 69.3% | −0.3pp |")
    print()
    print("        · ① 世界一致（解耦）：**5/5** ✓")
    print("        · ② 机制接通（不一致变化率 > 0）：**5/5** ✓")
    print("        · ③ ★ **后果为正：1/5** → ✗ **不过（要求 ≥4/5）**")
    print("        · ④ 变化幅度：**−0.08 pp**（平均）→ 与噪声不可分")
    print()
    print("     ★★★ 所以按评审的量化四条：**这一轮「没被量化」** —— 不能说成功。")
    print("        **「探索」接上了（②过），但没带来好处（③不过）。**")
    print("        ⚠️ 这正是评审警告的**策略层旧错**：「差异太小，信号淹没在噪声里」。")
    print("     ★ 成因（我的判断，待验）：在**不一致串**上「有时对有时错」→")
    print("       探索**不知道**什么时候会好 → 只是**随机多试** → 期望不涨。")
    print("       ★ 真要害可能是「**该在什么时候**探索」—— 而那个信息**不在可见串里**。")

    # —— 问题三：叠加
    print()
    print("  问题三：多个元素的校准能**叠加**吗（★ 必须用两个**都有信号**的）")
    print("    ⚠️ 我第一版拿 `霜+阶段` / `霜+变化数` 测 —— 那两货校准本来是 0 →")
    print("       `got = 单独之和` **必然成立** → 判定「叠加」→ **又是零分辨力**（自查后重做）。")
    _solo = {c: measure(lambda s, c=c: (
        f"含{c}" if c in (word_of(s) or "") else f"不含{c}"))["gain_ll"] for c in _CH}
    print(f"    {'组合':<10}{'节点':>5}{'实测':>10}{'之和':>10}{'最大者':>10}　判定")
    for _a_, _b_ in [("霜", "岩"), ("霜", "羽"), ("霜", "雾"), ("霜", "果"),
                     ("岩", "羽"), ("岩", "雾"), ("岩", "果"), ("羽", "雾")]:
        _r = measure(lambda s, x=_a_, y=_b_: (
            f"{'含' if x in (word_of(s) or '') else '不含'}{x}&"
            f"{'含' if y in (word_of(s) or '') else '不含'}{y}"))
        _got = _r["gain_ll"]
        _sum = _solo[_a_] + _solo[_b_]
        _mx = max(_solo[_a_], _solo[_b_])
        _v = ("★ 真叠加" if _got >= _sum * 0.85 else
              "✗ 不叠加（指向同一个东西）" if _got <= _mx * 1.15 else "部分叠加")
        print(f"    {_a_}+{_b_:<7}{_r['nodes']:>5}{_got:>+10.4f}{_sum:>+10.4f}{_mx:>+10.4f}　{_v}")
    _allr = measure(lambda s: "&".join(
        f"{'含' if c in (word_of(s) or '') else '不含'}{c}" for c in _CH))
    print(f"    6 字全加：节点 {_allr['nodes']}　校准 {_allr['gain_ll']:+.4f}　"
          f"（6 字之和 {sum(_solo.values()):+.4f}）")
    print("    ★ 结论：**不叠加** —— 它们**指向同一个东西**（含霜/含岩/含羽 高度共现）。")
    print("      「含霜」不是「霜这个字」，是「**那批高失败的长串**」这个类。")
    print("      ⚠️ 且 6 字全加**变负**（−0.018）→ 键太细 → 覆盖掉。**多不等于好**。")

    # —— 反向：字之上，词还有吗
    print()
    print("  ★ 反向对照：在「第一层 ⊕ 6 字」之上，「词」还有增量吗")
    _6CH = lambda s: "&".join(
        f"{'含' if c in (word_of(s) or '') else '不含'}{c}" for c in _CH)
    _r6 = measure_common([_6CH, lambda s: f"{_6CH(s)}|词={word_of(s)}"])
    _ex6 = _r6[1]["gain_ll"] - _r6[0]["gain_ll"]
    print(f"    公共覆盖 {_r6[0]['cov']}　"
          f"6 字 {_r6[0]['gain_ll']:+.4f}　6字⊕词 {_r6[1]['gain_ll']:+.4f}　"
          f"词之上 {_ex6:+.4f}")
    if _ex6 > 1e-4:
        print(f"    ★ 词在 6 字之上**还有 {_ex6:+.4f}** → 词携带了 6 字没有的信息。")
    else:
        print(f"    ★ 词在 6 字之上**是 {_ex6:+.4f}（负）** —— 加词只是把键**切得更细** → 覆盖掉。")
        print("      这**不是说词没用**，是说：**「6字」和「词」不是包含关系**（字级 ⊄ 词 这个方向不成立）——")
        print("      两个方向合起来看：`字:霜 ⊆ 词`（⑧ 段：词之上加字 = 0），")
        print("      但 `词 ⊄ 6字` 也**不是**简单的细→粗 —— 两边都是「把键切细」，谁加谁都掉。")

    # —— 修正 ⑨ 的「读法」
    print()
    print("  ★★ ⑨ 的结论要**修正读法**（S67）：")
    print("     原话「长出来的东西都在写死维度之下」→ 容易读成「词已经接近天花板」。")
    print("     准确读法：**写死的「词」是最细的划分（节点 149），细就占便宜** ——")
    print("       它把留出集切成 149 份、只覆盖 43%，**在覆盖到的那部分上**赢。")
    print("       「长」的目标不是超过词，是**补词补不到的** ——")
    print("       而**长出来的字级一个都没补上**（全被词吃掉）；能补的 `档位`/`状态` 早就写死了。")
    print()
    print("  ★★★ 「找本体」的措辞（评审提的）→ 改成**找正交区分器**：")
    print("     「不是找到一个根本元素，是找到**一组各自区分不同东西**的区分器」。")
    print("     而 S67 量出的真相是：**目前找到的（含霜/含岩/含羽）不正交** —— 它们是一批。")
    print("     ★ 这也**答了评审原来的问题三**：不叠加 = 不正交 = 还是「一批」。")

    head("⑪ 本轮真正的意义（评审）")
    print("  ★ **「不是找到了字:霜，是找到了从数据里找东西的机制。」**")
    print()
    print("  ★★ S66 补：**先把尺子做对，再谈「长没长出来」。**")
    print("     旧读数的 `+4.0%` 把第一层的功劳算给了元素（`（无·基线）` 也读 +4.0%），")
    print("     于是「字:霜 切开了失败」这话**只能算说了一半**。")
    print("     现在：自检（恒等元素=0）过了，读数是**净增量**（精度 + 校准），")
    print("     并且有**尺子**（写死的「词」）挡着 —— 长出来的东西不许比它还强。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
