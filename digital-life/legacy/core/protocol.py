"""消息协议 —— 统一信封 + 类型定义。

设计要点（对应规格 §2）：
  1. 所有模块间通信共用同一个外层信封，payload 才是各自的内容
  2. trace_id 贯穿一条刺激的整条链路，是唯一可观测性的地基
  3. 嵌入向量不进信封，只传 vec:// 引用（规格 §2.2）
"""
from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass, field

PROTOCOL_VERSION = 1

# 合法发送方，用于自检
SENDERS = ("T0", "L0", "L1", "L2", "L3", "L4", "ARB", "LIFE", "WORLD",
           "ORG", "MIND")


class M:
    """消息类型常量。对应规格 §2.3 的消息类型表。"""

    PERCEPT = "percept"                    # L0 → 总线：感知结果
    REFLEX_PROBE = "reflex_probe"          # 仲裁 → L1：请求反射打分
    REFLEX_FIRE = "reflex_fire"            # L1 → 总线：反射触发
    REFLEX_REINFORCE = "reflex_reinforce"  # 任意 → L1：强化 / 消退
    MEMORY_WRITE = "memory_write"          # 任意 → L2：写入
    MEMORY_QUERY = "memory_query"          # 任意 → L2：检索
    MEMORY_RESULT = "memory_result"        # L2 → 请求方
    INTENT = "intent"                      # 仲裁 → L3：要表达什么
    EXPRESS = "express"                    # L3 → 总线：自然语言 / 动作
    DELIBERATE_REQ = "deliberate_req"      # 仲裁 → L4：请求深思
    DELIBERATE_RES = "deliberate_res"      # L4 → 仲裁
    DISTILL = "distill"                    # L4 → L1/L2/L3：蒸馏下沉
    REWARD = "reward"                      # 任意 → 总线：奖励信号
    DRIVE_ACTION = "drive_action"          # LIFE → 总线：驱力越界，请求行动
    SELF_STATE = "self_state"              # LIFE → 总线：自我状态回流
    GATE_REJECT = "gate_reject"            # ARB → 总线：对话门控拦截
    HEARTBEAT = "heartbeat"                # 各层心跳
    # ---- §16 主动求助与工具使用 ----
    GAP = "gap"                            # MIND → 总线：检测到能力缺口
    TOOL_CALL = "tool_call"                # MIND → ORG：调用工具
    TOOL_RESULT = "tool_result"            # ORG → MIND：工具返回
    TOOL_ABSENT = "tool_absent"            # ORG → 总线：器官不可用（拔掉测试）
    HELP_ASK = "help_ask"                  # MIND → 总线：转向人求助
    EFFICACY = "efficacy"                  # MIND → 总线：能力自评表更新
    # ---- §17 自主性：目标的发生与推进 ----
    GOAL_BORN = "goal_born"                # MIND → 总线：内生目标诞生（没人要求它）
    GOAL_ADVANCE = "goal_advance"          # MIND → 总线：自主推进了一步
    GOAL_BLOCKED = "goal_blocked"          # MIND → 总线：目标卡住（器官缺失）
    GOAL_DONE = "goal_done"                # MIND → 总线：没人提醒，它自己办完了
    RECALL = "recall"                      # MIND → 总线：挂起的目标主动重提
    # ---- §18 待核实候选的验证 ----
    PENDING_ADD = "pending_add"            # MIND → 总线：产生一条"不确定的信念"
    VERIFY_ASK = "verify_ask"              # MIND → 总线：主动开口求核实
    VERIFY_RESULT = "verify_result"        # 总线 → MIND：核实结果（确认/否定）
    PENDING_EXPIRE = "pending_expire"      # MIND → 总线：没人关心的不确定，淡掉
    TAINT_BLOCK = "taint_block"            # MIND → 总线：⚠️ 拦下"拿未核实值当前提"
    # ---- §19 诚实性：不知道就说不知道 ----
    ABSTAIN = "abstain"                    # MIND → 总线：★ 明确说"我不知道"
    EXACT_FIRST = "exact_first"            # MIND → 总线：本来要猜，因为有家伙而没猜
    PREMISE_SETTLED = "premise_settled"    # MIND → 总线：被拦下后顺手坐实了前提


def _uid() -> str:
    return uuid.uuid4().hex[:12]


@dataclass
class Msg:
    type: str
    frm: str
    to: str = "BUS"
    payload: dict = field(default_factory=dict)
    meta: dict = field(default_factory=dict)
    trace_id: str = ""
    msg_id: str = field(default_factory=_uid)
    ts: float = field(default_factory=time.time)
    v: int = PROTOCOL_VERSION

    def new_trace(self) -> "Msg":
        """开一条新的认知链路。外部刺激进入系统时调用。"""
        self.trace_id = _uid()
        return self

    def child(self, type_: str, frm: str, payload: dict | None = None,
              to: str = "BUS") -> "Msg":
        """派生一条同 trace 的消息 —— 整条链路可回放。"""
        return Msg(type=type_, frm=frm, to=to,
                   payload=payload or {}, trace_id=self.trace_id)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["from"] = d.pop("frm")
        return d

    def to_json(self) -> str:
        import json
        return json.dumps(self.to_dict(), ensure_ascii=False)


def validate(m: Msg) -> None:
    """最简自检：发送方合法、trace 非空。"""
    if m.frm not in SENDERS:
        raise ValueError(f"非法发送方: {m.frm}")
    if not m.trace_id:
        raise ValueError(f"消息缺少 trace_id: {m.type}")
