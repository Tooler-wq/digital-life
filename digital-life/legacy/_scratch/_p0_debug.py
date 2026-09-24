# -*- coding: utf-8 -*-
"""调试：AnswerEngine.answer 对「帮我看看 mind/loop.py 第 250 行」到底返回什么。"""
import sys
sys.path.insert(0, ".")

from layers.l0_perception import encode
from layers.l1_reflex import ReflexArc
from layers.l2_memory import EpisodicMemory, SemanticMemory
from mind.efficacy import EfficacyLedger
from mind.loop import AnswerEngine
from mind import classify, action
from organs.toolbox import Tool, Toolbox

out = []
def log(s=""): out.append(s)

def make_fake_llm_tool():
    def fn(args):
        q = str(args.get("query", "")).strip()
        return {"ok": True, "value": "看过了", "shown": "llm说：看过了，有什么问题吗？"}
    return Tool(name="llm", capability="给个说法", triggers=("泛泛交谈", "纪年事件"),
                cost_ms=800, fn=fn, exact=False)

reflex = ReflexArc()
efficacy = EfficacyLedger()
tb = Toolbox({"光合作用": "植物把光能变成化学能的过程"})
tb.register(make_fake_llm_tool())
engine = AnswerEngine(reflex, efficacy, tb)

for q in ["跑一下 demo_think.py 看看过不过",
          "帮我看看 mind/loop.py 第 250 行写了什么",
          "光合作用是什么"]:
    log(f"\n问「{q}」")
    log(f"  signature = {classify.signature(q)!r}")
    log(f"  needs_world_action = {action.needs_world_action(q)}")
    log(f"  has_hand = {tb.has_hand()}")
    res = engine.answer(q, encode(q), now=0.0)
    log(f"  answer.route = {res.route}")
    log(f"  answer.abstained = {res.abstained}")
    log(f"  answer.answer = {res.answer!r}")
    log(f"  answer.reason = {res.reason!r}")
    log(f"  answer.via = {res.via!r}")

with open("store/_p0_debug.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("DONE")
