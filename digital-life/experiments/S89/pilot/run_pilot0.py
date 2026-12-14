# -*- coding: utf-8 -*-
"""Pilot 0：二值反馈会不会让 `try_merge` 把预测账吃掉。

判据（设计 §8）：
    merge_rate = 1 − keys(merge_on) / keys(merge_off)
    < 30%  走原案；30–50% 加二值判据；≥ 50% 预测账不接 MetaLedger。
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common as C   # noqa: E402

TICKS = 20_000
SEEDS = (901, 902, 903)


def run_arm(seed: int, merge: bool) -> dict:
    _, being, *_ = C.S.live(
        seed=seed, ticks=TICKS, hidden_on=True, hidden_k=2, hidden_rule="char1",
        sniff_budget=30, infer_on=True, predict_on=True, merge_on=merge,
        exam=False, **C.D_FLAGS)
    return C.pred_stats(being.experience)


def main() -> int:
    rows = []
    for seed in SEEDS:
        on = run_arm(seed, True)
        off = run_arm(seed, False)
        r = {"seed": seed, "merge_on": on, "merge_off": off}
        for act in C.PRED:
            a, b = on[act]["keys"], off[act]["keys"]
            r[f"merge_rate::{act}"] = (round(1 - a / b, 3) if b else None)
        rows.append(r)
        print(f"seed={seed}  "
              f"赚 {on['预测:赚']['keys']}/{off['预测:赚']['keys']}  "
              f"亏 {on['预测:亏']['keys']}/{off['预测:亏']['keys']}  "
              f"不知道 {on['预测:不知道']['keys']}/{off['预测:不知道']['keys']}")

    rates = [r["merge_rate::预测:赚"] for r in rows
             if r["merge_rate::预测:赚"] is not None]
    mean_rate = sum(rates) / len(rates) if rates else None
    verdict = ("原案" if mean_rate is not None and mean_rate < 0.30
               else "加二值判据" if mean_rate is not None and mean_rate < 0.50
               else "不接 MetaLedger")
    print(f"\nmerge_rate(赚) 均值 = {mean_rate}  → {verdict}")

    C.dump(HERE / "pilot0_result.json",
           {"ticks": TICKS, "seeds": list(SEEDS), "rows": rows,
            "merge_rate_mean": mean_rate, "verdict": verdict})
    return 0


if __name__ == "__main__":
    sys.exit(main())