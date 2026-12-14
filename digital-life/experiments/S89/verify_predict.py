# -*- coding: utf-8 -*-
"""S89-P1 验证：预测账加进去之后，行为账必须一字不变。"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from run import school as S   # noqa: E402

BASE_SHA = "65f31ef474c42d13"


def digest(d: dict) -> str:
    return hashlib.sha256(
        json.dumps(d, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def main() -> int:
    _, being, *_ = S.live(seed=42, ticks=5000, hidden_on=True,
                          sniff_budget=30, infer_on=True, exam=False,
                          predict_on=True)
    d = being.experience.export_live()
    pred = {k: v for k, v in d.items() if "预测:" in k}
    base = {k: v for k, v in d.items() if "预测:" not in k}

    print(f"总键={len(d)}  行为键={len(base)}  预测键={len(pred)}")
    print(f"行为账 sha={digest(base)}  基线={BASE_SHA}  "
          f"{'一致' if digest(base) == BASE_SHA else '★不一致★'}")

    for act in ("预测:赚", "预测:亏", "预测:不知道"):
        rows = [v for k, v in pred.items() if k.endswith("\x00" + act)]
        n = sum(v["n"] for v in rows)
        net = sum(v["net"] for v in rows)
        print(f"  {act:<8} 键={len(rows):>3}  n={n:>5}  mean={net / n if n else 0:+.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())