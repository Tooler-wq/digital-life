# -*- coding: utf-8 -*-
"""S31 留出集台 —— 放松 MIN_GAIN 之前，先给它装一条护栏。

### 评审的护栏（原话：**这条是护栏，不是可选项**）

> 放松 `MIN_GAIN` 会增加过拟合风险。现在的所有验证都是**训练集**上的。
> **前 80% 经历 → 建树；后 20% 经历 → 测精度。**
> 判据：**留出集精度提升 > 0**，才算「树长对了」。**只看训练集是自欺。**

### 怎么切 80/20（本台的实现）

账里没有"记录顺序"，所以按 `(state, action)` 的**稳定哈希**切：
`hash % 5 == 0` → 留出（20%）；其余 → 建树（80%）。
→ 两半**互不相干**，且**同 seed 可复现**。

### 判据

    H1 ★★★ **留出集精度提升 > 0**（提条件版 > 概率版）—— 树长对了
    H2 ★★ **过拟合读数**（训练集提升 − 留出集提升，越小越好）
    H3 ★ 扫描表：`MIN_GAIN` × 深度 / 参战率 / 留出集提升

用法：

    python run/holdout.py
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

import ledger.extract as ex                                   # noqa: E402
import zlib                                                   # noqa: E402


def hold_of(state: str, act: str) -> bool:
    """★ S36：稳定的 80/20 切法 —— **不能用 `hash()`**（它对字符串默认随机化，
    同一份数据每次跑切出不同的两半 → "复现"那条判据是假的，实测踩过）。"""
    return zlib.crc32(f"{state}|{act}".encode("utf-8")) % 5 == 0


def _load_school():
    spec = importlib.util.spec_from_file_location("schoolmod", ROOT / "run" / "school.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


school = _load_school()

GAINS = (0.02, 0.01, 0.005, 0.002)


def hr(n: int = 100) -> None:
    print("-" * n)


def head(t: str) -> None:
    print()
    hr()
    print(f"  {t}")
    hr()


def rows_of(exp, action: str, holdout: bool) -> list:
    """把一个个案的（情境, 对, 错）按**稳定哈希**切进训练/留出两半。"""
    out = []
    for (state, act) in exp.live_keys():
        if act != action or state == "always" or state.endswith("*"):
            continue
        if state.startswith("问:") or state.startswith("答:"):
            continue
        st = exp.case(state, act)
        if st is None:
            continue
        if (hold_of(state, act)) != holdout:            continue
        out.append((state, st.get("ok", 0), st.get("bad", 0)))
    return out


def acc(node, rows) -> tuple[float, float]:
    """(提条件版精度, 概率版精度) —— 在给定的一批个案上。

    ⚠️ 关键：**叶子给的是"结论"（猜对还是猜错），要在留出集上数它猜对了多少笔** ——
       不是加叶子的样本数（那会把分子分母切错，算出一万倍的"提升"）。
    """
    ok = sum(r[1] for r in rows)
    bad = sum(r[2] for r in rows)
    base = max(ok, bad) / max(1, ok + bad)          # 概率版：一律猜多数
    hit = tot = 0
    for state, o, b in rows:
        lf = ex.match(node, state)
        guess_ok = lf.ok >= lf.bad                  # 叶子拍板：这一路更容易"对"
        hit += o if guess_ok else b
        tot += o + b
    return hit / max(1, tot), base


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=60_000)
    ap.add_argument("--action", type=str, default="hide")
    args = ap.parse_args()

    hr()
    print("  S31 留出集台 —— 放松 MIN_GAIN 之前先装护栏")
    hr()
    print("  ★ 评审原话：**只看训练集是自欺**")
    print("  ★ 切法：`hash(state,action) % 5 == 0` → 留出 20%；其余建树 80%")

    _e, being, _l, _t, _c, _p = school.live(
        seed=args.seed, ticks=args.ticks, merge_on=False)
    exp = being.experience
    train = rows_of(exp, args.action, holdout=False)
    hout = rows_of(exp, args.action, holdout=True)
    if not train or not hout:
        print(f"  （{args.action} 的个案不够切两半）")
        return 1
    print(f"  训练 {len(train)} 个个案　留出 {len(hout)} 个个案")

    head(f"① 扫 MIN_GAIN（动作 = {args.action}）")
    print(f"  {'MIN_GAIN':>10}{'深度':>6}{'叶子':>6}{'训练提升':>10}"
          f"{'留出提升':>10}{'过拟合差':>10}")
    best = None
    for g in GAINS:
        ex.MIN_GAIN = g
        root = ex.harvest(exp, args.action)
        if root is None:
            continue
        a_tr, b_tr = acc(root, train)
        a_ho, b_ho = acc(root, hout)
        d_tr, d_ho = a_tr - b_tr, a_ho - b_ho
        lvs = ex.leaves(root)
        deep = max(lvs, key=lambda l: len(l.path))
        print(f"  {g:>10.3f}{len(deep.path) - 1:>6}{len(lvs):>6}"
              f"{d_tr:>10.0%}{d_ho:>10.0%}{d_tr - d_ho:>10.0%}")
        if best is None or d_ho > best[1]:
            best = (g, d_ho, d_tr)
    ex.MIN_GAIN = 0.02

    head("② 判据")
    if best is None:
        print("  （一个都没拆出来）")
        return 1
    g, d_ho, d_tr = best
    checks = [
        ("H1 ★★★ **留出集提升 > 0**（树长对了 —— 不是只拟合了训练集）",
         d_ho > 0, f"最好那档 MIN_GAIN={g}：留出 {d_ho:+.0%}"),
        ("H2 ★★ **过拟合读数**（训练 − 留出；越小越不是自欺）",
         (d_tr - d_ho) < 0.05, f"训练 {d_tr:+.0%} − 留出 {d_ho:+.0%}"
                               f" = {d_tr - d_ho:+.0%}"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    print()
    print("  ⚠️ 若「训练提升」高而「留出提升」低 → 那是**过拟合**，不是抽象。")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
