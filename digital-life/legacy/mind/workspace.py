"""工作记忆 —— 注意力的物理载体。（规格 §14.2 阶段 1；本章 §24）

一句话：**同一时刻只有少数几件事能被考虑。**

它不是仓库（那是 L2 情景记忆的事），是一个**有硬顶的候客厅**：
    · 进来的东西要过 `offer()` —— 满了就挤掉一个**在场分最低**的
    · 被考虑的顺序由 `select()` 定 —— 按「在场分」选焦点
    · 自评否决不删账，只走 `backprop()` 降权 —— 它还会浮起来

═══════════════════════════════════════════════════════════════════
  §24 的两条边界（本章的骨头，违反任何一条整章作废）
═══════════════════════════════════════════════════════════════════

**边界一：自评的三个问题写死，不许学。**
    自我评估只许问三件事（§14.3 的落点）：
        ① 能否缓解当前主导驱力？
        ② 与记忆是否冲突？
        ③ 与目标是否一致？
    打分权重写死。**不许从"提交后的结果"学回来。**
    反例：若"接受线"可学 → 否决自己 = 痛，接受 = 不痛 → 它学会"全通过"
    → `self_correct_rate` 恒 0，元认知变成自我服务。
    同源先例：§16.2「自评表只记我自己答的结果」、§22「锚只认外部」
    —— **裁决者的标准，不许由被裁决者的利益塑造。**

**边界二：回溯只降权、不销账；预算用完带着未决离场。**
    自评否决 → 焦点降权（`backprop`）→ 换下一个焦点。
    `max_steps` 用完 → **带着未决离场**（焦点留在工作记忆里，
    下一拍还能浮起），绝不硬交一个没过自评的候选。
    反例 A：否决即删 → 下一拍其他信号没变，又选中同一个焦点 → 死循环。
    反例 B：预算用完硬交 → 思维引擎变成"更贵的胡说"，
    §19 的全部成果（猜是最后手段）被从后面绕过。

**两条边界互相咬合**：没有边界一，边界二的循环只是延迟器
（反正候选最后都会交出去，"想"只是走个过场）；有了写死的自评，
"带着未决离场"才是诚实的「没想出来」，而不是「没想」。
同 §23：两条不是并列的，一条是被另一条逼出来的。

**不进循环的东西**：反射直出（公理 1 —— 反射不经语言，<10 ms）。
反思循环只管「需要想」的事；反射命中即出，本章不碰它。
"""
from __future__ import annotations

from dataclasses import dataclass, field

# ── 容量与打分（全部写死 —— 边界一的一部分）─────────────────────

CAPACITY = 4          # 规格建议 3–7；取 4：挤得出的痛苦要在 demo 里看得见
BACKPROP = 0.55       # 自评否决一次，焦点在场分乘这个系数（降权，不是清零）
RECENT_BIAS = 0.10    # 新入场的焦点有一点加分（新发生的事更值得想）
STALE_DROP = 0.985    # 每 tick 在场分自然衰减 —— 想不动的念头自己淡出去
FLOOR = 0.05          # 跌破这条线的工作记忆条目自然淡出（遗忘进 L2，不是销账）


@dataclass
class Focus:
    """工作记忆里的一件「正在想的事」。

    key      稳定标识（同一件事重复发生不重复占座）
    sig      任务签名（§23 分类）—— 选生成器、查经验都靠它
    kind     external（别人问的）/ goal（目标推进）/ idle（自己翻出来的）
    text     原话 / 目标描述
    term     目标的关键词（goal 类才有）
    salience 入场时的「值得想」分：驱力 × urgency × 新颖度（§14.2 阶段 2）
    present  在场分 —— select 打分用，backprop 降的就是它
    """
    key: str
    sig: str
    kind: str
    text: str = ""
    term: str = ""
    salience: float = 0.5
    present: float = 0.5
    origin: str = ""                       # 谁放进来的（engine / agency / 内生）
    meta: dict = field(default_factory=dict)

    def score(self) -> float:
        """select 用的在场分。present 是主体，新发生有一点偏置。"""
        return self.present + (RECENT_BIAS if self.meta.get("fresh") else 0.0)


class Workspace:
    """容量硬顶的焦点集合。

    ⚠️ 它**不是** L2 情景记忆：
        · L2 记「发生过什么」（无限接近仓库，忘得慢）
        · 这里只放「此刻值得想的几件事」（4 个座，忘得快 —— STALE_DROP）
    把工作记忆做大是最容易犯的错 —— 容量一大，
    "注意力"这个词就失去了物理载体：什么都在想 = 什么都不在想。
    """

    def __init__(self, capacity: int = CAPACITY):
        self.capacity = capacity
        self._items: dict[str, Focus] = {}   # key -> Focus（稳定键，不重复占座）
        # ---- 观测（只读采样器从 stats() 拿，无 setter）----
        self.admitted = 0        # 入场次数
        self.evicted = 0         # 被挤出去的次数（满了挤一个）
        self.backtracked = 0     # 自评否决后降权的次数（§24 边界二）
        self.stale_out = 0       # 想不动自然淡出的次数（不是销账，是遗忘）
        self.consumed = 0        # 提交后销账的次数（唯一体面的离场方式）
        self._fresh_keys: set[str] = set()

    # ── 入场：满了挤一个在场分最低的 ─────────────────────────────
    def offer(self, focus: Focus) -> Focus | None:
        """让一件事情进入「正在想」的集合。

        返回被挤掉的那个（满员时），没挤人就返回 None。
        同一件事重复发生 → 刷新它的在场分并标记 fresh，不占新座。
        """
        if focus.key in self._items:
            old = self._items[focus.key]
            old.present = max(old.present, focus.salience)
            old.meta["fresh"] = True
            self._fresh_keys.add(focus.key)
            return None

        victim = None
        if len(self._items) >= self.capacity:
            # 挤掉在场分最低的（不是最早的 —— 「最无聊的」先走，
            # 「最惦记的」留得住，这才是注意力的样子）
            victim = min(self._items.values(), key=lambda f: f.score())
            if victim.score() >= focus.salience + RECENT_BIAS:
                # 新来的还没有走掉的资格：它连在场分最低的都挤不动。
                # 挤不动本身就是信息 —— 记一笔，不硬塞。
                self.evicted += 0        # 明确的 0：不是没数，是没挤
                return None
            del self._items[victim.key]
            self.evicted += 1

        focus.present = focus.salience
        focus.meta["fresh"] = True
        self._items[focus.key] = focus
        self.admitted += 1
        self._fresh_keys.add(focus.key)
        return victim

    # ── 选焦点：在场分最高的那个 ─────────────────────────────────
    def select(self) -> Focus | None:
        if not self._items:
            return None
        best = max(self._items.values(), key=lambda f: f.score())
        best.meta.pop("fresh", None)          # 「新」只加一次分
        self._fresh_keys.discard(best.key)
        return best

    def peek(self, key: str) -> Focus | None:
        return self._items.get(key)

    def all(self) -> list[Focus]:
        return list(self._items.values())

    def __len__(self) -> int:
        return len(self._items)

    # ── 回溯：只降权，不销账（§24 边界二）────────────────────────
    def backprop(self, key: str, factor: float = BACKPROP) -> None:
        """自评否决 → 这个焦点下次被选中的可能性变小。

        ⚠️ 只降权，**不删除**：
            · 删了 → 下一拍信号没变又选中它 → 死循环
            · 删了 → 「惦记」失去物理载体（§17 的 blocked 语义就没了）
        降权后它可能低到被 STALE_DROP 淡出 —— 那是遗忘，走 L2 的路。
        """
        f = self._items.get(key)
        if f is not None:
            f.present *= factor
            self.backtracked += 1

    # ── 提交：唯一能销账的出口（§24 边界二的另一半）──────────────
    #
    #    提交销账，否决销不了账。
    #    只有「这件事有了着落」才能把它从「正在想」里拿掉；
    #    被否决的、没想完的都留着 —— 否则「惦记」就断了，
    #    而且已提交的事会被反复选中、反复提交（实测踩过：同一件事
    #    在两次 think 里各提交一次，第二次连问题都没换）。
    def consume(self, key: str) -> bool:
        if key in self._items:
            del self._items[key]
            self.consumed += 1
            return True
        return False

    # ── 每 tick：自然衰减 ────────────────────────────────────────
    def step(self) -> None:
        dead = []
        for k, f in self._items.items():
            f.present *= STALE_DROP
            if f.present < FLOOR:
                dead.append(k)
        for k in dead:
            del self._items[k]
            self.stale_out += 1

    # ── 拔掉测试（§15.2）：拔掉工作记忆 → 退化成"来一件想一件" ──
    #
    # 拔掉后 offer() 永不挤人、select() 只看最后来的那件 —— 内核照样动，
    # 只是没了注意力：同时惦记所有事 = 一件事都想不深。
    # 这正是这个部件存在的意义：**不是让它聪明，是让它一次只想一件事。**
    def detach(self) -> None:
        self._detached = True
        self.capacity = 10 ** 9

    def attach(self) -> None:
        self._detached = False
        self.capacity = CAPACITY

    _detached: bool = False

    def stats(self) -> dict:
        return {
            "wm_size": len(self._items),
            "wm_capacity": self.capacity if not self._detached else 0,
            "wm_admitted": self.admitted,
            "wm_evicted": self.evicted,
            "wm_backtracked": self.backtracked,
            "wm_stale_out": self.stale_out,
            "wm_consumed": self.consumed,
            "wm_detached": 1 if self._detached else 0,
        }
