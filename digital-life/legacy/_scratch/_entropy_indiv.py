# -*- coding: utf-8 -*-
"""individuation 实测：两个不同 seed 的实例跑同一剧本，比八格指纹距离。

关键问题：真熵源能否让**离散的账本事件**（走过的路/成过的卡/撞过的墙）在
两次运行间产生分歧 —— 而不只是**连续的驱力值**变。这决定 individuation
能不能从 0.0 变成 >0。
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from run_live import Life, SCRIPT, HZ
from observe.identity import fingerprint, distance

out = []

def run(seed, ticks=2400):
    life = Life(lm=None, seed=seed)
    script = {int(round(t * HZ)): (t, k, x) for t, k, x in SCRIPT}
    for i in range(ticks):
        life.tick(script.get(i))
    return life

# 跑三遍：同 seed×2（验证度量噪声为 0）、异 seed×2（验证熵源产生分歧）
A = run(seed=42)
B = run(seed=42)
C = run(seed=43)

fpA = fingerprint(A)
fpB = fingerprint(B)
fpC = fingerprint(C)

d_same = distance(fpA, fpB)
d_diff = distance(fpA, fpC)

out.append(f"同 seed 距离: total={d_same['total']} slices={d_same['slices']} shared={d_same['shared']}")
out.append(f"异 seed 距离: total={d_diff['total']} slices={d_diff['slices']} shared={d_diff['shared']}")
out.append(f"八格逐格（异 seed）: {d_diff['parts']}")
out.append(f"账本计数 A: facts={len(A.facts.cards)} routes={len(A.routes.routes)} "
           f"misses={sum(len(v) for v in A.lessons.misses.values())}")
out.append(f"账本计数 C: facts={len(C.facts.cards)} routes={len(C.routes.routes)} "
           f"misses={sum(len(v) for v in C.lessons.misses.values())}")

with open(os.path.join("store", "_entropy_indiv.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
