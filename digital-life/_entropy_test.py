# -*- coding: utf-8 -*-
"""真熵源验收：同 seed 复现 / 异 seed 分歧 / 默认真随机 / noise=0 退化确定。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from life.drives import Drive, DriveField
from life.affect import AffectField

out = []

def run_drives(seed, noise=0.01, ticks=200):
    df = DriveField([Drive("c", 0.75, 0.55, 1.0, drift=-0.010, noise=noise)],
                    tick_hz=10.0, seed=seed)
    seq = []
    for _ in range(ticks):
        df.step()
        seq.append(round(df.drives["c"].value, 5))
    return seq

def run_affect(seed, noise=0.03, ticks=200):
    af = AffectField(lam=0.95, tick_hz=10.0, seed=seed, noise=noise)
    seq = []
    for _ in range(ticks):
        af.step(instant_valence=-0.1, instant_arousal=0.4)
        seq.append(round(af.valence, 5))
    return seq

# ① 同 seed 两次 → 逐字一致（可复现）
s1 = run_drives(seed=42)
s2 = run_drives(seed=42)
out.append(f"① 同 seed 复现（drives）: {'PASS' if s1 == s2 else 'FAIL'}")

# ② 异 seed → 分歧
s3 = run_drives(seed=43)
diverge = any(a != b for a, b in zip(s1, s3))
out.append(f"② 异 seed 分歧（drives）: {'PASS' if diverge else 'FAIL'}")

# ③ 默认 None（真随机）→ 两次不同
r1 = run_drives(seed=None)
r2 = run_drives(seed=None)
out.append(f"③ 默认真随机不同（drives）: {'PASS' if r1 != r2 else 'FAIL'}")

# ④ noise=0 → 退化确定（向后兼容，同 seed 与不同 seed 都逐字一致）
z1 = run_drives(seed=42, noise=0.0)
z2 = run_drives(seed=99, noise=0.0)
out.append(f"④ noise=0 退化确定（drives）: {'PASS' if z1 == z2 else 'FAIL'}")

# ⑤ 心情：同 seed 复现 / 异 seed 分歧
a1 = run_affect(seed=7)
a2 = run_affect(seed=7)
a3 = run_affect(seed=8)
out.append(f"⑤ 同 seed 复现（affect）: {'PASS' if a1 == a2 else 'FAIL'}")
out.append(f"⑤ 异 seed 分歧（affect）: "
           f"{'PASS' if any(x != y for x, y in zip(a1, a3)) else 'FAIL'}")

# ⑥ 心情 noise=0 退化确定
az1 = run_affect(seed=1, noise=0.0)
az2 = run_affect(seed=2, noise=0.0)
out.append(f"⑥ noise=0 退化确定（affect）: {'PASS' if az1 == az2 else 'FAIL'}")

with open(os.path.join("store", "_entropy_result.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out))
    f.write("\n")
