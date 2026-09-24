# -*- coding: utf-8 -*-
"""全量回归：逐个跑不依赖 LM Studio 的 demo，记录退出码。

用 subprocess 跑，避免控制台编码问题。结果写 store/_p0_regression.txt。
"""
import subprocess
import sys
import os

PY = sys.executable
ROOT = os.path.dirname(os.path.abspath(__file__))

# 不依赖 LM Studio 的 demo（demo_realmodel/demo_web/demo_vision 需要本机模型/网络）
DEMOS = [
    "main.py",
    "demo_tools.py",
    "demo_autonomy.py",
    "demo_verify.py",
    "demo_honesty.py",
    "demo_experience.py",
    "demo_judgment.py",
    "demo_classify.py",
    "demo_think.py",
    "demo_sleep.py",
    "demo_learn.py",
]

out = []
for d in DEMOS:
    p = subprocess.run([PY, "-X", "utf8", os.path.join(ROOT, d)],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120)
    ok = p.returncode == 0
    out.append(f"[{'OK ' if ok else 'FAIL'}] {d}  (exit={p.returncode})")
    if not ok:
        # 截取最后的错误
        tail = (p.stderr or p.stdout or "").strip().splitlines()[-5:]
        out.extend(f"      {line}" for line in tail)

out.append("\n=== run_live.py（长跑，快进）===")
p = subprocess.run([PY, "-X", "utf8", os.path.join(ROOT, "run_live.py"),
                    "--ticks", "600"],
                   cwd=ROOT, capture_output=True, text=True,
                   encoding="utf-8", errors="replace", timeout=180)
out.append(f"exit={p.returncode}")
out.append(f"stdout 末 15 行：")
out.extend((p.stdout or "").strip().splitlines()[-15:])
if p.returncode != 0:
    out.append("stderr：")
    out.extend((p.stderr or "").strip().splitlines()[-10:])

with open(os.path.join(ROOT, "store", "_p0_regression.txt"), "w",
          encoding="utf-8") as f:
    f.write("\n".join(out))
print("DONE")
