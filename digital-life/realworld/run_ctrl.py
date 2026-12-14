# -*- coding: utf-8 -*-
"""控制变量：把"词多"和"跑得多"拆开，看增益到底由谁驱动。"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from core import Ledger, RealWorld, Being, exam  # noqa: E402

DATA = Path(r"H:\测试2\digital-life\data")
FILES = [("S", "rw_60.json"), ("M", "rw_120.json"), ("L", "rw_240.json")]


def load(name):
    d = json.loads((DATA / name).read_text(encoding="utf-8"))
    return [(w, v["top"]) for w, v in d.items()]


def train(terms, n_world, ticks, base_seed=100, sniff_cap=60, key_len=1):
    led = Ledger()
    chars = defaultdict(Counter)
    for i in range(n_world):
        w = RealWorld(terms, seed=base_seed + i, sniff_cap=sniff_cap, key_len=key_len)
        b = Being(w, seed=base_seed + i)
        for _ in range(ticks):
            b.tick()
        led.merge_from(b.ledger.export())
        for ch, c in w.char_seen.items():
            chars[ch].update(c)
    w = RealWorld(terms, seed=1, key_len=key_len)
    w.char_seen = chars
    b = Being(w, seed=1)
    b.ledger = led
    return b


def empty(terms):
    w = RealWorld(terms, seed=1)
    return exam(Being(w, seed=1), terms, n=400)


def empty_kl(terms, key_len=1):
    w = RealWorld(terms, seed=1, key_len=key_len)
    return exam(Being(w, seed=1), terms, n=400)["hit"]


def m3(being):
    hi, lo = [0, 0], [0, 0]
    for ch, ctr in being.world.char_seen.items():
        tot = sum(ctr.values())
        if tot < 3:
            continue
        c, k = ctr.most_common(1)[0]
        pur = k / tot
        v = being.ledger.view(f"{ch}*|推:{c}", "eat")
        if v is None:
            continue
        eat = 1 if v[0] > 0 else 0
        if pur >= 0.8:
            hi[0] += eat
            hi[1] += 1
        elif pur <= 0.5:
            lo[0] += eat
            lo[1] += 1
    return (hi[0] / hi[1] if hi[1] else None, hi[1],
            lo[0] / lo[1] if lo[1] else None, lo[1])


def main():
    print("A. 固定 6 世界 × 3 万拍，只换词表")
    print(f"{'档':<3}{'词':>6}{'空':>7}{'并':>7}{'增益':>8}{'效率':>7}")
    A = {}
    for tag, fn in FILES:
        terms = load(fn)
        e = empty(terms)["hit"]
        b = train(terms, 6, 30_000)
        u = exam(b, terms, n=400)["hit"]
        A[tag] = (len(terms), e, u, u - e, (u - e) / (1 - e))
        print(f"{tag:<3}{len(terms):>6}{e*100:>6.1f}%{u*100:>6.1f}%"
              f"{(u-e)*100:>+7.1f}{(u-e)/(1-e)*100:>6.1f}%")

    print("\nB. 固定 L 词表（1312），只换世界数（每世界 10 万拍）")
    print(f"{'世界':>4}{'并':>7}{'增益':>8}{'效率':>7}{'高纯吃':>8}{'低纯吃':>8}")
    terms = load("rw_240.json")
    e = empty(terms)["hit"]
    B = {}
    for nw in (1, 4, 10, 20, 40):
        b = train(terms, nw, 100_000)
        u = exam(b, terms, n=400)["hit"]
        h, hn, l, ln = m3(b)
        B[nw] = (u, u - e, (u - e) / (1 - e), h, l)
        print(f"{nw:>4}{u*100:>6.1f}%{(u-e)*100:>+7.1f}{(u-e)/(1-e)*100:>6.1f}%"
              f"{(h or 0)*100:>7.1f}%{(l or 0)*100:>7.1f}%")

    print("\nC. 固定 L 词表 + 10 世界，只换嗅探预算")
    print(f"{'预算':>5}{'并':>7}{'增益':>8}{'效率':>7}{'闻':>7}{'高纯吃':>8}{'低纯吃':>8}{'n低':>5}")
    C = {}
    for cap in (60, 200, 600, 1200):
        b = train(terms, 10, 100_000, sniff_cap=cap)
        u = exam(b, terms, n=400)["hit"]
        h, hn, l, ln = m3(b)
        C[cap] = (u, u - e, (u - e) / (1 - e), h, l, ln)
        n_sniff = sum(b.world.char_seen[c].total() for c in b.world.char_seen)
        print(f"{cap:>5}{u*100:>6.1f}%{(u-e)*100:>+7.1f}{(u-e)/(1-e)*100:>6.1f}%"
              f"{n_sniff:>7}{(h or 0)*100:>7.1f}%{(l or 0)*100:>7.1f}%{ln:>5}")

    print("\nD. 纯化词表：只留高纯首字（10 世界 × 10 万拍）")
    by_ch = defaultdict(Counter)
    for w, top in terms:
        by_ch[w[0]][top] += 1

    def pur(ch):
        c = by_ch[ch]
        return c.most_common(1)[0][1] / sum(c.values())

    print(f"{'阈值':>5}{'词':>6}{'纯度':>7}{'空':>7}{'并':>7}{'增益':>8}{'效率':>7}")
    D = {}
    for thr in (0.0, 0.7, 0.9, 1.0):
        sub = [(w, t) for w, t in terms if pur(w[0]) >= thr]
        e2 = empty(sub)["hit"]
        b = train(sub, 10, 100_000)
        u = exam(b, sub, n=400)["hit"]
        tot_p = sum(pur(w[0]) for w, _ in sub) / len(sub)
        D[thr] = (len(sub), tot_p, e2, u, u - e2, (u - e2) / (1 - e2))
        print(f"{thr:>5.1f}{len(sub):>6}{tot_p*100:>6.1f}%{e2*100:>6.1f}%{u*100:>6.1f}%"
              f"{(u-e2)*100:>+7.1f}{(u-e2)/(1-e2)*100:>6.1f}%")

    print("\nE. 推断单位：首字 vs 前两字（10 世界 × 10 万拍）")
    print(f"{'单位':>5}{'键数':>7}{'推断准':>8}{'空':>7}{'并':>7}{'增益':>8}")
    E = {}
    for kl in (1, 2):
        b = train(terms, 10, 100_000, key_len=kl)
        r = exam(b, terms, n=400)
        e3 = empty_kl(terms, kl)
        tot_p = sum(pur(w[:kl]) for w, _ in terms) / len(terms) if kl == 1 else None
        E[kl] = (r["hit"], r["infer_acc"], e3, r["hit"] - e3)
        print(f"{kl:>5}{len(b.world.char_seen):>7}{(r['infer_acc'] or 0)*100:>7.1f}%"
              f"{e3*100:>6.1f}%{r['hit']*100:>6.1f}%{(r['hit']-e3)*100:>+7.1f}")

    (DATA / "ctrl_result.json").write_text(
        json.dumps({"A": A, "B": B, "C": C, "D": D, "E": E}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print("\n写出 data/ctrl_result.json")


if __name__ == "__main__":
    main()