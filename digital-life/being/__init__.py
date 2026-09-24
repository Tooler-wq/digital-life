# -*- coding: utf-8 -*-
"""being —— 个体：驱力 + 疼 + 归因 + 一拍的生命体征。

★ 本包（以及 route、ledger）不许 import 任何模型、网络、GPU 库。
  个体 = 纯 CPU 规则（总纲 §5 技术定位）。
  这条不是"风格偏好"，是架构边界 —— `run/infant.py` 里的 P1 会当场扫描验证。
"""

from .attribution import Attribution
from .drive import Drive
from .pain import Pain, PainSignal
from .self import Being

__all__ = ["Attribution", "Drive", "Pain", "PainSignal", "Being"]
