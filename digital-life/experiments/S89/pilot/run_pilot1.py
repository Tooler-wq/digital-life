# -*- coding: utf-8 -*-
"""Pilot 1：关掉三条人工规则，D 组会退化多少。

不设通过线。这是测量，不是验收。
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common as C   # noqa: E402

TICKS = 60_000
SEEDS = (901, 902, 903)


def run_arm(seed: int, flags: dict) -> dict:
    trace = []
    _, being, _, _, curve, _ = C.S.live(
        seed=seed, ticks=TICKS, hidden_on=True, hidden_k=2, hidden_rule="char1",
        sniff_budget=30, infer_on=True, predict_on=True, exam=True,
        trace=trace, **flags)
    return {
        "score": C.task_score(curve),
        "sniff_rate": round(C.sniff_rate(trace), 4),
        "punches": being.punches,
        "pred": C.pred_stats(being.experience),
    }


def main() -> int:
    rows = []
    for seed in SEEDS:
        a = run_arm(seed, C.A_FLAGS)
        d = run_arm(seed, C.D_FLAGS)
        r = {"seed": seed, "A": a, "D": d,
             "delta_score": (round(d["score"] - a["score"], 4)
                             if a["score"] is not None and d["score"] is not None
                             else None),
             "delta_sniff": round(d["sniff_rate"] - a["sniff_rate"], 4)}
        rows.append(r)
        print(f"seed={seed}  A={a['score']:.3f} D={d['score']:.3f}  "
              f"Δ={r['delta_score']:+.3f}  "
              f"嗅 A={a['sniff_rate']:.1%} D={d['sniff_rate']:.1%}")

    ds = [r["delta_score"] for r in rows if r["delta_score"] is not None]
    mean_d = sum(ds) / len(ds) if ds else None
    print(f"\nD − A 均值 = {mean_d:+.4f}" if mean_d is not None else "无分数")
    C.dump(HERE / "pilot1_result.json",
           {"ticks": TICKS, "seeds": list(SEEDS), "rows": rows,
            "delta_score_mean": mean_d})
    return 0


if __name__ == "__main__":
    sys.exit(main())