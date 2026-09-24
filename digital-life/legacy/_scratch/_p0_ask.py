# -*- coding: utf-8 -*-
"""跑真实 ask.py 装嘴/拔嘴对照，验证 P0 验收标准。"""
import subprocess
import sys
import os

PY = sys.executable
ROOT = os.path.dirname(os.path.abspath(__file__))

out = []
for label, extra in [("装嘴", []), ("拔嘴", ["--no-llm"])]:
    p = subprocess.run([PY, "-X", "utf8", os.path.join(ROOT, "ask.py"),
                        "--per-q", "30", "--settle", "80"] + extra,
                       cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=300)
    out.append(f"===== {label} (exit={p.returncode}) =====")
    # 取关键汇总行
    lines = (p.stdout or "").strip().splitlines()
    for ln in lines:
        if any(k in ln for k in ("一问一答跑完", "答出", "未决", "· 缺手",
                                 "· 口说无凭", "身体账", "· 形状误判")):
            out.append(ln)
    out.append("")

with open(os.path.join(ROOT, "store", "_p0_ask_compare.txt"), "w",
          encoding="utf-8") as f:
    f.write("\n".join(out))
print("DONE")
