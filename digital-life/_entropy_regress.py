# -*- coding: utf-8 -*-
"""全量回归：逐个 import 并跑 demo 的 main，捕获退出码与异常。"""
import sys, os, io, contextlib, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

DEMOS = [
    "demo_tools", "demo_autonomy", "demo_verify", "demo_honesty",
    "demo_experience", "demo_judgment", "demo_classify", "demo_think",
    "demo_learn",
]

out = []
for name in DEMOS:
    try:
        mod = __import__(name)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            mod.main()
        out.append(f"OK   {name}")
    except SystemExit as e:
        out.append(f"OK   {name} (exit={e.code})")
    except Exception:
        out.append(f"FAIL {name}\n{traceback.format_exc()}")

with open(os.path.join("store", "_entropy_regress.txt"), "w",
          encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
