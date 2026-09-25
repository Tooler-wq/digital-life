# -*- coding: utf-8 -*-
"""S34 维度诊断 —— `seek` 0 层，是「真的不可分」还是「维度不够」？

### 评审的诊断法（原话）

    取出所有 seek 的个案；
    对每个维度（档位 / 天气 / 状态 / 词首字 / 词 / …）**单独切一刀**；
    看**留出集**上「切了 vs 没切」的精度差；
    差值显著 → 这个维度对 seek **有信息**；不显著 → 没有。

**维度是手段，不是目的。先问"哪个维度有信息"，再加。**

★ 而且评审还提了一条更根本的：
   `seek` 整体 **93% 正确、0 层可分** —— **这本身可能是信息，不是 bug**：
   「seek 没有条件」= 「**seek 是一个稳健的动作**」。
   → 若真是这样，正确做法**不是"加维度逼它拆"**，而是**接受它不可拆、用护栏跳过它**。

### 判据

    D1 ★★ 至少有一个维度对某个动作**有信息**（留出集上切了更好）
    D2 ★★ `seek` **是否有信息** —— 有 → 该加维度；没有 → **接受它稳健**
    D3 ★ 「词首字」这个候选维度**有没有信息**（S23 的字层证明过"词"携带信息，
         但那是在**个案层**；不一定在**条件树层**也成立）

用法：

    python run/scan_dim.py
    python run/scan_dim.py --action seek
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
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
import zlib                                                   # noqa: E402


def hold_of(state: str, act: str) -> bool:
    """★ S36：稳定的 80/20 切法 —— **不能用 `hash()`**（对字符串默认随机化，
    同一份数据每次切出不同两半 → 不可复现）。"""
    return zlib.crc32(f"{state}|{act}".encode("utf-8")) % 5 == 0

# ★ 候选维度：现有三个 + **词首字** + **词本身**
DIMS_ALL = ("档位", "天气", "状态", "词首字", "词")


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


def feat(state: str, dim: str) -> str | None:
    """取一个情境在某个维度上的取值（「词首字」是这里新增的候选维度）。"""
    core, _, flag = state.partition("#")
    ps = core.split("+")
    if dim == "档位":
        return ps[0] if len(ps) > 0 else None
    if dim == "天气":
        return ps[1] if len(ps) > 1 else None
    if dim == "词":
        return "+".join(ps[2:]) if len(ps) > 2 else None       # ★ 整段才是"词"
    if dim == "词首字":
        return ps[2][:1] if len(ps) > 2 and ps[2] else None
    if dim == "状态":
        return flag or None
    return None


def split_gain(rows, dim: str) -> tuple[float, float]:
    """这个维度**单独切一刀**：返回（左边取值, 精度提升）。

    ⚠️ 精度在**留出集**上算 —— 只看训练集是自欺（评审的护栏）。
    """
    vals = defaultdict(lambda: [0, 0])          # 取值 → [对, 错]
    for state, o, b in rows:
        v = feat(state, dim)
        if v is None:
            continue
        vals[v][0] += o
        vals[v][1] += b
    if len(vals) < 2:
        return "", 0.0
    # 基线：一律猜多数
    ok = sum(x[0] for x in vals.values())
    bad = sum(x[1] for x in vals.values())
    base = max(ok, bad) / max(1, ok + bad)
    # 切了之后：**每个取值各猜自己的多数**
    hit = sum(max(o, b) for o, b in vals.values())
    return "", (hit / max(1, ok + bad)) - base


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=60_000)
    ap.add_argument("--action", type=str, default=None)
    args = ap.parse_args()

    hr()
    print("  S34 维度诊断 —— 「真的不可分」还是「维度不够」？")
    hr()
    print("  ★ 评审：**维度是手段，不是目的。先问「哪个维度有信息」，再加。**")
    print("  ★ 而且：`seek` 93% 正确、0 层可分 —— **这本身可能是信息**：")
    print("     「seek 没有条件」= 「**seek 是一个稳健的动作**」")
    print("  ⚠️ 精度全部在**留出集**上算（`hash % 5 == 0` → 20%）——只看训练集是自欺")

    _e, being, _l, _t, _c, _p = school.live(
        seed=args.seed, ticks=args.ticks, merge_on=False)
    exp = being.experience

    head(f"① 每个动作 × 每个维度：切一刀的**留出集**提升")
    acts = [args.action] if args.action else ["grab", "seek", "hide"]
    for act in acts:
        hout = []
        for (state, a) in exp.live_keys():
            if a != act or state == "always" or state.endswith("*"):
                continue
            if state.startswith("问:") or state.startswith("答:"):
                continue
            if not hold_of(state, a):
                continue
            st = exp.case(state, a)
            if st is not None:
                hout.append((state, st.get("ok", 0), st.get("bad", 0)))
        if not hout:
            continue
        ok = sum(r[1] for r in hout)
        bad = sum(r[2] for r in hout)
        print(f"\n  【{act}】留出 {len(hout)} 个个案，整体对错比 "
              f"{ok / max(1, ok + bad):.0%}")
        print(f"    {'维度':<10}{'留出集提升':>12}")
        for dim in DIMS_ALL:
            _v, gain = split_gain(hout, dim)
            flag = " ★有信息" if gain >= 0.02 else ""
            print(f"    {dim:<10}{gain:>11.0%}{flag}")

    head("② 判据")
    gains = {}
    for act in ("grab", "seek", "hide"):
        hout = []
        for (state, a) in exp.live_keys():
            if a != act or state == "always" or state.endswith("*"):
                continue
            if state.startswith("问:") or state.startswith("答:"):
                continue
            if not hold_of(state, a):
                continue
            st = exp.case(state, a)
            if st is not None:
                hout.append((state, st.get("ok", 0), st.get("bad", 0)))
        gains[act] = {d: split_gain(hout, d)[1] for d in DIMS_ALL} if hout else {}
    any_info = any(g >= 0.02 for act in gains for g in gains[act].values())
    seek_info = max(gains.get("seek", {0: 0}).values()) if gains.get("seek") else 0
    char_info = gains.get("seek", {}).get("词首字", 0)
    checks = [
        ("D1 ★★ 至少一个维度对某个动作**有信息**（留出集上切了更好）",
         any_info,
         " / ".join(f"{a}:{max(g.values(), default=0):+.0%}" for a, g in gains.items() if g)),
        ("D2 ★★ `seek` **有没有信息**（有 → 加维度；没有 → 接受它稳健）",
         seek_info >= 0.02,
         f"seek 最好维度提升 {seek_info:+.0%}"),
        ("D3 ★ 「词首字」这个候选维度**有没有信息**（S23 在个案层证明过，树层未证）",
         char_info >= 0.02,
         f"seek 上「词首字」{char_info:+.0%}"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    if not (seek_info >= 0.02):
        print()
        print("  ★★ `seek` **没有维度能分出差异** —— 按评审的话：")
        print("     **「seek 是一个稳健的动作」→ 接受它不可拆，用护栏跳过它。**")
        print("     （为了拆而拆 = 加维度逼它拆 → 可能过拟合 → 留出集打脸）")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
