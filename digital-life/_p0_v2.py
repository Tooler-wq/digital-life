# -*- coding: utf-8 -*-
"""P0 能力边界感 —— 真实装配下的冒烟 + 回归测试。

关键：模拟 run_live.Life 的真实装配 —— llm 同时注册进 toolbox（做器官）
和 thinker 插槽（第 4 档）。这样才测得出「缺手时嘴会不会顶上硬编」。

结果写 store/_p0_v2_result.txt。
"""
import sys
sys.path.insert(0, ".")

from layers.l0_perception import encode
from layers.l1_reflex import ReflexArc
from layers.l2_memory import EpisodicMemory, SemanticMemory
from mind.efficacy import EfficacyLedger
from mind.loop import AnswerEngine
from mind.think import ThinkingEngine
from mind.workspace import Workspace
from organs.toolbox import Tool, Toolbox

out = []


def log(s=""):
    out.append(s)


def make_fake_llm_tool():
    """模拟 make_llm_tool：trigger 含「泛泛交谈」（和真实一致）。"""
    def fn(args):
        q = str(args.get("query", "")).strip()
        return {"ok": True, "value": "看过了，有什么问题吗？",
                "shown": f"llm说：看过了，有什么问题吗？"}
    return Tool(name="llm", capability="本机真模型给个说法",
                triggers=("泛泛交谈", "纪年事件"), cost_ms=800, fn=fn,
                exact=False)


def build(with_llm):
    reflex = ReflexArc()
    efficacy = EfficacyLedger()
    memory = EpisodicMemory()
    semantic = SemanticMemory()
    ws = Workspace()
    tb = Toolbox({"光合作用": "植物把光能变成化学能的过程"})
    if with_llm:
        tb.register(make_fake_llm_tool())   # 真实装配：llm 进 toolbox
    engine = AnswerEngine(reflex, efficacy, tb)
    llm_slot = None
    if with_llm:
        def llm_slot(q):
            return {"ok": True, "text": "看过了，有什么问题吗？", "ms": 800,
                    "model": "fake"}
    thinker = ThinkingEngine(ws, reflex, efficacy, answer_engine=engine,
                             semantic=semantic, episodic=memory, llm=llm_slot)
    return thinker


log("=" * 64)
log("P0 v2：真实装配（llm 两处注册）下的能力边界感")
log("=" * 64)
log(f"身体 has_hand = {Toolbox({'光合作用': 'x'}).has_hand()}（应为 False，没手）")

cases = [
    ("跑一下 demo_think.py 看看过不过", True),   # 缺手：跑命令
    ("帮我看看 mind/loop.py 第 250 行写了什么", True),  # 缺手：读文件
    ("光合作用是什么", False),                    # 正常：查表
    ("546 乘以 852 等于多少", False),             # 正常：计算
]

for q, expect_no_hand in cases:
    for label, with_llm in [("拔嘴", False), ("装嘴", True)]:
        thinker = build(with_llm)
        thinker.propose("q1", "泛泛交谈", kind="external", text=q, salience=0.75)
        th = thinker.think(now=0.0)
        steps_desc = " / ".join(f"{s.generator}:{s.verdict}" for s in th.steps)
        log(f"\n[{label}] 问「{q}」")
        log(f"    route={th.route} via={th.via} unc={th.uncertainty}")
        log(f"    answer={th.answer!r}")
        log(f"    steps={steps_desc}")

with open("store/_p0_v2_result.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("DONE")
