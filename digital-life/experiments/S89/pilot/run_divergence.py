# -*- coding: utf-8 -*-
"""S89 后续验证：账本自己会不会「自相矛盾」？

不是加规则，是读已经存在的两个量：
同一个键的**累计均值**与**最近均值**符号相反 —— 这个键正处于矛盾状态。

两种变化放在一起比：

  flip    后果翻号（规律真变了），state 键不变
  noise   broken_rate=0.7（只是抖），state 键不变

如果分歧比例只在 flip 上骤升、在 noise 上不动，
那它就是一个**不从 `expected` 直接读出来**的量，值得作为 S90 的观测指标。
如果两边都骤升，说明它只是噪声计，没有判别力。
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common as C   # noqa: E402
import being.self as BS   # noqa: E402

TICKS = 30_000
SWITCH = 15_000
SEEDS = (921, 922, 923)
SAMPLE_EVERY = 200
RECENT = 20
MIN_N = 8

_FLIP = {"on": False}
_orig = BS.net_of


def _rev(*a):
    v = _orig(*a)
    return -v if _FLIP["on"] else v


def divergence(exp) -> tuple[float | None, int]:
    """累计均值与最近均值异号的键，占可比键的比例。"""
    dis = tot = 0
    for (st, act), dq in exp._recent.items():
        if act != "预测:赚" or len(dq) < MIN_N:
            continue
        v = exp.view(st, act)
        if v is None or v[1] < MIN_N:
            continue
        cum, rec = v[0], sum(dq) / len(dq)
        if abs(cum) < 1e-9 or abs(rec) < 1e-9:
            continue
        tot += 1
        if (cum > 0.0) != (rec > 0.0):
            dis += 1
    return (round(dis / tot, 4) if tot else None), tot


def run(seed: int, mode: str) -> dict:
    S = C.S
    _FLIP["on"] = False
    BS.net_of = _rev
    try:
        rng = S.Rand(seed)
        lex = S.Lexicon(rng.child("lexicon"))
        env = S.Environment(phase="abundant", rng=rng.child("env"), lexicon=lex)
        env.hidden_on = True
        env.hidden_k = 2
        env.hidden_rule = "char1"
        env.sniff_budget = 30
        env.infer_on = True
        being = S.Being("个体", env=env, rng=rng.child("being"), reflex_on=True,
                        predict_on=True, recent_window=RECENT, **C.D_FLAGS)
        word_rng = rng.child("words")
        seen: set[str] = set()
        samples = []
        for t in range(TICKS):
            if t == SWITCH:
                if mode == "flip":
                    _FLIP["on"] = True
                else:
                    env.broken_rate = 0.7
            if t % S.WORD_LEN == 0:
                w = (lex.new_word(seen) if word_rng.random() < 0.4 or not seen
                     else word_rng.choice(S.TRAIN_POOL))
                seen.add(w)
                env.shift_word(w)
            env.step()
            being.tick([], t, slow=(t % 10 == 0))
            if t % SAMPLE_EVERY == 0 and t >= SWITCH - 2000:
                d, tot = divergence(being.experience)
                samples.append({"t": t, "div": d, "keys": tot})
    finally:
        BS.net_of = _orig
        _FLIP["on"] = False

    after = [s["div"] for s in samples if s["t"] >= SWITCH and s["div"] is not None]
    before = [s["div"] for s in samples if s["t"] < SWITCH and s["div"] is not None]
    return {"seed": seed, "mode": mode,
            "before": round(sum(before) / len(before), 4) if before else None,
            "after_mean": round(sum(after) / len(after), 4) if after else None,
            "after_max": round(max(after), 4) if after else None,
            "samples": samples}


def main() -> int:
    rows = [run(s, m) for s in SEEDS for m in ("flip", "noise")]
    for r in rows:
        print(f"seed={r['seed']:>3} {r['mode']:<5} 前={r['before']} 后均值={r['after_mean']} 后峰值={r['after_max']}")
    C.dump(HERE / "divergence_result.json",
           {"ticks": TICKS, "switch_at": SWITCH, "recent_window": RECENT,
            "seeds": list(SEEDS),
            "rows": [{k: v for k, v in r.items() if k != "samples"} for r in rows],
            "samples": {f"{r['seed']}-{r['mode']}": r["samples"] for r in rows}})
    return 0


if __name__ == "__main__":
    sys.exit(main())