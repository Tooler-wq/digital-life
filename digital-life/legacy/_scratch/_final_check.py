# -*- coding: utf-8 -*-
"""最终 import 验证：确认所有改动模块能正常导入、核心类构造正常。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

out = []
try:
    from life.drives import Drive, DriveField
    from life.affect import AffectField
    from mind.judge import Judge, Claim
    df = DriveField([Drive("c", 0.75, 0.5, 1.0, drift=-0.01, noise=0.01)], seed=42)
    df.step()
    af = AffectField(seed=42, noise=0.03)
    af.step(instant_valence=0.1)
    j = Judge(seed=42)
    a = Claim(source="A", text="x", exact=False, reliability=0.9, calls=6)
    b = Claim(source="B", text="y", exact=False, reliability=0.9, calls=6)
    v = j._judge("泛泛交谈", [a, b])
    out.append("IMPORT_OK has_hand=False judge_chosen=" + repr(v.chosen))
    out.append("seed_reproducible=" + str(Judge(seed=42)._judge("泛泛交谈", [a, b]).chosen == v.chosen))
except Exception as e:
    import traceback
    out.append("FAIL\n" + traceback.format_exc())

with open(os.path.join("store", "_final_check.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
