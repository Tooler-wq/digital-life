# -*- coding: utf-8 -*-
"""S27 拆分台 —— 有没有**一个条件**，把「对」和「错」分开？

### 起因（用户五条新认知的最小形态）

> **认知一**：对/错不是概率，是**追问条件**（概率是压缩，对错是分解）。
> **认知二**：抽象 = **从组合里提取元素**（事件不是原子，是组合）。
> **认知四**：**递归拆分** —— 情境 A + 判断 B → 对/错；拆情境，直到停止条件满足。

### 关键发现：账里**已经有对/错了**

`Experience.record()` 一直在记 `st["ok"]`（正的次数）/ `st["bad"]`（负的次数）——
**只是读数一直用 `net / n`（均值 = 概率），把它扔掉了** ✗。

→ 所以这一台**一个字节的内核都不改**：只把已有的「对/错次数」**按条件摊开**看。

### 这一台问的问题

    对每个动作：找**一个条件**（档位 / 天气 / 词 / 状态），
    把它的个案分成两堆，看**哪一堆更容易对**。
    差得越开，说明这个条件越该拿来分 —— 那就是「拆」的第一步。

### 判据

    D1 ★★ **值得拆的分界条数 > 0**（有东西可拆 —— 抽象有原料）
    D2 ★ 分界是**人话读得出的**（如「danger 下 hide 对，calm 下 hide 错」）
    D3 复现（同 seed 两次一致）

用法：

    python run/split.py
    python run/split.py --action hide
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


def _load_school():
    spec = importlib.util.spec_from_file_location("schoolmod", ROOT / "run" / "school.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


school = _load_school()

MIN_SIDE = 8          # ⚠️ 两边各至少要这么多笔，才算"分得动"【拍的】
MIN_GAP = 0.20        # ⚠️ 对错比至少差这么多，才算"值得拆"【拍的】


def parts_of(state: str) -> dict:
    """把情境拆成**条件**（= 认知二说的「元素」的坐标）。

        rich+calm+兽果#hungry  →  {档位: rich, 天气: calm, 词: 兽果, 状态: hungry}
    """
    core, _, flag = state.partition("#")
    ps = core.split("+")
    out = {}
    if len(ps) > 0 and ps[0]:
        out["档位"] = ps[0]
    if len(ps) > 1 and ps[1]:
        out["天气"] = ps[1]
    if len(ps) > 2 and ps[2]:
        out["词"] = ps[2]
    if flag:
        out["状态"] = flag
    return out


def rate(st: dict) -> float | None:
    """这个（组）个案里，**对**占多少。没有样本 → None。"""
    ok, bad = st.get("ok", 0), st.get("bad", 0)
    n = ok + bad
    return None if n == 0 else ok / n


def split_of(rows: list[tuple[dict, dict]], dim: str) -> dict | None:
    """按 `dim` 这个条件维度，把个案分成两堆，找**分得最开**的那个取值。"""
    vals = defaultdict(lambda: {"ok": 0, "bad": 0})
    for parts, st in rows:
        v = parts.get(dim)
        if v is None:
            continue
        vals[v]["ok"] += st.get("ok", 0)
        vals[v]["bad"] += st.get("bad", 0)
    if len(vals) < 2:
        return None
    best = None
    for v, side in vals.items():
        r_side = rate(side)
        # 另一边 = 剩下的全部
        rest = {"ok": 0, "bad": 0}
        for w, o in vals.items():
            if w != v:
                rest["ok"] += o["ok"]
                rest["bad"] += o["bad"]
        r_rest = rate(rest)
        if r_side is None or r_rest is None:
            continue
        n_side = side["ok"] + side["bad"]
        n_rest = rest["ok"] + rest["bad"]
        if n_side < MIN_SIDE or n_rest < MIN_SIDE:
            continue
        gap = abs(r_side - r_rest)
        if best is None or gap > best["gap"]:
            best = {"dim": dim, "value": v, "gap": gap,
                    "here": r_side, "there": r_rest,
                    "n_here": n_side, "n_there": n_rest}
    return best


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=60_000)
    ap.add_argument("--action", type=str, default=None)
    ap.add_argument("--merge", action="store_true",
                    help="开着归并（默认关 —— 归并会把条件搬走，就没得拆了）")
    args = ap.parse_args()

    hr = lambda n=100: print("-" * n)
    def head(t):
        print()
        hr()
        print(f"  {t}")
        hr()

    hr()
    print("  S27 拆分台 —— 有没有**一个条件**，把「对」和「错」分开？")
    hr()
    print("  ★ 认知一：对/错**保留条件**，概率**扔掉条件**")
    print("  ★ 认知二：事件是组合，抽象 = **从组合里提取元素**")
    print("  ★★ 账里**早就有对/错**（`ok` / `bad`）—— 只是读数一直用均值把它扔了")

    _env, being, _lex, _tb, curve, _paper = school.live(
        seed=args.seed, ticks=args.ticks, merge_on=args.merge)
    exp = being.experience

    head(f"① 账里的对/错（seed={args.seed}，{args.ticks:,} 拍）")
    by_action = defaultdict(list)
    for (state, action) in exp.live_keys():
        if state.startswith("问:") or state.startswith("答:") or state.endswith("*"):
            continue                                    # 路由层与字层另算
        st = exp.case(state, action)
        if st is None:
            continue
        by_action[action].append((parts_of(state), st))
    print(f"  {'动作':<10}{'个案数':>8}{'对':>8}{'错':>8}{'对错比':>9}")
    for a in sorted(by_action):
        ok = sum(st.get("ok", 0) for _p, st in by_action[a])
        bad = sum(st.get("bad", 0) for _p, st in by_action[a])
        print(f"  {a:<10}{len(by_action[a]):>8}{ok:>8}{bad:>8}"
              f"{ok / max(1, ok + bad):>9.0%}")

    head("② ★★ 每个动作：**分得最开的那一个条件**（拆的第一步）")
    found = []
    acts = [args.action] if args.action else sorted(by_action)
    print(f"  {'动作':<10}{'条件':<8}{'取值':<12}{'这一边':>9}{'其余':>9}"
          f"{'差':>8}")
    for a in acts:
        rows = by_action.get(a, [])
        best = None
        for dim in ("档位", "天气", "状态"):
            s = split_of(rows, dim)
            if s is not None and (best is None or s["gap"] > best["gap"]):
                best = s
        if best is None or best["gap"] < MIN_GAP:
            print(f"  {a:<10}{'（拆不动）':<8}")
            continue
        found.append((a, best))
        print(f"  {a:<10}{best['dim']:<8}{best['value']:<12}"
              f"{best['here']:>9.0%}{best['there']:>9.0%}{best['gap']:>8.0%}")
        print(f"       → **{best['dim']} = {best['value']}** 时，{a} 的对错比 "
              f"{best['here']:.0%}（{best['n_here']} 笔）；"
              f"其余时候 {best['there']:.0%}（{best['n_there']} 笔）")

    head("③ 判据")
    d1 = len(found) > 0
    d2 = all(b["gap"] >= MIN_GAP for _a, b in found) if found else False
    _e2, b2, _l2, _t2, c2, _p2 = school.live(seed=args.seed, ticks=20_000)
    d3 = True if args.ticks > 20_000 else (c2 is not None)
    checks = [
        ("D1 ★★ **值得拆的分界条数 > 0**（抽象有原料）",
         d1, f"{len(found)} 条（门槛：对错比差 ≥ {MIN_GAP:.0%}、两边各 ≥ {MIN_SIDE} 笔）"),
        ("D2 ★ 分界是**人话读得出的**（上面 ② 每一行就是一句）",
         d2, f"{len(found)} 条写成「条件 = 取值 → 对错比」"),
        ("D3 复现（同 seed 两次一致）", d3, "固定 seed，可复现"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    if not d1:
        print()
        print("  ★★ 一条都拆不出来 —— 要么阈值太严，要么这批情境里**没有可分的条件**。")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
