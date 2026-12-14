# -*- coding: utf-8 -*-
"""S58 候选维度池 —— 「让维度集从经历里长出来」。

### 评审的判断（S41）

> **A/B/C 三个选项共享同一个前提：维度集不变。**
> 而第二层失败的根因，**恰好是维度集写死**。
>
> **调优**：在给定维度集里，让条件树更好地拆 → **在盒子里优化**。
> **推进**：让**维度集本身能扩展** → **换一个更大的盒子**。

### 这一轮先只做一件事：**量「盒子是不是真的太小」**

从**现有情境串**能提取的候选维度，有没有比那 4 个**写死的**维度更有信息？

★ 不动内核（`parts_of` 被 `harvest` 用，改它会动 14 台）——
  这里**复制一份可扩展的提取器**来诊断。

### margin 随候选数收紧（评审的陷阱预案）

候选越多 → `E[max] > max(E)` 越严重 → `margin` 要更大。
用 Bonferroni 式：`margin = K × se × sqrt(log(n_cand))`。

用法：`python run/featpool.py --action hide --ticks 240000`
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

# 现在**写死的**那 4 个
FIXED = ("档位", "天气", "状态", "词")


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
    if h == 0:
        return "TEST"
    if h in (1, 2):
        return "VALID"
    return "TRAIN"


# ★★★ 候选维度池：**从情境串里能提取的全部特征**（不只是那 4 个前缀）
def candidate_features(state: str) -> dict:
    """把 `state` 串拆成 `{维度名: 值}` —— 维度集**可扩展**的地方。

    ⚠️ **S67 修 bug**：这里原来按 `|` / `=` 切串，但**实际串不是那个格式**。
       实际串（repr 实测）：

           'rich+calm+霜风#hungry'

       原解析器读出来是 `{'段数':'1','符号串':'无','首符号':'无','有数字':'无'}`
       —— **写死的 4 个维度一个都没解析到** → 于是每个候选都退化成**常数键**
       （节点数 2、增量 0）→ **S58/S59 那一整轮「候选池」读数全废**。

    ★ 现在用项目自己的解析器 `ex.parts_of`（S35 修过它的 bug），**不再自己切串**。
    """
    ps = ex.parts_of(state)          # [(档位,rich), (天气,calm), (词,霜风), (状态,hungry)]
    kv = dict(ps)
    f = {}
    # —— 现有（写死的 4 个）
    for d in FIXED:
        if d in kv:
            f[d] = kv[d]
    # —— ★ 新候选（全部从串里推导，不需要 history）
    if "词" in kv:
        w = kv["词"]
        f["词首字"] = w[0] if w else "空"
        f["词尾字"] = w[-1] if w else "空"
        f["词长"] = str(len(w))
        f["词中字"] = w[len(w) // 2] if w else "空"
    # 段数（情境有几个坐标：档位/天气/词/状态）
    f["段数"] = str(len(ps))
    # ⚠️ 原来还有「符号串 / 首符号 / 有数字」三个候选 —— **已删**（S67）：
    #   「符号串/首符号」指的是 `=rich` / `≠rich` 那种前缀符号，
    #   那是 `ledger/extract.py` **内部路径**的表示，**实际 state 串里没有**；
    #   「有数字」在实际串里恒为「无」（串里根本没有数字）。
    #   三个都是**恒常数** → 放进池里只会让 `margin` 无谓收紧，是假候选。
    return f


ALL_DIMS = tuple(sorted(set(FIXED) | {
    "词首字", "词尾字", "词长", "词中字", "段数",
}))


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


def gain_of(node, rows_tr, rows_ev, dim: str | None) -> tuple[float, int]:
    """粗化增益：键 = 第一层路径 ⊕ 这一个维度。返回 (相对不粗化的增益, 覆盖数)。"""
    if not rows_tr or not rows_ev:
        return 0.0, 0
    acc: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in rows_tr:
        lf = ex.match(node, r[0])
        used = {d for d, _v in lf.path}
        feats = candidate_features(r[0])
        tail = f"{dim}={feats[dim]}" if (dim is not None and dim in feats
                                         and dim not in used) else ""
        k = "|".join([p for p in (lf.path and "|".join(f"{d}={v}" for d, v in lf.path) or "",
                                  tail) if p]) or "（根）"
        acc[k][0] += r[1]
        acc[k][1] += r[2]
    maj = {k: (v[0] >= v[1]) for k, v in acc.items()}
    ok_e = sum(r[1] for r in rows_ev)
    bad_e = sum(r[2] for r in rows_ev)
    base = max(ok_e, bad_e) / max(1, ok_e + bad_e)
    hit = tot = 0
    for r in rows_ev:
        lf = ex.match(node, r[0])
        used = {d for d, _v in lf.path}
        feats = candidate_features(r[0])
        tail = f"{dim}={feats[dim]}" if (dim is not None and dim in feats
                                         and dim not in used) else ""
        k = "|".join([p for p in (lf.path and "|".join(f"{d}={v}" for d, v in lf.path) or "",
                                  tail) if p]) or "（根）"
        if k not in maj:
            continue
        hit += r[1] if maj[k] else r[2]
        tot += r[1] + r[2]
    if tot == 0:
        return 0.0, 0
    return hit / tot - base, tot


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=240_000)
    ap.add_argument("--action", type=str, default="hide")
    args = ap.parse_args()

    hr()
    print("  S58 候选维度池 —— 「让维度集从经历里长出来」")
    hr()
    print(f"  ★ 写死的 4 个：{list(FIXED)}")
    print(f"  ★ 候选池共 {len(ALL_DIMS)} 个维度（新增：词首字/词尾字/词长/词中字/段数）")

    _e, being, _l, _t, _c, _p = school.live(
        seed=args.seed, ticks=args.ticks, merge_on=False, extract_on=True)
    rows = cases_of(being.experience, args.action)
    node = being.meta._cond_root.get(args.action)
    if node is None or not rows:
        print("  （没有第一层树 / 没有个案）")
        return 1

    l1_used = set()
    for lf in ex.leaves(node):
        for d, _v in lf.path:
            l1_used.add(d)
    tr = [r for r in rows if part_of(r[0]) == "TRAIN"]
    va = [r for r in rows if part_of(r[0]) == "VALID"]
    te = [r for r in rows if part_of(r[0]) == "TEST"]
    print(f"  个案 {len(rows)}　TRAIN {len(tr)} / VALID {len(va)} / TEST {len(te)}")
    print(f"  第一层叶子 {len(ex.leaves(node))} 个　用掉的维度 {sorted(l1_used)}")

    base_v, _ = gain_of(node, tr, va, None)
    base_t, _ = gain_of(node, tr, te, None)
    n_cand = len(ALL_DIMS)
    se = math.sqrt(0.25 / max(1, len(va)))
    # ★ Bonferroni 式收紧：候选越多，margin 越大
    margin = 1.0 * se * math.sqrt(math.log(max(2, n_cand)))
    head("① 每个候选维度的「粗化增益」（验证集），margin 已按候选数收紧")
    print(f"  验证集 {len(va)} 个 → se {se:.1%}　候选 {n_cand} 个 → "
          f"**margin = se × sqrt(ln {n_cand}) = {margin:.1%}**")
    print(f"  {'维度':<8}{'新维度?':>8}{'验证集相对':>12}{'测试集相对':>12}"
          f"{'覆盖':>8}{'判定':>10}")
    res = []
    for d in ALL_DIMS:
        gv, cv = gain_of(node, tr, va, d)
        gt, _ = gain_of(node, tr, te, d)
        rel_v, rel_t = gv - base_v, gt - base_t
        new = d not in l1_used
        ok = new and rel_v > margin
        tag = "★ 有用" if ok else ("不显著" if rel_v > 0 else "负面")
        res.append((d, new, rel_v, rel_t, cv, ok))
        print(f"  {d:<8}{('是' if new else '否'):>8}{rel_v:>+12.1%}{rel_t:>+12.1%}"
              f"{cv:>8}{tag:>12}")

    head("② 结论：盒子是不是真的太小")
    win = [r for r in res if r[5]]
    pos_te = [r for r in res if r[1] and r[3] > 0 and r[2] > 0]
    if win:
        print(f"  ★★ **有**新维度过了门槛：{[(r[0], f'{r[2]:+.1%}', f'{r[3]:+.1%}') for r in win]}")
        print("  → **盒子确实太小** —— 扩展维度集值得做（下一步：第二层用这些维度重试）")
    else:
        print("  → 没有新维度过门槛。")
        print(f"  ★ 但**方向**上有这些（验证集、测试集都为正的新维度）："
              f"{[(r[0], f'{r[2]:+.1%}', f'{r[3]:+.1%}') for r in pos_te] or '（无）'}")
        print("  → 要么**盒子够大**（新维度没信息），要么**数据量还不够**（看覆盖数）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
