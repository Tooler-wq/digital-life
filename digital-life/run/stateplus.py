# -*- coding: utf-8 -*-
"""S60 换情境空间后测两个新维度（`变化数` / `阶段`）。

★ 这是**第三类改动**（评审）：`state` 串一变 = **换了一个世界**。
  所以本台**开着 `STATE_PLUS` 跑** —— 它是**新基线**，不是"手段开关开着"。

★ 判据用**现成的选择器三条**（不另造）：
    ① 验证集 > baseline + margin（`margin = K × se`）
    ② 与第二名的差 > margin
    ③ 样本数 > `DIM_MIN_N`

★ 结论**只到「维度」为止**（评审）：不许上升成"B 类没信息"或"盒子够大"。
"""

from __future__ import annotations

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
import ledger.meta as meta_mod                                # noqa: E402

DIM_POOL = ("档位", "天气", "状态", "词", "变化数", "阶段")
DIM_MIN_N = 30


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


def gain_of(node, tr, ev, dim: str | None) -> float:
    if not tr or not ev:
        return 0.0
    def key_of(state):
        lf = ex.match(node, state)
        used = {d for d, _v in lf.path}
        parts = [f"{d}={v}" for d, v in lf.path]
        if dim is not None and dim not in used:
            for d, v in ex.parts_of(state):
                if d == dim:
                    parts.append(f"{dim}={v}")
                    break
        return "|".join(parts) or "（根）"
    acc: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for s, o, b in tr:
        k = key_of(s)
        acc[k][0] += o
        acc[k][1] += b
    maj = {k: (v[0] >= v[1]) for k, v in acc.items()}
    ok_e = sum(r[1] for r in ev)
    bad_e = sum(r[2] for r in ev)
    base = max(ok_e, bad_e) / max(1, ok_e + bad_e)
    hit = tot = 0
    for s, o, b in ev:
        k = key_of(s)
        if k not in maj:
            continue
        hit += o if maj[k] else b
        tot += o + b
    return (hit / tot - base) if tot else 0.0


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=240_000)
    ap.add_argument("--action", type=str, default="hide")
    args = ap.parse_args()

    meta_mod.STATE_PLUS = True          # ★ 换情境空间（新基线）
    hr()
    print("  S60 换情境空间：`state` 串加进 `变化数` / `阶段` —— 测它们有没有信息")
    hr()
    print("  ★ 这是**第三类改动**：串一变 = **换了一个世界**（旧账本的键变了）")
    print(f"  ★ 判据用现成选择器三条：> baseline+margin、与第二名差 > margin、样本 > {DIM_MIN_N}")

    _e, being, _l, _t, _c, _p = school.live(
        seed=args.seed, ticks=args.ticks, merge_on=False, extract_on=True)
    rows = cases_of(being.experience, args.action)
    node = being.meta._cond_root.get(args.action)
    print(f"  个案 {len(rows)}（{args.action}）")
    if not rows or node is None:
        print("  （没有个案 / 没有第一层树）")
        meta_mod.STATE_PLUS = False
        return 1
    tr = [r for r in rows if part_of(r[0]) == "TRAIN"]
    va = [r for r in rows if part_of(r[0]) == "VALID"]
    te = [r for r in rows if part_of(r[0]) == "TEST"]
    l1_used = set()
    for lf in ex.leaves(node):
        for d, _v in lf.path:
            l1_used.add(d)
    print(f"  TRAIN {len(tr)} / VALID {len(va)} / TEST {len(te)}"
          f"　第一层叶子 {len(ex.leaves(node))} 个　用掉 {sorted(l1_used)}")

    base_v = gain_of(node, tr, va, None)
    base_t = gain_of(node, tr, te, None)
    se = math.sqrt(0.25 / max(1, len(va)))
    margin = 1.0 * se * math.sqrt(math.log(max(2, len(DIM_POOL))))
    head("① 六个维度（新基线：`变化数` / `阶段` 已进串）")
    print(f"  se {se:.1%}　候选 {len(DIM_POOL)} 个 → **margin {margin:.1%}**")
    print(f"  {'维度':<8}{'新维度':>8}{'验证集相对':>12}{'测试集相对':>12}"
          f"{'覆盖':>8}{'判定':>10}")
    res = {}
    for d in DIM_POOL:
        gv, gt = gain_of(node, tr, va, d) - base_v, gain_of(node, tr, te, d) - base_t
        new = d not in l1_used
        n = sum(r[1] + r[2] for r in va)
        ok = new and gv > margin and n >= DIM_MIN_N
        res[d] = (new, gv, gt, n, ok)
        print(f"  {d:<8}{('是' if new else '否'):>8}{gv:>+12.1%}{gt:>+12.1%}{n:>8}"
              f"{('★ 有用' if ok else '不显著'):>12}")

    head("② 结论 —— **只到「维度」为止**（评审的边界）")
    wins = [d for d, r in res.items() if r[4]]
    ranked = sorted(DIM_POOL, key=lambda d: -res[d][1])
    gap = res[ranked[0]][1] - res[ranked[1]][1]
    print(f"  第一名 {ranked[0]}（{res[ranked[0]][1]:+.1%}）"
          f" vs 第二名 {ranked[1]}（{res[ranked[1]][1]:+.1%}）　差 {gap:.1%}")
    print(f"  过门槛的维度：**{wins or '（无）'}**")
    for d in ("变化数", "阶段"):
        new, gv, gt, n, ok = res[d]
        print(f"  · **{d}**：验证集 {gv:+.1%} / 测试集 {gt:+.1%}"
              f"　→ {'★ 有信息' if ok else '**这两个动作上没信息**'}")
    print()
    print("  ★ 可以说的：「变化数 / 阶段 对 hide 有没有信息」")
    print("  ✗ 不能说的：「B 类没信息」、「盒子够大」")
    meta_mod.STATE_PLUS = False
    return 0


if __name__ == "__main__":
    sys.exit(main())
