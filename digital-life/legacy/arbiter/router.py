"""认知仲裁器 —— 门控前置 + 三档分流。（规格 §3 + §8.7）

      percept 到达
        ├─ 门控不放行 → 只写记忆，不进仲裁（不发话）   ← §8.7 新增
        └─ 放行 → 打 need 分 → 三档分流

    need = w1·novelty + w2·(1−confidence) + w3·conflict
           + w4·goal_relevance + w_pain·pain − w5·reflex_strength

阈值即人格：θ 越低越冲动，越高越"想太多"。
"""
from __future__ import annotations


class Arbiter:
    def __init__(self,
                 w_novelty: float = 0.35,
                 w_uncertain: float = 0.25,
                 w_conflict: float = 0.25,
                 w_goal: float = 0.20,
                 w_pain: float = 1.20,
                 w_reflex: float = 0.80,
                 theta_reflex: float = 0.75,
                 theta_need: float = 0.55):
        self.w_novelty = w_novelty
        self.w_uncertain = w_uncertain
        self.w_conflict = w_conflict
        self.w_goal = w_goal
        self.w_pain = w_pain
        self.w_reflex = w_reflex
        self.theta_reflex = theta_reflex
        self.theta_need = theta_need

        self.routes = {"L1": 0, "L3": 0, "L4": 0, "GATE": 0}
        self.history: list[dict] = []

    # ---------------- §8.7 前置门控 ----------------
    @staticmethod
    def gate(percept: dict, dialogue_open: bool) -> tuple[bool, str]:
        """三种情况一律不开口（规格 §8.3）。"""
        spk = percept.get("speaker", "owner")
        if spk == "ambient":
            return False, "环境噪音，非语音"
        if spk == "other" and not dialogue_open:
            return False, "声纹非主人，只写记忆"
        return True, ""

    # ---------------- §3.1 打分 ----------------
    def need_score(self, percept: dict, reflex_score: float,
                   pain: float = 0.0, conflict: float = 0.25,
                   goal_relevance: float = 0.0,
                   confidence: float | None = None) -> float:
        nov = percept.get("novelty", 0.0)
        conf = reflex_score if confidence is None else confidence
        return round(
            self.w_novelty * nov
            + self.w_uncertain * (1.0 - conf)
            + self.w_conflict * conflict
            + self.w_goal * goal_relevance
            + self.w_pain * pain
            - self.w_reflex * reflex_score,
            3,
        )

    # ---------------- §3.2 三档分流 ----------------
    def route(self, percept: dict, reflex: dict, pain: float = 0.0,
              conflict: float = 0.25, goal_relevance: float = 0.0,
              theta_reflex: float | None = None) -> dict:
        theta = self.theta_reflex if theta_reflex is None else theta_reflex
        rscore = reflex.get("score", 0.0)

        if rscore >= theta:
            self.routes["L1"] += 1
            return {"route": "L1", "reason": f"reflex {rscore:.2f} ≥ θ {theta:.2f}",
                    "reflex": reflex, "need": None}

        need = self.need_score(percept, rscore, pain, conflict, goal_relevance)
        if need < self.theta_need:
            self.routes["L3"] += 1
            return {"route": "L3", "reason": f"need {need:.2f} < {self.theta_need}",
                    "reflex": reflex, "need": need}

        self.routes["L4"] += 1
        return {"route": "L4", "reason": f"need {need:.2f} ≥ {self.theta_need}",
                "reflex": reflex, "need": need}

    def note_gate(self) -> None:
        self.routes["GATE"] += 1

    # ---------------- 观测 ----------------
    def stats(self) -> dict:
        total = sum(self.routes.values()) or 1
        return {
            "routes": dict(self.routes),
            "L4_ratio": round(self.routes["L4"] / total, 4),
        }
