# -*- coding: utf-8 -*-
"""P0 回归补充：正常问题装嘴时是否照常走通（不能把嘴一棒子打死）。"""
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
    return {"ok": True, "text": f"（嘴说）{q} 的答案是这样的……", "ms": 800, "model": "fake"}


def build(with_llm):
    reflex = ReflexArc()
    efficacy = EfficacyLedger()
    memory = EpisodicMemory()
    semantic = SemanticMemory()
    ws = Workspace()
    tb = Toolbox({"光合作用": "植物把光能变成化学能的过程"})
    engine = AnswerEngine(reflex, efficacy, tb)
    return ThinkingEngine(ws, reflex, efficacy, answer_engine=engine,
                          semantic=semantic, episodic=memory,
                          llm=(fake_llm if with_llm else None))


# 正常问题：事实查询「光合作用是什么」（有 lookup 器官，不缺手）
log("=" * 60)
log("回归测试：正常问题不能因为 P0 被误伤")
log("=" * 60)

for q in ["光合作用是什么", "546 乘以 852 等于多少", "今天天气如何"]:
    thinker = build(with_llm=True)
    thinker.propose("q1", "泛泛交谈", kind="external", text=q, salience=0.75)
    th = thinker.think(now=0.0)
    log(f"\n问：「{q}」")
    log(f"  route={th.route}  via={th.via}  answer={th.answer!r}  unc={th.uncertainty}")
    steps_desc = " / ".join(f"{s.generator}:{s.verdict}" for s in th.steps)
    log(f"  steps={steps_desc}")

with open("store/_p0_regress_result.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("DONE")
