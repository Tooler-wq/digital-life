# -*- coding: utf-8 -*-
"""S89 信息收益旁路账 —— **只记录，不写回** `Experience`。

★ 为什么必须是旁路：
    把嗅后 N 拍的收益加回 `(state, "sniff")` 那一笔，会同时破坏三件事
    （审计 §3.2）：同一笔账记两次、时间错位、历史不可比。
    所以这里独立记，`Environment.take` / `Experience.record` 一个字不动。

★ 记什么：
    一次嗅 = 一条。成本、预算、嗅后窗口的实际净收益、`decision_gain`、
    归因依据（固定 `expected_based`，标明这是估计不是真值）。
    `counterfactual` 只在同 state 有足够未嗅样本时填，否则 None。

★ 不做什么：
    不判断"这次嗅值不值"，不改任何动作的权重。D 组怎么用它，由实验侧决定。
"""
from __future__ import annotations

import json
from pathlib import Path


class InfoLedger:
    """嗅的旁路账。一条记录 = 一次首次嗅 + 其后 `window` 拍。"""

    def __init__(self, window: int = 3, experience=None) -> None:
        self.window = window
        self.experience = experience      # 只读，用来填 counterfactual；可为 None
        self.rows: list[dict] = []
        self.open: dict | None = None
        self.wasted = 0                   # 重复嗅（白费一拍，代价 −2）

    # ------------------------------------------------------------------
    def observe(self, t: int, state: str, action: str, net: float,
                expected: float | None, env, pre_sniff: bool = False) -> None:
        """每拍调一次。`pre_sniff` 由调用方在 `take` 之前判定。"""
        # ① 新的一次首次嗅：先把上一个没结完的窗强制结算
        if pre_sniff:
            if self.open is not None:
                self._close(reason="interrupted")
            word = getattr(env, "word", "")
            self.open = {
                "t": t,
                "state": state,
                "word": word,
                "attr_after": getattr(env, "word_hidden", ""),
                "cost": 0.0,
                "budget_left": getattr(env, "sniff_budget", None),
                "expected_before": expected,
                "window_nets": [],
                "window_actions": [],
                "counterfactual": self._counterfactual(state),
            }
            return

        # ② 重复嗅：白费一拍，不新开窗
        if action == "sniff":
            self.wasted += 1
            if self.open is not None:
                self.open["cost"] -= 2.0
            return

        # ③ 窗口累积
        if self.open is None:
            return
        self.open["window_nets"].append(net)
        self.open["window_actions"].append(action)
        if len(self.open["window_nets"]) >= self.window:
            self._close()

    # ------------------------------------------------------------------
    def _counterfactual(self, state: str) -> dict | None:
        """同 state 下、未嗅时的账。只读 `Experience`，样本不足返回 None。"""
        if self.experience is None:
            return None
        try:
            v = self.experience.view(state, "grab")
        except Exception:
            return None
        if v is None or v[1] < 8:
            return None
        return {"action": "grab", "n": v[1], "mean": round(v[0], 4)}

    def _close(self, reason: str = "full") -> None:
        o = self.open
        self.open = None
        if o is None:
            return
        nets = o["window_nets"]
        o["n_window"] = len(nets)
        exp = o["expected_before"]
        if exp is None or not nets:
            o["decision_gain"] = None
            o["attribution"] = "insufficient"
        else:
            # 估计量：账本期望 vs 实际。**不是反事实真值**，只能当观察指标。
            o["decision_gain"] = round(sum(nets) - len(nets) * exp, 4)
            o["attribution"] = "expected_based"
        o["close_reason"] = reason
        self.rows.append(o)

    def flush(self) -> None:
        if self.open is not None:
            self._close(reason="end")

    # ------------------------------------------------------------------
    def dump(self, path: str | Path) -> None:
        """写 JSONL。`rows` 保持内存，便于脚本直接读。"""
        self.flush()
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", encoding="utf-8") as f:
            for r in self.rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    def summary(self) -> dict:
        self.flush()
        gains = [r["decision_gain"] for r in self.rows
                 if r.get("decision_gain") is not None]
        return {
            "sniffs": len(self.rows),
            "wasted": self.wasted,
            "gain_n": len(gains),
            "gain_mean": round(sum(gains) / len(gains), 4) if gains else None,
            "gain_pos_frac": (round(sum(1 for g in gains if g > 0) / len(gains), 3)
                              if gains else None),
        }