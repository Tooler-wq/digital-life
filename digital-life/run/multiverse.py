# -*- coding: utf-8 -*-
"""多元宇宙 —— 多个世界同时跑，经验**取交集**回归本体。

★ 为什么不是「求平均」：
    同一个 `(state, action)` 在不同世界里后果可能相反（A 世界「兽」危险、B 世界安全）。
    把它们的 net 加起来，均值刚好落在 0 附近 —— **知识被抵消成噪声**。
    S84 的全局随机世界已经证过这条：探索再多也不产生翻案。

★ 所以回归本体的判据是**一致**，不是**数量**：
    只收「在至少 min_worlds 个世界里符号相同」的条目。
    其他一律丢掉 —— 它们不是知识，是**世界依赖**。

★ 「训练」在这里的确切含义：
    不是跑更多拍，是**换不同初始条件的世界，看哪些结论活得过世界切换**。

用法：
    python run/multiverse.py --worlds 6 --ticks 20000 --test-seeds 901-903
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from run import school as S   # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def parse_seeds(s: str) -> list[int]:
    out: list[int] = []
    for part in s.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def run_world(seed: int, ticks: int, preload: dict | None = None,
              budget: int = 30) -> tuple[dict, float]:
    """跑一个世界，返回（账本快照, 最终考试分数）。"""
    env, being, lex, tb, curve, paper = S.live(
        seed=seed, ticks=ticks,
        hidden_on=True, hidden_k=2, hidden_rule="char1",
        sniff_budget=budget, infer_on=True,
        preload=preload,
    )
    score = curve[-1][1] if curve else 0.0
    return being.experience.export_live(), score


def merge(dumps: list[dict], min_worlds: int, min_n: int) -> tuple[dict, int, int]:
    """跨世界取交集。返回（本体账本, 收入条数, 丢弃条数）。"""
    agg: dict[str, list[dict]] = {}
    for d in dumps:
        for k, st in d.items():
            if st["n"] < min_n:
                continue
            agg.setdefault(k, []).append(st)

    out: dict = {}
    kept = dropped = 0
    for k, lst in agg.items():
        if len(lst) < min_worlds:
            dropped += 1
            continue
        signs = {1 if st["net"] > 0 else (-1 if st["net"] < 0 else 0) for st in lst}
        if len(signs) != 1:
            dropped += 1          # 世界之间打架 → 不是知识
            continue
        out[k] = {
            "n": sum(st["n"] for st in lst),
            "ok": sum(st["ok"] for st in lst),
            "bad": sum(st["bad"] for st in lst),
            "net": sum(st["net"] for st in lst),
        }
        kept += 1
    return out, kept, dropped


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--worlds", type=int, default=6, help="同时跑多少个世界")
    ap.add_argument("--ticks", type=int, default=20000)
    ap.add_argument("--test-seeds", default="901-903")
    ap.add_argument("--min-worlds", type=int, default=3,
                    help="至少几个世界符号一致，才算本体知识")
    ap.add_argument("--min-n", type=int, default=8,
                    help="单条账至少几笔才参与比较")
    ap.add_argument("--budget", type=int, default=30)
    args = ap.parse_args()

    print("=" * 92)
    print(f"多元宇宙　{args.worlds} 个世界 × {args.ticks:,} 拍"
          f"　规则 char1　嗅预算 {args.budget}")
    print("=" * 92)

    dumps, train_scores = [], []
    for i in range(args.worlds):
        seed = 100 + i
        d, sc = run_world(seed, args.ticks, budget=args.budget)
        dumps.append(d)
        train_scores.append(sc)
        print(f"  世界 {i+1}/{args.worlds}  seed={seed:<4} "
              f"账 {len(d):>5,} 条　考试 {sc*100:5.1f}%")

    body, kept, dropped = merge(dumps, args.min_worlds, args.min_n)
    print(f"\n  回归本体：收入 {kept:,} 条　丢弃 {dropped:,} 条"
          f"（不够 {args.min_worlds} 个世界一致，或世界之间打架）")
    print(f"  单世界平均考试 {sum(train_scores)/len(train_scores)*100:.1f}%")

    test_seeds = parse_seeds(args.test_seeds)
    single = dumps[0]
    rows = {"空账本": [], "单世界": [], "本体": []}
    for ts in test_seeds:
        _, s0 = run_world(ts, args.ticks, preload=None, budget=args.budget)
        _, s1 = run_world(ts, args.ticks, preload=single, budget=args.budget)
        _, s2 = run_world(ts, args.ticks, preload=body, budget=args.budget)
        rows["空账本"].append(s0)
        rows["单世界"].append(s1)
        rows["本体"].append(s2)
        print(f"  新世界 seed={ts:<4}  空 {s0*100:5.1f}%　"
              f"单世界 {s1*100:5.1f}%　本体 {s2*100:5.1f}%")

    print("\n" + "=" * 92)
    print("迁移（在没跑过的新世界上）")
    print("=" * 92)
    means = {}
    for k, v in rows.items():
        means[k] = sum(v) / len(v)
        print(f"  {k:<6} {means[k]*100:5.1f}%   （逐世界 {', '.join(f'{x*100:.0f}' for x in v)}）")

    print(f"\n  本体 − 空账本：{(means['本体']-means['空账本'])*100:+.1f} pp")
    print(f"  本体 − 单世界：{(means['本体']-means['单世界'])*100:+.1f} pp")
    if means["本体"] > max(means["空账本"], means["单世界"]):
        print("  → **多元宇宙成立**：取交集的经验能迁到没见过的世界")
    else:
        print("  → 不成立：汇总没有带来迁移优势")
    return 0


if __name__ == "__main__":
    sys.exit(main())