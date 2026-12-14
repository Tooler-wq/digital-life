# -*- coding: utf-8 -*-
"""规模梯度：词表变大时，泛化增益是升、是平、还是塌。

三档：686 / 1071 / 1312 词。每档跑 空账本 / 单世界 / 并集。
判据：excess = 并集命中率 − 空账本命中率；eff = excess / (1 − 空账本)。
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from core import Ledger, RealWorld, Being, exam  # noqa: E402

DATA = Path(r"H:\测试2\digital-life\data")

SCALES = [
    ("S", "rw_60.json", 6, 30_000),
    ("M", "rw_120.json", 8, 60_000),
    ("L", "rw_240.json", 10, 100_000),
]


def load(name):
    d = json.loads((DATA / name).read_text(encoding="utf-8"))
    return [(w, v["top"]) for w, v in d.items()]


def empty_exam(terms):
    w = RealWorld(terms, seed=1)
    b = Being(w, seed=1)
    return exam(b, terms, n=400)


def one_world(terms, ticks, seed=7):
    w = RealWorld(terms, seed=seed)
    b = Being(w, seed=seed)
    for _ in range(ticks):
        b.tick()
    return b


def union(terms, n_world, ticks, base_seed=100):
    led = Ledger()
    chars = defaultdict(Counter)
    for i in range(n_world):
        w = RealWorld(terms, seed=base_seed + i)
        b = Being(w, seed=base_seed + i)
        for _ in range(ticks):
            b.tick()
        led.merge_from(b.ledger.export())
        for ch, c in w.char_seen.items():
            chars[ch].update(c)
    w = RealWorld(terms, seed=1)
    w.char_seen = chars
    b = Being(w, seed=1)
    b.ledger = led
    return b


def main():
    out = {}
    for tag, fn, nw, ticks in SCALES:
        terms = load(fn)
        t0 = time.time()
        e = empty_exam(terms)
        s = one_world(terms, ticks)
        se = exam(s, terms, n=400)
        u = union(terms, nw, ticks)
        ue = exam(u, terms, n=400)
        row = {
            "scale": tag, "words": len(terms), "worlds": nw, "ticks": ticks,
            "empty": round(e["hit"], 4),
            "single": round(se["hit"], 4),
            "union": round(ue["hit"], 4),
            "excess_union": round(ue["hit"] - e["hit"], 4),
            "excess_single": round(se["hit"] - e["hit"], 4),
            "eff": round((ue["hit"] - e["hit"]) / (1 - e["hit"]), 4),
            "infer_hit": round(ue["infer_hit"], 4) if ue["infer_hit"] else None,
            "infer_n": ue["infer_n"],
            "sec": round(time.time() - t0, 1),
        }
        out[tag] = row
        print(json.dumps(row, ensure_ascii=False))

    print("\n== 规模梯度 ==")
    print(f"{'档':<3}{'词':>6}{'世界':>5}{'拍':>8}{'空':>8}{'单':>8}{'并':>8}{'增益':>8}{'效率':>8}")
    for tag, _, _, _ in SCALES:
        r = out[tag]
        print(f"{r['scale']:<3}{r['words']:>6}{r['worlds']:>5}{r['ticks']:>8}"
              f"{r['empty']*100:>7.1f}%{r['single']*100:>7.1f}%{r['union']*100:>7.1f}%"
              f"{r['excess_union']*100:>+7.1f}{r['eff']*100:>7.1f}%")

    (DATA / "scale_result.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n写出 data/scale_result.json")


if __name__ == "__main__":
    main()