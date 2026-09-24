# -*- coding: utf-8 -*-
"""route —— 通路：找哪个（它自己长）。

总纲 §5.3 的分工，一半写死、一半长出来：

    「怎么找」（检索引擎）→ **你写死**      → `index.py`
    「找哪个」（刺激→反应的映射）→ 它自己长  → `nerves.py`（读账决定）
                                              `reflex.py`（熟了就不再想）

三者的分工不能混：

    ledger/   账（唯一真相来源，只追加）
    nerves    读账 → 决定这一步往哪走（慢路径）
    reflex    熟了 → 直接出招，不再比较（快路径）
    index     给快路径 O(1) 直取；给慢路径分派候选（不改决策）

★ 边界：通路层只学"往哪走"，**不学"对不对"**（§21）。
  对不对是外部锚的事（`organs/gate.py`，S5），这里管不着。
"""

from .index import Index, Lookup
from .nerves import Choice, Nerves
from .reflex import Reflex, ReflexArc

__all__ = ["Index", "Lookup", "Choice", "Nerves", "Reflex", "ReflexArc"]
