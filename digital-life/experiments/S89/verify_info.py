# -*- coding: utf-8 -*-
"""S89-P2 验证：旁路账打开后，行为账仍与基线逐键一致。"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from run import school as S                       # noqa: E402
from experiments.S89.info_ledger import InfoLedger  # noqa: E402

BASE_SHA = "65f31ef474c42d13"


def digest(d: dict) -> str:
    return hashlib.sha256(
        json.dumps(d, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def main() -> int:
    info = InfoLedger(window=3)
    _, being, *_ = S.live(seed=42, ticks=5000, hidden_on=True,
                          sniff_budget=30, infer_on=True, exam=False,
                          info_ledger=info)
    d = being.experience.export_live()
    print(f"行为账 keys={len(d)} sha={digest(d)} 基线={BASE_SHA} "
          f"{'一致' if digest(d) == BASE_SHA else '★不一致★'}")
    print("旁路账:", info.summary())
    rows = info.rows[:3]
    for r in rows:
        print(" ", {k: r[k] for k in
                    ("t", "word", "attr_after", "cost", "expected_before",
                     "window_nets", "decision_gain", "attribution")})
    return 0


if __name__ == "__main__":
    sys.exit(main())