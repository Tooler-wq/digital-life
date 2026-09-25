# -*- coding: utf-8 -*-
"""消化 —— 把账本压回可控大小。**个体是消化器，不是存储罐。**

总纲 §7.1 三条去向，这里做第一条：

    ① 99.99% → **提炼成规则后丢弃**   ← 本文件
    ② 可查证的 → 归档成外部器官        ← 器官还没做（S?）
    ③ 塑造个性的 → 留作指纹            ← 指纹还没做（S?）

★★ 消化**只丢「已经被结论取代的原件」**。这张表是设计的命门：

    | 东西 | 决策读它吗 | 能不能压 |
    |---|---|---|
    | 元经验的结论 `per_state` | **读** | **永不删**（它是规则，是提炼的产物） |
    | 活跃个案 `_live` | **读** | **永不删** |
    | 归档个案 `_archived` | 不读 | **可以压**（消化的原料） |
    | 退役个案 `retired` | 不读 | **可以压** |

    所以消化**结构上不可能改变行为** —— 这不是"我们小心一点"，是它的形状决定的。

★ 一条元经验（「grab 在 rich 好、lean 是坑」）已经替那 N 条个案说了话。
  原件留着不占便宜，只占地方。

★ 幂等：第二次消化时剩下的都 ≤ `keep_recent` → 一条也不丢。

⚠️ 它**不判断哪个结论对** —— 只判断"这条原件的话是不是已经有人替它说了"。
"""

from __future__ import annotations

from core.tuning import KEEP_RECENT, TRIGGER_AT
from .experience import Experience
from .meta import MetaLedger


class Digest:
    def __init__(self, keep_recent: int = KEEP_RECENT, trigger_at: int = TRIGGER_AT) -> None:
        self.keep_recent = keep_recent    # 最近的这些留着（万一要复查）
        self.trigger_at = trigger_at      # 归档攒到这个数就该消化了
        self.runs = 0
        self.dropped = 0
        # ★ 消化掉过哪些键（只增）—— 这是**经历的痕迹**：
        #   原件不在了，但"我曾经经历过这件事"这条事实还在。
        #   它是指纹的一格，也是判"孤儿理由"的依据。
        self.dropped_keys: set[tuple[str, str]] = set()

    def due(self, exp: Experience) -> bool:
        return exp.archived_count >= self.trigger_at

    def run(self, exp: Experience, meta: MetaLedger) -> dict:
        rows = exp.archived_items()
        cut = max(0, len(rows) - self.keep_recent)
        kept: list[dict] = []
        dropped = kept_uncovered = 0
        for i, row in enumerate(rows):
            state, action = row["key"]
            if i < cut:
                if meta.view(state, action) is not None:
                    dropped += 1                 # 结论已被元经验接管 → 原件可以走
                    self.dropped_keys.add((state, action))
                    continue
                kept_uncovered += 1              # **还没被接管 → 不许丢**
            kept.append(row)
        exp.replace_archive(kept, dropped)

        mrows = list(meta.retired)
        mcut = max(0, len(mrows) - self.keep_recent)
        mkept: list[tuple] = []
        mdropped = 0
        for i, item in enumerate(mrows):
            state, action = item[0], item[1]
            if i < mcut and meta.view(state, action) is not None:
                mdropped += 1
                continue
            mkept.append(item)
        meta.replace_retired(mkept, mdropped)

        self.runs += 1
        self.dropped += dropped + mdropped
        return {
            "archived_before": len(rows), "archived_after": len(kept),
            "dropped": dropped, "retired_dropped": mdropped,
            "kept_uncovered": kept_uncovered,
        }

    def snapshot(self) -> dict:
        return {"runs": self.runs, "dropped": self.dropped,
                "dropped_keys": len(self.dropped_keys),
                "keep_recent": self.keep_recent, "trigger_at": self.trigger_at}
