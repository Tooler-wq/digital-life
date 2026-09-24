# -*- coding: utf-8 -*-
"""ledger —— 它自己长的东西（只追加）。

这里是"规则 B"：不是谁给它的，是经历在它身上留下的。

★ 边界（写进接口里的，不是写在文档里的）：
  账本只有 `record()` 这一个写入口，**没有 update、没有 delete**。
  归并（个案 → 元经验）也不是"删掉个案"，是**把个案移进归档** ——
  live 和 archived 两边都留着，历史不丢。

★ 单一路径：决策依据全部从账里读出来，账本身不做决定。
"""

from .claims import ClaimLedger
from .digest import Digest
from .experience import ALWAYS, Experience
from .meta import MetaLedger

__all__ = ["ALWAYS", "Experience", "MetaLedger", "Digest", "ClaimLedger"]
