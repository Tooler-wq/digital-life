# -*- coding: utf-8 -*-
"""route —— 通路：找哪个（它自己长）。

总纲 §5.3 的分工，这里只占一半：

    「怎么找」（检索引擎）→ 你写死        → `index.py`（S3）
    「找哪个」（刺激→反应的映射）→ 它自己长 → `nerves.py`

★ 边界：通路账只学"往哪走"，**不学"对不对"**（§21）。
  对不对是外部锚的事（`organs/gate.py`，S5），这里管不着。
"""

from .nerves import Choice, Nerves

__all__ = ["Choice", "Nerves"]
