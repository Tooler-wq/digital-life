# -*- coding: utf-8 -*-
"""P0 能力边界感 的冒烟测试：验证缺手时不会被嘴顶上硬编。

结果写进 store/_p0_test_result.txt（UTF-8），避免控制台编码问题。
"""
import io
import sys

sys.path.insert(0, ".")

from layers.l0_perception import encode
from layers.l1_reflex import ReflexArc
from layers.l2_memory import EpisodicMemory, SemanticMemory
from mind.efficacy import EfficacyLedger
from mind.loop import AnswerEngine
from mind.think import ThinkingEngine
from mind.workspace import Workspace
from organs.toolbox import Toolbox

out = []


def log(s=""):
    out.append(s)


def fake_llm(q):
    """模拟嘴：不管问什么都像模像样给一个说法（这正是 P0 要拦的）。"""
    return {"ok": True, "text": "看过了，有什么问题吗？", "ms": 800, "model": "fake"}


def build(with_llm):
    reflex = ReflexArc()
    efficacy = EfficacyLedger()
    memory = EpisodicMemory()
    semantic = SemanticMemory()
    ws = Workspace()
    tb = Toolbox({})
    engine = AnswerEngine(reflex, efficacy, tb)
    thinker = ThinkingEngine(ws, reflex, efficacy, answer_engine=engine,
                             semantic=semantic, episodic=memory,
                             llm=(fake_llm if with_llm else None))
    return thinker


# 场景：问「跑一下 demo_think.py 看看过不过」—— 这活要动手，身体没手。
Q = "跑一下 demo_think.py 看看过不过"

log("=" * 60)
log("P0 冒烟测试：缺手时嘴会不会顶上硬编")
log("=" * 60)

for label, with_llm in [("拔嘴（no llm）", False), ("装嘴（with llm）", True)]:
    thinker = build(with_llm)
    thinker.propose("q1", "泛泛交谈", kind="external", text=Q, salience=0.75)
    th = thinker.think(now=0.0)
    log(f"\n[{label}] 问：「{Q}」")
    log(f"  route      = {th.route}")
    log(f"  via        = {th.via}")
    log(f"  answer     = {th.answer!r}")
    log(f"  uncertainty= {th.uncertainty}")
    steps_desc = " / ".join(
        f"{s.generator}:{s.verdict}({s.score})" for s in th.steps)
    log(f"  steps      = {steps_desc}")
    log(f"  open_exits = {thinker.open_exits}")
    log(f"  rejected   = {thinker.rejected}")

log("\n" + "=" * 60)
log("结论：装嘴时 route 应为 'open'（未决离场，不被嘴顶上），")
log("      拔嘴时 route 也应为 'open'。两列都应看到 verdict=reject 且理由含「没有手干」。")
log("=" * 60)

with open("store/_p0_test_result.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))

print("DONE")
