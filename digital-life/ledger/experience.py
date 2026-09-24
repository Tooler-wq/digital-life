# -*- coding: utf-8 -*-
"""经验账 —— 在什么情境下，这个动作赚了还是亏了。

两层键：

    (state, action)      条件化的个案  ——「在富足时抢」
    ("always", action)   无条件偏经验  ——「抢就是好」

后者是"还没被打过脸的旧结论"的住处。它不会主动消失 ——
只有当某个动作真的在两个情境上分裂了，`MetaLedger` 才会把它请进归档。

★ 两条边界：

  1. **记账用动作净收益**（`world.actions.net_of` 给的），不是余额变化。
     余额有上下限，吃饱/饿到底会把信号钳成 0，负证据就停止累积了。

  2. **只追加。** `record()` 是唯一写入口；`archive()` 只是把个案
     从 live 移到 archived —— 归档不等于删除，两边的记录都在。

★ 它不做决定。决定在 `route/nerves.py`（读这张账的人）。
"""

from __future__ import annotations

from functools import lru_cache

ALWAYS = "always"


@lru_cache(maxsize=4096)
def ladder(state: str) -> tuple[str, ...]:
    """情境的**阶梯：从细到粗**，最后一级是 always（跨所有情境）。

        rich+calm+兽果#full
        rich+calm+兽果          （去掉“它自己现在的样子”）
        rich+calm               （去掉词）
        rich                    （去掉天气）
        always                  （跨所有情境）

    ★★ 只许**细→粗**（旧架构用血换的边界）：
       反着走就是“拿粗证据冒充细证据”—— 那是编造，不是学习。
    """
    out = [state]
    core = state
    if "#" in core:
        core = core.split("#", 1)[0]
        out.append(core)
    parts = core.split("+")
    while len(parts) > 1:
        parts = parts[:-1]
        out.append("+".join(parts))
    if out[-1] != ALWAYS:
        out.append(ALWAYS)
    return tuple(out)


class Experience:
    def __init__(self, condition_blind: bool = False,
                 min_samples: int = 8, coarse_decay: float = 0.85) -> None:
        self.condition_blind = condition_blind      # True = 拔掉"经验带条件"这个能力
        # ★ 回退的两把旋钮（S12 情境层级）：
        #   min_samples —— 细层样本到多少才配“直接用”（不够就往下退）
        #   coarse_decay —— 每退一级打多少折（混装证据不能和实证一样硬）
        self.min_samples = min_samples
        self.coarse_decay = coarse_decay
        self._live: dict[tuple[str, str], dict] = {}
        self._archived: list[dict] = []
        self._n_by_action: dict[str, int] = {}      # O(1) 判断“这个动作有没有新东西”
        self.digested = 0        # 被消化掉多少条（只增：历史不丢，只是不占地方了）

    # -- 写（唯一入口，只追加）-------------------------------------------
    def record(self, state: str, action: str, net: float) -> None:
        keys = [(ALWAYS, action)]
        if not self.condition_blind:
            keys.append((state, action))
        for key in keys:
            st = self._live.setdefault(key, {"n": 0, "ok": 0, "bad": 0, "net": 0.0})
            st["n"] += 1
            st["net"] += net
            if net > 0:
                st["ok"] += 1
            elif net < 0:
                st["bad"] += 1
        self._n_by_action[action] = self._n_by_action.get(action, 0) + 1

    def total_of(self, action: str) -> int:
        """这个动作一共记了多少笔（O(1)）。

        用途：归并（`MetaLedger.try_merge`）是 O(情境数) 的重活，
        不能每拍都跑（30 万拍实测超时）。有了这个 O(1) 计数器，
        归并就能先问一句“这个动作的账变了没”，没变就直接回去。
        """
        return self._n_by_action.get(action, 0)

    def archive(self, key: tuple[str, str]) -> dict | None:
        """把一个活跃个案移进归档（归并吸收它时调用）。不是删除。"""
        st = self._live.pop(key, None)
        if st is None:
            return None
        self._archived.append({"key": key, **st})
        return st

    # -- 读 --------------------------------------------------------------
    def view(self, state: str, action: str) -> tuple[float, int, str] | None:
        """更具体的经验优先；**细的样本不够 → 退到粗的（只许细→粗）**。

        返回 `(均益, 样本数, 用的是哪一级)`。

        ★★ 为什么要回退（S11 整合时暴露的真张力）：
            情境一复合（档位 × 天气 × 词 × 自己现在的样子），
            单个情境见过几拍？样本稀到根本凝不出规则。
            可它**不是没经验** —— 经验在更粗的那一层里躺着。
            回退就是“**在见过的近亲里找路**”。
        """
        for i, key in enumerate(ladder(state)):
            if self.condition_blind and key != ALWAYS:
                continue
            st = self._live.get((key, action))
            if not st or st["n"] == 0:
                continue
            # 最细的那一级要求样本够；退下去的层只要借得到就行
            if i == 0 and st["n"] < self.min_samples:
                continue
            mean = st["net"] / st["n"]
            return mean * (self.coarse_decay ** i), st["n"], key
        return None

    def live_of(self, action: str) -> dict[str, dict]:
        """某个动作在各情境下的活跃个案（不含 unconditional 键）。"""
        return {s: st for (s, a), st in self._live.items()
                if a == action and s != ALWAYS and st["n"] > 0}

    def live_keys(self) -> list[tuple[str, str]]:
        return list(self._live.keys())

    def live_items(self) -> list[tuple[tuple[str, str], dict]]:
        return list(self._live.items())

    def means_of(self, action: str) -> dict[str, float]:
        return {s: st["net"] / st["n"] for s, st in self.live_of(action).items()}

    # -- 观测 ------------------------------------------------------------
    @property
    def live_count(self) -> int:
        return len(self._live)

    @property
    def archived_count(self) -> int:
        return len(self._archived)

    # -- 消化 ------------------------------------------------------------
    def archived_items(self) -> list[dict]:
        return list(self._archived)

    def replace_archive(self, rows: list[dict], dropped: int) -> None:
        """消化：用压缩过的归档替掉原件。

        ★★ 这是全文件**唯一**破例的写入 —— 但破的是"归档"，不是"账本"：

            账本（活跃个案 + 元经验结论）仍然只追加；
            `_archived` 是**消化的原料**，不是决策依据（决策从不读它）。

        所以消化**结构上不可能改变行为** —— 它只丢"已经被结论取代的原件"。
        """
        self._archived = list(rows)
        self.digested += dropped

    def snapshot(self) -> dict:
        out = {}
        for (state, action), st in sorted(self._live.items()):
            tag = "（无条件）" if state == ALWAYS else "★条件化"
            out[f"{state}/{action}"] = {
                "n": st["n"], "mean": round(st["net"] / st["n"], 3), "tag": tag,
            }
        return out
