# -*- coding: utf-8 -*-
"""噪声幅度扫描：找让 individuation 距离 >0 的临界噪声，且不破坏系统。

对每个噪声倍数，跑两个不同 seed 的实例（同剧本），比指纹距离。
同时看是否破坏「跑通判据」（无崩溃、自纠照常）。
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from run_live import Life, SCRIPT, HZ
from observe.identity import fingerprint, distance

out = []

# 直接操控 Life 内部的噪声参数：装配后把 Drive.noise 和 AffectField.noise 放大
def run(seed, mult, ticks=2400):
    life = Life(lm=None, seed=seed)
    # 放大噪声
    for d in life.drives.drives.values():
        d.noise *= mult
    life.affect.noise *= mult
    script = {int(round(t * HZ)): (t, k, x) for t, k, x in SCRIPT}
    for i in range(ticks):
        life.tick(script.get(i))
    return life

for mult in (1.0, 3.0, 10.0, 30.0):
    A = run(seed=42, mult=mult)
    C = run(seed=43, mult=mult)
    d = distance(fingerprint(A), fingerprint(C))
    st = A.thinker.stats()
    out.append(f"mult={mult:>4}  individuation={d['total']} "
               f"(slices={d['slices']}, shared={d['shared']}) "
               f"routesA={len(A.routes.routes)} missesA="
               f"{sum(len(v) for v in A.lessons.misses.values())} "
               f"routesC={len(C.routes.routes)} missesC="
               f"{sum(len(v) for v in C.lessons.misses.values())} "
               f"reject={st.get('think_rejected',0)}")

with open(os.path.join("store", "_entropy_scan.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
