"""意图持续性 —— 跨时间的"惦记"。（规格 §9.4 / §17）

当前是 tick 驱动的系统，每个 tick 独立处理。
真正的生命会有跨时间的目标：中断的事会在几小时后自己想起来。

═══════════════════════════════════════════════════════════════════
  §17 加进来的三样东西（自主性的地基）
═══════════════════════════════════════════════════════════════════

  1. origin —— 目标从哪来的。这一栏决定了系统是不是"活的"：

       external    别人给的           "帮我算一下这个"       ← 应答机也能做
       derived     经历里派生的       "他刚才否定了我，我得核实" ← 有记忆就会做
       endogenous  驱力/好奇长出来的 "我想知道这是什么"      ← 只有活物会做

     只有第三类完全没有外部触发。程序里这一类恒为 0。

  2. query —— 目标要问的那个具体问题。
     目标不能只有一句"我想搞清楚 X"，它必须能落到一个**可执行的动作**上。
     没有这一栏，"惦记"永远只是一个字符串，不会变成行为。

  3. blocked —— 卡住 ≠ 放弃。这是最容易做错的一栏：

       ✗ 程序的做法：失败了就把目标删掉 / 标记为 error
       ✓ 活物的做法：挂起，urgency **加速上升**，直到被解决

     "我会一直惦记着这件事"不是修辞，是这里的 urgency_rate × 1.6。
═══════════════════════════════════════════════════════════════════
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

BLOCKED_BOOST = 1.6      # 卡住时 urgency 的加速倍率 —— "越没解决越惦记"


@dataclass
class Goal:
    intent: str
    goal_id: str
    state: str = "open"          # open / done / abandoned
    created: float = field(default_factory=time.time)
    last_touched: float = field(default_factory=time.time)
    urgency: float = 0.3
    urgency_rate: float = 0.005  # 每秒上升量

    # ---- §17 新增 ----
    origin: str = "external"     # external / derived / endogenous
    query: str = ""              # 推进时要问的那个具体问题（可执行）
    source: str = ""             # 它是从哪条记忆里长出来的
    progress: float = 0.0        # 0..1
    attempts: int = 0            # 已推进次数
    fails: int = 0               # 工具都试过但没解决的次数
    blocked: bool = False        # 卡住（器官缺失/全失败）
    blocked_reason: str = ""
    # ⚠️ 卡住时的"器官纪元"。整个 §17/§18 的重试规则就靠这一个数：
    #    纪元没变 → 条件没变 → 重试也是白撞，不做无用功
    #    纪元变了 → 有了新手段 → 旧账值得重开
    # 见 organs/toolbox.py 里 epoch 的注释。
    blocked_epoch: int = -1
    # ---- "提完松一口气"（§17.4 惦记的出口要有回压）----
    # recalls: 对人开口提过几次（没人接也算）。提了 MAX_RECALLS 次还没结果，
    # 它就该学"这件事现在提也没用"，等器官纪元变了再开口。
    # last_recalled 用**生命时钟**（模拟时间），由调用方传入 —— 别混 wall time。
    recalls: int = 0
    last_recalled: float = -1e9
    resolution: str = ""         # 最终拿到的东西
    completed_at: float | None = None

    def is_open(self) -> bool:
        return self.state == "open"

    def age(self) -> float:
        return time.time() - self.created

    def __str__(self) -> str:
        tag = {"external": "外给", "derived": "派生",
               "endogenous": "内生"}.get(self.origin, self.origin)
        mark = "⏸" if self.blocked else ("✓" if self.state == "done" else "·")
        return (f"{mark} {self.goal_id} [{tag}] urg={self.urgency:.2f} "
                f"{self.intent}")


class GoalStore:
    def __init__(self):
        self.goals: dict[str, Goal] = {}
        self._n = 0
        self.born: dict[str, str] = {}    # intent → goal_id，防止重复诞生

    # ---------- 诞生 ----------
    def add(self, intent: str, urgency: float = 0.3, rate: float = 0.005,
            origin: str = "external", query: str = "",
            source: str = "") -> Goal:
        self._n += 1
        g = Goal(intent=intent, goal_id=f"g_{self._n:04d}", urgency=urgency,
                 urgency_rate=rate, origin=origin, query=query, source=source)
        self.goals[g.goal_id] = g
        self.born[intent] = g.goal_id
        return g

    def known(self, intent: str) -> bool:
        """这个念头是不是已经长出来过了 —— 防止同一件事反复生成目标。"""
        return intent in self.born

    # ---------- 演化 ----------
    def step(self, dt: float = 0.1) -> None:
        for g in self.goals.values():
            if g.is_open():
                rate = g.urgency_rate * (BLOCKED_BOOST if g.blocked else 1.0)
                g.urgency = min(1.0, g.urgency + rate * dt)

    # ---------- 查询 ----------
    def open_goals(self) -> list[Goal]:
        return [g for g in self.goals.values() if g.is_open()]

    def blocked_goals(self) -> list[Goal]:
        """挂起的那些 —— 它们不会消失，只会越来越急。"""
        return [g for g in self.goals.values() if g.is_open() and g.blocked]

    def surface(self, threshold: float = 0.70) -> Goal | None:
        """空闲时浮上意识的那个目标 —— 这就是"想起来了"。"""
        candidates = [g for g in self.open_goals() if g.urgency >= threshold]
        if not candidates:
            return None
        return max(candidates, key=lambda g: g.urgency)

    def get(self, goal_id: str) -> Goal | None:
        return self.goals.get(goal_id)

    # ---------- 状态迁移 ----------
    def advance(self, goal_id: str, progress: float = 0.34,
                note: str = "") -> Goal | None:
        g = self.goals.get(goal_id)
        if not g:
            return None
        g.progress = min(1.0, g.progress + progress)
        g.last_touched = time.time()
        if note:
            g.blocked_reason = ""
        return g

    def block(self, goal_id: str, reason: str) -> Goal | None:
        """卡住 —— 挂起，**不是**放弃。urgency 从这里开始加速上升。"""
        g = self.goals.get(goal_id)
        if not g:
            return None
        g.blocked = True
        g.blocked_reason = reason
        g.last_touched = time.time()
        return g

    def unblock(self, goal_id: str) -> Goal | None:
        g = self.goals.get(goal_id)
        if g:
            g.blocked = False
            g.blocked_reason = ""
        return g

    def defer(self, goal_id: str, urgency: float = 0.35,
              reason: str = "自己查不到，得问人") -> Goal | None:
        """自己搞不定 → 降级为"得问人"。

        ⚠️ 注意这不是放弃，是把出口换成另一个：
            能自己查的     → 工具（§16）
            查不到的       → 人（§16.4 的最后一格）

        目标仍然活着、仍然记着，只是不再做无用的尝试。
        urgency 降到低位，但仍然会随时间涨回来 —— 迟早还会浮上来。
        """
        g = self.goals.get(goal_id)
        if not g:
            return None
        g.blocked = True
        g.blocked_reason = reason
        g.urgency = urgency
        g.last_touched = time.time()
        return g

    def quiet(self, goal_id: str, urgency: float = 0.30) -> Goal | None:
        """把一件事放下 —— 不是失败，是"搁着"。

        §18 用到：一条待核实的候选被淡忘时，那件**事本身也该松一松**。

        为什么必须连带放下？因为一直惦记着的原因，正是"我有个说法没验证"。
        说法自己淡掉了，惦记却没有跟着松，就会立刻重猜一遍 ——
        猜出同样的东西、再淡忘、再重猜，一个不产生任何信息的循环。

        ⚠️ 这和 §17 的"卡住 ≠ 放弃"不冲突，两者是不同的东西：
            卡住   → 我有明确的缺口、就是缺手段   → urgency **加速上升**，一直惦记
            搁着   → 我连"我有个说法"这件事都淡了 → urgency **回落**，等它自然涨回来

        urgency 还是会给它涨回来的机会（rate 不变），只是不再原地打转。
        """
        g = self.goals.get(goal_id)
        if not g:
            return None
        g.urgency = urgency
        g.blocked_reason = "想过一次了，先搁着"
        g.last_touched = time.time()
        return g

    def complete(self, goal_id: str, resolution: str = "") -> Goal | None:
        g = self.goals.get(goal_id)
        if g:
            g.state = "done"
            g.progress = 1.0
            g.blocked = False
            g.resolution = resolution
            g.completed_at = time.time()
            g.last_touched = time.time()
        return g

    # ---------- 观测 ----------
    def stats(self) -> dict:
        done = [g for g in self.goals.values() if g.state == "done"]
        by_origin: dict[str, int] = {}
        for g in self.goals.values():
            by_origin[g.origin] = by_origin.get(g.origin, 0) + 1
        return {
            "open": len(self.open_goals()),
            "blocked": len(self.blocked_goals()),
            "done": len(done),
            "by_origin": by_origin,
            "top": max((round(g.urgency, 3) for g in self.open_goals()),
                       default=0.0),
        }

    def dump(self) -> list[str]:
        return [str(g) for g in sorted(self.goals.values(),
                                       key=lambda g: -g.urgency)]
