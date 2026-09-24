# -*- coding: utf-8 -*-
"""说法账 —— 谁说过什么、锚验过没有、最后用没用。**只追加。**

总纲 §18 那条铁律在这里落地：**未核实的值不许被当作前提**（真值传染）。

    「验过」的说法 → 可以当事实用
    「没验过」的说法 → 只能用，不能信

★ 它跟经验账的区别：
    经验账记的是"**哪条路好走**"（我该找谁）
    说法账记的是"**谁说过什么**"（他说的算不算数）—— 它是对外的记录
"""

from __future__ import annotations


class ClaimLedger:
    def __init__(self) -> None:
        self._rows: list[dict] = []
        self.verified = 0        # 过了锚的
        self.blocked = 0         # **器官说了话，但锚不认**（脏数据被拦下的次数）
        self.used = 0            # 它拿去用的
        self.refuted = 0         # 用了之后发现是错的

    def note(self, t: int, q: dict, organ: str, claim: dict,
             verified: bool, why: str) -> dict:
        row = {"t": t, "q": q["text"], "kind": q["kind"], "organ": organ,
               "said": claim.get("value"), "verified": verified, "why": why}
        self._rows.append(row)
        if verified:
            self.verified += 1
        else:
            self.blocked += 1
        return row

    def used_one(self, wrong: bool) -> None:
        self.used += 1
        if wrong:
            self.refuted += 1

    @property
    def count(self) -> int:
        return len(self._rows)

    def snapshot(self) -> dict:
        return {"rows": len(self._rows), "verified": self.verified,
                "blocked": self.blocked, "used": self.used, "refuted": self.refuted}

    def blocked_examples(self, k: int = 3) -> list[dict]:
        return [r for r in self._rows if not r["verified"]][:k]
