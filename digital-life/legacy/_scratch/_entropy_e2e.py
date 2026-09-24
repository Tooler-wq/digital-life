# -*- coding: utf-8 -*-
"""端到端：真实 Life 跑三遍（同 seed×2 + 异 seed×1），比对行为轨迹分歧。

用 import 方式装配 Life，避免子进程 stdout 编码坑。跑 800 tick（80 秒模拟，
剧本覆盖前 150 秒内的关键事件 + 自主时段），比对各拍 drives/affect 快照。
"""
import sys, os, io, contextlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from run_live import Life, SCRIPT, HZ

out = []

def run(seed, ticks=800):
    life = Life(lm=None, seed=seed)   # 拔嘴跑：纯内核，测熵源是否破坏内核
    script = {int(round(t * HZ)): (t, k, x) for t, k, x in SCRIPT}
    trace = []
    for i in range(ticks):
        life.tick(script.get(i))
        trace.append((
            tuple(round(v, 6) for v in life.drives.snapshot().values()),
            round(life.affect.valence, 6),
        ))
    return trace

a1 = run(seed=42)
a2 = run(seed=42)
a3 = run(seed=43)

out.append(f"① 同 seed 两次运行逐字一致: {'PASS' if a1 == a2 else 'FAIL'}")
out.append(f"② 异 seed 运行轨迹分歧: "
           f"{'PASS' if any(x != y for x, y in zip(a1, a3)) else 'FAIL'}")

# 量化分歧程度：异 seed 有多少拍不同
diff_ticks = sum(1 for x, y in zip(a1, a3) if x != y)
out.append(f"   → 异 seed 分歧 tick 数: {diff_ticks}/{min(len(a1), len(a3))}")

# 默认真随机两次不同
b1 = run(seed=None)
b2 = run(seed=None)
out.append(f"③ 默认真随机（无 seed）两次不同: {'PASS' if b1 != b2 else 'FAIL'}")

with open(os.path.join("store", "_entropy_e2e.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
