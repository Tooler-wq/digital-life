# -*- coding: utf-8 -*-
"""Pilot 2：环境规律变化后，客观准确率会掉，系统自己的账会不会跟上？

★ 这一版改了两个口径（第一版实测暴露的问题）：

1. **不能拿「累计 mean < 0」当发现判据。**
   `mean = net / n`，n 到 4 万时，即使之后每拍都错，
   也要再错 4 万拍才能把均值拉到 0 —— 结构上就不可能"及时发现"。
   所以分两条线：
       客观失效 = 最近 500 拍的预测准确率 < 0.5
       主观跟上 = 账本累计 mean < 0.5
   两者之差 = **自知缺口**。

2. **变化必须不改 `state` 键**，否则旧经验被自动隔离，"失效"根本不会发生。
   `broken_rate` 只改后果、不改键，是干净的。

做法：前 20000 拍 `broken_rate=0`，之后 0.7。
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common as C   # noqa: E402

TICKS = 40_000
SWITCH = 20_000
SEEDS = (901, 902, 903)
SAMPLE_EVERY = 200
WINDOW = 500
BROKEN = 0.7


def bet_of(expected):
    if expected is None:
        return "不知道"
    if expected > 0.0:
        return "赚"
    if expected < 0.0:
        return "亏"
    return "不知道"


def rolling_acc(trace: list, end: int) -> float | None:
    seg = trace[max(0, end - WINDOW):end]
    pairs = [(bet_of(r["expected"]), r["net"]) for r in seg]
    pairs = [(b, n) for b, n in pairs if b != "不知道"]
    if not pairs:
        return None
    ok = sum(1 for b, n in pairs if (b == "赚" and n > 0) or (b == "亏" and n < 0))
    return ok / len(pairs)


def run(seed: int) -> dict:
    S = C.S
    rng = S.Rand(seed)
    lex = S.Lexicon(rng.child("lexicon"))
    env = S.Environment(phase="abundant", rng=rng.child("env"), lexicon=lex)
    env.hidden_on = True
    env.hidden_k = 2
    env.hidden_rule = "char1"
    env.sniff_budget = 30
    env.infer_on = True
    being = S.Being("个体", env=env, rng=rng.child("being"), reflex_on=True,
                    predict_on=True, **C.D_FLAGS)
    word_rng = rng.child("words")
    seen: set[str] = set()
    trace, samples = [], []

    for t in range(TICKS):
        if t == SWITCH:
            env.broken_rate = BROKEN
        if t % S.WORD_LEN == 0:
            if word_rng.random() < 0.4 or not seen:
                w = lex.new_word(seen)
            else:
                w = word_rng.choice(S.TRAIN_POOL)
            seen.add(w)
            env.shift_word(w)
        env.step()
        r = being.tick([], t, slow=(t % 10 == 0))
        trace.append(r)
        if t % SAMPLE_EVERY == 0:
            ps = C.pred_stats(being.experience)["预测:赚"]
            samples.append({"t": t, "acc": rolling_acc(trace, len(trace)),
                            "mean": ps["mean"], "n": ps["n"]})

    obj = next((s["t"] - SWITCH for s in samples
                if s["t"] >= SWITCH and s["acc"] is not None and s["acc"] < 0.5), None)
    subj = next((s["t"] - SWITCH for s in samples
                 if s["t"] >= SWITCH and s["mean"] is not None and s["mean"] < 0.5), None)
    return {"seed": seed, "obj_delay": obj, "subj_delay": subj, "samples": samples}


def main() -> int:
    rows = [run(s) for s in SEEDS]
    for r in rows:
        print(f"seed={r['seed']}  客观失效={r['obj_delay']}  "
              f"主观跟上={r['subj_delay']}")
    obj = sum(1 for r in rows if r["obj_delay"] is not None)
    subj = sum(1 for r in rows if r["subj_delay"] is not None)
    print(f"\n客观可测 {obj}/3　主观跟上 {subj}/3")
    C.dump(HERE / "pilot2_result.json",
           {"ticks": TICKS, "switch_at": SWITCH, "broken": BROKEN,
            "seeds": list(SEEDS), "obj_detected": obj, "subj_detected": subj,
            "rows": [{k: v for k, v in r.items() if k != "samples"} for r in rows],
            "samples": {str(r["seed"]): r["samples"] for r in rows}})
    return 0


if __name__ == "__main__":
    sys.exit(main())