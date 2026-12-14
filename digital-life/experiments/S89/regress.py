# -*- coding: utf-8 -*-
"""S89 回归 —— 默认配置下账本必须与 HEAD 逐键一致。

跑法（两版各跑一次，比输出的两个哈希）：
    python experiments/S89/regress.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from run import school as S   # noqa: E402


def digest(d: dict) -> str:
    s = json.dumps(d, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def main() -> int:
    _, being, *_ = S.live(seed=42, ticks=5000, hidden_on=True,
                          sniff_budget=30, infer_on=True, exam=False)
    d = being.experience.export_live()
    print(f"keys={len(d)} sha={digest(d)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())