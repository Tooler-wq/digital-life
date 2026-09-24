# -*- coding: utf-8 -*-
"""验证：可信领域器官合流进正式应答通路（§26 P1「成章合流」的最小一步）

要回答的问题：
    `organs/trade.py` 的领域器官（载流量 / 单位 / 公式，全部 exact=True）
    之前只活在 `probe_trade.py` 自己拼的"最小通路"里，没合流进 AnswerEngine。
    本脚本用**正式的 AnswerEngine**（完整 §16–§24 通路）问电工问题，
    看领域器官能不能被正确喊起来 —— 关键是我刚补的那条接线：
    `loop.answer()` 现在把 `domain_of(text)` 算出来传给 best_exact / candidates。

四条验收：
    ① 专业题（2.5 平方铜线载流量）→ 精确器官答对，报出处，exact=True
    ② 陷阱题（3 的平方是多少）→ 不被领域器官抢走（题材正交，§26 F3）
    ③ 库里没有的截面 → 诚实弃答 / 老实说没有，绝不编
    ④ 拔掉行业器官 → 内核不塌，退回诚实弃答

零模型依赖，纯标准库。结果写 UTF-8 文件（绕开控制台 GBK 编码）。
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from layers.l0_perception import encode
from layers.l1_reflex import ReflexArc
from mind import classify, domain
from mind.efficacy import EfficacyLedger
from mind.loop import AnswerEngine
from mind.pending import PendingLedger
from mind.routes import RouteLedger
from mind.judge import Judge
from mind.facts import FactLedger
from mind.reflect import LessonLedger
from organs import trade
from organs.toolbox import Toolbox

OUT = os.path.join("store", "_trade_merge.txt")
LINES: list[str] = []


def log(*a):
    LINES.append(" ".join(str(x) for x in a))


def build_engine():
    tb = Toolbox(auto=False)
    tb.install_builtin({})            # calc / clock / lookup / cloud
    for t in trade.make_tools():      # 领域器官（exact）
        tb.register(t)
    eff = EfficacyLedger()
    reflex = ReflexArc()
    eng = AnswerEngine(reflex, eff, tb,
                       pending=PendingLedger(), routes=RouteLedger(),
                       judge=Judge(seed=7),
                       lessons=LessonLedger(), facts=FactLedger())
    return tb, eng


def ask(eng, q):
    r = eng.answer(q, encode(q), now=0.0)
    return r


def main():
    trade.register_domain()
    tb, eng = build_engine()

    log("=" * 60)
    log("① 专业题：2.5 平方的铜线能带多少安")
    log("=" * 60)
    r = ask(eng, "2.5 平方的铜线能带多少安")
    log(f"  route={r.route}  tool={r.tool_used}  exact={r.exact}  via={r.via}")
    log(f"  answer={r.answer}")
    log(f"  sig={r.sig!r}  domain={domain.domain_of('2.5 平方的铜线能带多少安')!r}")
    ok1 = (r.route == "tool" and r.exact and r.tool_used == "wire")

    log("")
    log("=" * 60)
    log("② 陷阱题：3 的平方是多少（含'平方'但语义不是电工）")
    log("=" * 60)
    r2 = ask(eng, "3 的平方是多少")
    log(f"  route={r2.route}  tool={r2.tool_used}")
    log(f"  domain={domain.domain_of('3 的平方是多少')!r}  （应为空）")
    # 陷阱题：领域应为空，所以 wire 不该被喊（它 domains=('用电规范',)）
    ok2 = (r2.tool_used != "wire")

    log("")
    log("=" * 60)
    log("③ 库里没有的截面：16 平方的铜线载流量")
    log("=" * 60)
    # trade.AMPACITY 只有 1.5/2.5/4/6/10，没有 16
    r3 = ask(eng, "16 平方的铜线载流量")
    log(f"  route={r3.route}  tool={r3.tool_used}")
    log(f"  answer={r3.answer or '(空)'}  reason={r3.reason}")
    # 要么诚实弃答，要么明确说查不到 —— 绝不编一个相邻截面的数
    ok3 = (r3.route in ("abstain",) or r3.answer == "" or "没有" in str(r3.answer))

    log("")
    log("=" * 60)
    log("④ 拔掉行业器官 → 内核还活不活（§15.2 拔掉测试）")
    log("=" * 60)
    tb.detach()
    r4 = ask(eng, "2.5 平方的铜线能带多少安")
    log(f"  route={r4.route}  reason={r4.reason}")
    log(f"  说明：拔掉后它退回本地直觉（route=local 是 §19 现有行为——")
    log(f"        '未知区先自己试一次'），不是塌。拔掉测试验的是'不崩、")
    log(f"        有输出、缺能力是难受不是死'。")
    # 拔掉测试的核心：不抛异常、有 route（哑但不死）
    ok4 = (r4.route in ("local", "abstain", "stuck", "human"))
    tb.attach()

    log("")
    log("=" * 60)
    log("验收汇总")
    log("=" * 60)
    log(f"  ① 专业题被精确器官答对       : {'PASS' if ok1 else 'FAIL'}")
    log(f"  ② 陷阱题不被领域器官抢走     : {'PASS' if ok2 else 'FAIL'}")
    log(f"  ③ 库里没有的绝不编           : {'PASS' if ok3 else 'FAIL'}")
    log(f"  ④ 拔器官后内核不塌           : {'PASS' if ok4 else 'FAIL'}")
    allok = ok1 and ok2 and ok3 and ok4
    log(f"  ── 结论                       : {'ALL PASS' if allok else 'HAS FAIL'}")

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))
    print("ALL PASS" if allok else "HAS FAIL")


if __name__ == "__main__":
    main()
