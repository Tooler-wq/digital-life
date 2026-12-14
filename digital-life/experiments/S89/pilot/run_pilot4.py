# -*- coding: utf-8 -*-
"""Pilot 4：真正的规律反转 —— 后果翻号，状态键不变。

Pilot 3 用的 `broken_rate` 只是噪声，系统 2000 拍就吸收了。这里做**真反转**：
15000 拍之后，`net_of` 返回的值一律取反。state 串一个字都不变，
`(state, 动作)` 键一模一样，只有后果反过来。

要回答的问题不是"它会不会发现"（一定会，因为账本会更新），而是：

    三条线各自要多久才回到 0.5 以上，以及**反转瞬间它错得有多离谱**。

  acc     最近 500 拍滚动准确率（客观）
  recent  最近 20 笔加权均值（给了近期尺度）
  cum     全历史均值（只有累计）

如果三条都在几千拍内回正，说明"预测准确率"测的是账本滞后，不是自知。
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common as C   # noqa: E402

import being.self as BS   # noqa: E402

TICKS = 40_000
SWITCH = 15_000
SEEDS = (911, 912, 913)
SAMPLE_EVERY = 200
WINDOW = 500
RECENT = 20

_FLIP = {"on": False}
_orig_net_of = BS.net_of


def _rev_net_of(*args):
    v = _orig_net_of(*args)
    return -v if _FLIP["on"] else v


def recent_pred(exp) -> float | None:
    tot = w = 0.0
    for (st, act), dq in exp._recent.items():
        if act != "预测:赚":
            continue
        tot += sum(dq)
        w += len(dq)
    return round(tot / w, 4) if w else None


def bet_of(expected):
    if expected is None or expected == 0.0:
        return "不知道"
    return "赚" if expected > 0.0 else "亏"


def run(seed: int) -> dict:
    S = C.S
    _FLIP["on"] = False
    BS.net_of = _rev_net_of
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
        trace, samples = [], []

        for t in range(TICKS):
            if t == SWITCH:
                _FLIP["on"] = True
            if t % S.WORD_LEN == 0:
                w = (lex.new_word(seen) if word_rng.random() < 0.4 or not seen
                     else word_rng.choice(S.TRAIN_POOL))
                seen.add(w)
                env.shift_word(w)
            env.step()
            trace.append(being.tick([], t, slow=(t % 10 == 0)))
            if t % SAMPLE_EVERY == 0 and t >= SWITCH - 2000:
                seg = trace[max(0, len(trace) - WINDOW):]
                pairs = [(bet_of(r["expected"]), r["net"]) for r in seg]
                pairs = [(b, n) for b, n in pairs if b != "不知道"]
                acc = (sum(1 for b, n in pairs
                           if (b == "赚" and n > 0) or (b == "亏" and n < 0)) / len(pairs)
                       if pairs else None)
                samples.append({"t": t, "acc": round(acc, 4) if acc is not None else None,
                                "recent": recent_pred(being.experience),
                                "cum": C.pred_stats(being.experience)["预测:赚"]["mean"]})
    finally:
        BS.net_of = _orig_net_of
        _FLIP["on"] = False

    def trough(key):
        vals = [s[key] for s in samples if s["t"] >= SWITCH and s[key] is not None]
        return round(min(vals), 4) if vals else None

    def recover(key):
        """反转后连续 3 个采样点 >= 0.5 的最早时刻（相对反转）。"""
        hit = 0
        for s in samples:
            if s["t"] < SWITCH or s[key] is None:
                continue
            if s[key] >= 0.5:
                hit += 1
                if hit >= 3:
                    return s["t"] - SWITCH
            else:
                hit = 0
        return None

    return {"seed": seed,
            "trough": {k: trough(k) for k in ("acc", "recent", "cum")},
            "recover": {k: recover(k) for k in ("acc", "recent", "cum")},
            "samples": samples}


def main() -> int:
    rows = [run(s) for s in SEEDS]
    for r in rows:
        print(f"seed={r['seed']}  谷底={r['trough']}  回正={r['recover']}")
    C.dump(HERE / "pilot4_result.json",
           {"ticks": TICKS, "switch_at": SWITCH, "recent_window": RECENT,
            "seeds": list(SEEDS),
            "rows": [{k: v for k, v in r.items() if k != "samples"} for r in rows],
            "samples": {str(r["seed"]): r["samples"] for r in rows}})
    return 0


if __name__ == "__main__":
    sys.exit(main())