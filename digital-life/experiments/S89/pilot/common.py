# -*- coding: utf-8 -*-
"""S89 Pilot 公用工具。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from run import school as S   # noqa: E402

PRED = ("预测:赚", "预测:亏", "预测:不知道")
D_FLAGS = dict(s89_unknown_equal=False, s89_sniff_boost=False, s89_downgrade=False)
A_FLAGS = dict(s89_unknown_equal=True, s89_sniff_boost=True, s89_downgrade=True)


def pred_stats(exp) -> dict:
    """从账本汇总三类预测的键数 / 样本 / 均值。"""
    d = exp.export_live()
    out = {}
    for act in PRED:
        keys = n = 0
        net = 0.0
        for k, v in d.items():
            if k.startswith("always\x00"):
                continue          # 无条件键是另一笔，别把它算进情境键的 n
            if k.endswith("\x00" + act):
                keys += 1
                n += v["n"]
                net += v["net"]
        out[act] = {"keys": keys, "n": n,
                    "mean": round(net / n, 4) if n else None}
    return out


def sniff_rate(trace: list) -> float:
    if not trace:
        return 0.0
    return sum(1 for r in trace if r["action"] == "sniff") / len(trace)


def task_score(curve: list) -> float | None:
    return curve[-1][1] if curve else None


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")