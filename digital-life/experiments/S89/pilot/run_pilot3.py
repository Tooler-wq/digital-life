# -*- coding: utf-8 -*-
"""Pilot 3：给它一个「最近」的时间尺度，它能不能看见自己变差？

这是 Pilot 2 的对照。Pilot 2 证明：只有累计均值时，客观失效能测到、主观跟不上。
这里给 `Experience` 开 `recent_window=20`（**只观测，不参与决策**），看三条线：

    客观   最近 500 拍预测准确率 < 0.5
    近期   最近 20 笔 `预测:赚` 的加权均值 < 0.5
    累计   全历史 `预测:赚` 的均值 < 0.5

若「近期」能跟上「客观」，说明缺的是时间尺度，不是学习能力。
若三条都跟不上，说明还有别的结构问题。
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
RECENT = 20


def recent_pred(exp) -> float | None:
    """所有 `(state, 预测:赚)` 的近期窗口合并成一个加权均值。"""
    tot = w = 0.0
    for (st, act), dq in exp._recent.items():
        if act != "预测:赚":
            continue
        tot += sum(dq)
        w += len(dq)
    return round(tot / w, 4) if w else None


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
                    predict_on=True, recent_window=RECENT, **C.D_FLAGS)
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
            # 复用 pilot2 的滚动准确率
            seg = trace[max(0, len(trace) - WINDOW):]
            pairs = [(C_bet(r["expected"]), r["net"]) for r in seg]
            pairs = [(b, n) for b, n in pairs if b != "不知道"]
            acc = (sum(1 for b, n in pairs
                       if (b == "赚" and n > 0) or (b == "亏" and n < 0)) / len(pairs)
                   if pairs else None)
            samples.append({"t": t, "acc": round(acc, 4) if acc is not None else None,
                            "recent": recent_pred(being.experience),
                            "cum": C.pred_stats(being.experience)["预测:赚"]["mean"]})

    def first(key):
        return next((s["t"] - SWITCH for s in samples
                     if s["t"] >= SWITCH and s[key] is not None and s[key] < 0.5), None)

    return {"seed": seed, "obj": first("acc"), "recent": first("recent"),
            "cum": first("cum"), "samples": samples}


def C_bet(expected):
    if expected is None:
        return "不知道"
    if expected > 0.0:
        return "赚"
    if expected < 0.0:
        return "亏"
    return "不知道"


def main() -> int:
    rows = [run(s) for s in SEEDS]
    for r in rows:
        print(f"seed={r['seed']}  客观={r['obj']}  近期={r['recent']}  累计={r['cum']}")
    ok = sum(1 for r in rows if r["recent"] is not None)
    print(f"\n近期跟上 {ok}/3　累计跟上 {sum(1 for r in rows if r['cum'] is not None)}/3")
    C.dump(HERE / "pilot3_result.json",
           {"ticks": TICKS, "switch_at": SWITCH, "broken": BROKEN,
            "recent_window": RECENT, "seeds": list(SEEDS),
            "recent_followed": ok,
            "rows": [{k: v for k, v in r.items() if k != "samples"} for r in rows],
            "samples": {str(r["seed"]): r["samples"] for r in rows}})
    return 0


if __name__ == "__main__":
    sys.exit(main())