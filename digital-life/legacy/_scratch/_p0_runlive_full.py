# -*- coding: utf-8 -*-
"""跑完整 run_live（1800 tick），确认自纠机制没被 P0 破坏。"""
import subprocess
import sys
import os

PY = sys.executable
ROOT = os.path.dirname(os.path.abspath(__file__))

p = subprocess.run([PY, "-X", "utf8", os.path.join(ROOT, "run_live.py")],
                   cwd=ROOT, capture_output=True, text=True,
                   encoding="utf-8", errors="replace", timeout=300)
out = [f"exit={p.returncode}"]
out.extend((p.stdout or "").strip().splitlines()[-18:])
if p.returncode != 0:
    out.append("stderr：")
    out.extend((p.stderr or "").strip().splitlines()[-10:])

with open(os.path.join(ROOT, "store", "_p0_runlive_full.txt"), "w",
          encoding="utf-8") as f:
    f.write("\n".join(out))
print("DONE")
