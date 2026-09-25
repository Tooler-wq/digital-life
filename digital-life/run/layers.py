# -*- coding: utf-8 -*-
"""S26 分层验收台 —— 「**路由该锁死，经验该长**」。

### 起因（用户推演的验收）

「不需要记结果，只需要记路由」—— 规则数 = **路由数 + 经验数**。
→ 于是两层各有各的「对」：

| 层 | 该不该锁死 | 性质 |
|---|---|---|
| **路由**（`问:kind` → 器官） | **该锁死** | 线性于「意图数 × 工具数」 |
| **经验**（个案 / 字层 / 因子） | **该长** | 线性于经历 |

★★ 这也重新定性地解释了 S22 那道墙：
   「元经验恒 4 条」**不是病** —— 它是**路由侧**的性质。
   而我前几轮把「锁死」当瓶颈，正是因为**没分开看这两层**。

### 核心设计：**控制变量**（评审原话）

    工具数**固定**（同一套 `default_toolbox()`、同一套意图）
    经历量**变化**（1 万 / 5 万 / 20 万拍）
    → 观测两条线：**路由条数 vs 经验层条数**

### 判据（两条**同时**成立才算数）

    R6 路由条数**不随**经历涨 —— 它在**消化**，不是在囤
    R7 经验层条数**随**经历涨 —— 它在**长**，不是停滞

### 三条读数

    ① 路由条数（`问:kind` → 器官 那条账的键数）
    ② 个案层（`experience._live` 的键数）
    ③ 抽象层（字层 + 元经验的键数）

⚠️ **一个必须说清的边界**：R6 的前提是「**工具集和意图集固定**」。
   若这个世界**根本不出题**（不调器官），路由条数就是 0 ——
   那时 R6 是**平凡成立**的，不构成证据。台子会**如实报**这一点。

用法：

    python run/layers.py
    python run/layers.py --ticks 200000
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


def _load_school():
    spec = importlib.util.spec_from_file_location("schoolmod", ROOT / "run" / "school.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


school = _load_school()

SCALES = (10_000, 50_000, 200_000)


def hr(n: int = 100) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def readings(being) -> dict:
    """三条读数（★ 按用户的分层：路由 / 个案层 / 抽象层）。"""
    exp = being.experience
    keys = exp.live_keys()
    return {
        "route": sum(1 for (s, _a) in keys if s.startswith("问:")),   # ① 路由
        "cases": exp.live_count,                                      # ② 个案层
        "chars": sum(1 for (s, _a) in keys if s.endswith("*")),       # ③ 字层
        "meta": being.meta.count,                                     # ③ 元经验
        "conds": len(getattr(being.meta, "_cond_root", {})),          # ★ S29 条件树
        "cused": getattr(being.meta, "cond_used", 0),                 # ★ S29 条件参战次数
        "states": len({s for (s, _a) in keys if not s.endswith("*")}),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=0)
    ap.add_argument("--extract", action="store_true",
                    help="★ S29：用「提」取代「搬」（默认关 —— 关着时与现状逐字相同）")
    args = ap.parse_args()

    hr()
    print("  S26 分层验收台 —— 「路由该锁死，经验该长」")
    hr()
    print("  设计：**控制变量** —— 工具集/意图集固定，只变经历量")
    print("  ★ 两层各有各的「对」：路由该锁死（消化），经验该长（学习）")

    scales = (args.ticks,) if args.ticks else SCALES
    head(f"① 三条读数（seed={args.seed}）")
    print(f"  {'拍数':>10}{'① 路由':>9}{'② 个案层':>10}{'② 情境':>9}"
          f"{'③ 字层':>9}{'③ 元经验':>10}{'★ 条件树':>10}{'★ 参战':>9}")
    rows = []
    for n in scales:
        _env, being, _lex, _tb, curve, _paper = school.live(
            seed=args.seed, ticks=n, char_level=True, extract_on=args.extract)
        r = readings(being)
        r["score"] = curve[-1][1]
        rows.append((n, r))
        print(f"  {n:>10,}{r['route']:>9}{r['cases']:>10}{r['states']:>9}"
              f"{r['chars']:>9}{r['meta']:>10}{r['conds']:>10}{r['cused']:>9}")
        print(f"        末了分 {r['score']:.0%}")

    head("② 判据（两条**同时**成立才算数）")
    if len(rows) < 2:
        print("  只跑了一个尺度 —— 跑满三个再看。")
        return 1
    route = [r["route"] for _n, r in rows]
    cases = [r["cases"] for _n, r in rows]
    chars = [r["chars"] for _n, r in rows]
    r6 = len(set(route)) == 1
    r7 = cases[-1] > cases[0] and chars[-1] > chars[0]
    checks = [
        ("R6 ★★ 路由条数**不随**经历涨（它在消化，不是在囤）",
         r6, f"路由 {' → '.join(str(x) for x in route)}"),
        ("R7 ★★ 经验层条数**随**经历涨（它在长，不是停滞）",
         r7, f"个案 {' → '.join(str(x) for x in cases)}　"
             f"字层 {' → '.join(str(x) for x in chars)}"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    if route and route[0] == 0:
        print()
        print("  ⚠️ **路由条数是 0 —— 这个世界不出题**（不调器官）→")
        print("     R6 只是**平凡成立**，不构成证据。")
        print("     要真验 R6，世界必须出题（`run/live.py` 那种世界才是它的台子）。")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
