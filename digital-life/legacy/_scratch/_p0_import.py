# -*- coding: utf-8 -*-
import sys
sys.path.insert(0, ".")
err = []
try:
    import mind.action
    import mind.think
    import mind.loop
    import organs.toolbox
    from organs.toolbox import Toolbox
    err.append(f"IMPORT_OK has_hand={Toolbox({'x':'y'}).has_hand()}")
except Exception as e:
    import traceback
    err.append("IMPORT_FAIL")
    err.append(traceback.format_exc())

with open("store/_p0_import.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(err))
print("DONE")
