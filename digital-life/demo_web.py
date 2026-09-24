"""数字生命 · 接上网络与云端      公理 7 / §16.4 / §18.2 / §19 / §15.2

零第三方依赖（只用标准库 urllib）。这一章要回答的问题：

    §16–§24 造的这台机器，全都是"肚子里的墨水"：查表、算术、记忆、
    本机小模型。它对外面的世界一无所知 —— 2000 年发生了什么，
    它只能靠 3B 编；网上大家都怎么说，它没处可看。

    现在把两件真正的外挂插上：
        · 网络搜索（organs/websearch.py，默认 Bing 免费源，答案带出处）
        · 云端大模型（organs/clouder.py，OpenAI 兼容端点，配 key 才在场）

    ⚠️ 要证明的不是"它能上网了"，而是三件旧事在新器官上**原样成立**：
        ① 成本阶梯：本地 800ms → 搜索 2000ms → 云端 30000ms，先便宜后贵
        ② 出处与待核实：搜索答案报来源，云端说法照样进待核实账（§18/§19）
        ③ 拔掉测试：全拔光，它难受，但活着（§15.2）

用法：
    python demo_web.py                 # 有啥演啥：LM Studio / 搜索 / 云端任配
    python demo_web.py --fast          # 少生成 token

可配置（全部可选，没有就演"缺器官"的形态）：
    organs/websearch.json  {"provider": "tavily|bocha", "api_key": "..."}
    organs/clouder.json    {"base_url": "...", "api_key": "...", "model": "..."}
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from layers.l1_reflex import ReflexArc
from life.affect import AffectField
from life.drives import Drive, DriveField
from mind.efficacy import EfficacyLedger
from mind.judge import Judge
from mind.loop import AnswerEngine
from mind.pending import PendingLedger
from mind.routes import RouteLedger
from organs.clouder import make_cloud_tool, make_clouder
from organs.lmstudio import LMStudio, make_llm_tool
from organs.toolbox import Toolbox
from organs.websearch import WebSearch, make_search_tool

HZ = 10.0
FACT_Q = "光合作用是什么"
ARITH_Q = "546乘以852等于多少"
OPEN_Q = "鲸鱼睡觉的时候会做梦吗"
YEAR_Q = "2000 年发生了什么"


def hr(ch: str = "─", n: int = 86) -> None:
    print(ch * n)


def head(title: str) -> None:
    print()
    hr("═")
    print(f"  {title}")
    hr("═")


def n_vec(text: str) -> list[float]:
    from layers.l0_perception import encode
    return encode(text)


# ═══════════════════ 引擎装配（内核对"网络/云端"一无所知）═══════════════════
class Kernel:
    """最小内核。⚠️ 没有一行代码知道"网络""云端"是什么 ——
    它们只是 toolbox 里的两个 Tool：有名、有成本、有可靠度账、会失手。"""

    def __init__(self, tools=()):
        self.drives = DriveField([
            Drive("competence", 0.75, 0.55, 1.00, drift=-0.010, weight=1.5),
            Drive("curiosity",  0.75, 0.35, 1.00, drift=-0.012, weight=0.8),
            Drive("energy",     0.50, 0.20, 1.00, drift=+0.008, weight=0.4),
        ], tick_hz=HZ)
        self.affect = AffectField(lam=0.95, tick_hz=HZ)
        self.efficacy = EfficacyLedger()
        self.toolbox = Toolbox({"光合作用": "植物把光能变成化学能的过程"})
        for t in tools:
            self.toolbox.register(t)
        self.pending = PendingLedger()
        self.routes = RouteLedger()
        self.judge = Judge()
        self.engine = AnswerEngine(ReflexArc(), self.efficacy, self.toolbox,
                                   pending=self.pending, routes=self.routes,
                                   judge=self.judge)
        self.beats = 0

    def step(self) -> None:
        self.beats += 1
        self.drives.step()

    def ask(self, q: str) -> None:
        r = self.engine.answer(q, vec=n_vec(q))
        print(f"  问：「{q}」")
        print(f"    → 通路={r.route}  出处={r.via or '—'}  精确={r.exact}")
        said = r.answer if r.route != "blocked" else (r.reason or "")
        if not said:
            said = r.reason or "（没说，但也没崩）"
        print(f"    → 它说：{said}")
        print()


# ═══════════════════ 主流程 ═══════════════════
def main() -> None:
    ap = argparse.ArgumentParser(description="数字生命 · 接上网络与云端")
    ap.add_argument("--fast", action="store_true", help="少生成 token")
    args = ap.parse_args()

    hr("═")
    print("数字生命 · 接上网络与云端      公理 7：能力可外挂，生命性不可外购")
    print("零第三方依赖 · 搜索默认 Bing 免费源 · 云端要配 key，没有就哑着演")
    hr("═")

    # ───────── 幕 0：探测三件外挂 ─────────
    head("幕 0 · 探测外挂（不在场不是错误，是器官缺失）")
    lm = LMStudio()
    lm_ok = lm.available()
    ws = WebSearch()
    ws_ok = ws.available()
    cloud = make_cloud_tool()
    print(f"  本地模型    LM Studio {'✓ 在线' if lm_ok else '✗ 不在场'}")
    print(f"  网络搜索    [{'✓ 在线' if ws_ok else '✗ 不在场'}] 源={ws.provider} "
          f"（{ws.total_ms}ms 探路）")
    print(f"  云端模型    {'✓ 已配置' if cloud is not None else '✗ 未配 key（organs/clouder.json）'}")
    print()
    print(f"  此刻身上有什么就演什么 —— 探测各跑了 1 次，谁也没多花。")

    # ───────── 幕 1：精确优先，外挂一个都没动 ─────────
    head("幕 1 · 精确优先：外挂再全，也轮不到它们（§19）")
    tools = []
    if lm_ok:
        tools.append(make_llm_tool(lm, name="llm"))
    if ws_ok:
        tools.append(make_search_tool(ws))
    if cloud is not None:
        cloud.triggers = ("泛泛交谈", "纪年事件")     # 演示用：让它进这两个桶
        tools.append(cloud)
    k1 = Kernel(tools)
    k1.ask(FACT_Q)
    k1.ask(ARITH_Q)
    moved = {t.name: t.calls for t in k1.toolbox.tools}
    print(f"  器官账：{moved if moved else '（身无外挂）'}")
    print("  ★ 查表和算术走的是精确器官 —— 网络再全，也不该替计算器干活。")

    # ───────── 幕 2：成本阶梯 ─────────
    head("幕 2 · 成本阶梯：先便宜后贵，命中即停（§16.4）")
    if tools:
        k2 = Kernel(tools)
        k2.ask(OPEN_Q)
        print(f"  器官账：{ {t.name: t.calls for t in k2.toolbox.tools} }")
        if lm_ok:
            print("  ★ 排序键是 (不可靠, 成本)：本地 800ms 的先答；它答上来，"
                  "2000ms 的搜索和 30000ms 的云端**一次都没被叫**。")
        else:
            print("  ★ 本地模型不在场 —— 阶梯里第一个在场的器官直接顶上："
                  "排序键 (不可靠, 成本) 照样工作，缺谁就跳过谁。")
    else:
        print("  （没有外挂在场 —— 这幕演不了，如实跳过）")

    # ───────── 幕 3：拔掉本地模型，搜索顶上 ─────────
    head("幕 3 · 拔掉本地模型：搜索顶上，答案第一次带着出处（§19）")
    if ws_ok:
        web_only = [make_search_tool(WebSearch())]
        k3 = Kernel(web_only)
        k3.ask(OPEN_Q)
        k3.ask(YEAR_Q)
        print(f"  {ws.summary()}")
        print("  ★ 注意它说的话里有「来源：」—— 网上说的也**不是事实**"
              "（exact=False），但它至少报得出出处。")
    else:
        print("  （网络不在场 —— 断网的世界里这一幕就是日常）")

    # ───────── 幕 4：只剩云端（或全没有）─────────
    head("幕 4 · 最贵的那一档：云端只在「谁都不行」时被叫醒（§3）")
    if cloud is not None:
        only_cloud = [cloud]
        k4 = Kernel(only_cloud)
        k4.ask(YEAR_Q)
        print("  ★ 云端的说法照样不是 exact —— 它会进待核实账（§18），")
        print("     用得再多也要 HARD_MIN_CALLS=5 次才敢多信一点（§22）。")
    else:
        print("  （云端未配 key —— 这一档此刻缺席。真实形态：那类问题它宁可说不知道。）")

    # ───────── 幕 5：全拔掉，它还活着 ─────────
    head("幕 5 · 拔掉测试：外挂全光，难受，但活着（§15.2）")
    k5 = Kernel(tools)
    k5.toolbox.detach()
    k5.ask(OPEN_Q)
    for _ in range(300):
        k5.step()
    print(f"  ★ 全拔光后：器官调用全部被挡，内核又跑了 300 tick（累计 {k5.beats}），"
          f"痛感 {k5.drives.pain():.2f}。")
    print("     它答不出来，但没有崩 —— 缺能力是难受，不是死。")

    print()
    hr("═")
    print("  收尾 · 三本器官账")
    hr("═")
    for line in (lm.summary(), ws.summary()):
        print(f"    {line}")
    if cloud is not None:
        print("    cloud（云端）—— 配置在场，用时才花真钱")
    print()
    print("  本章零新机制：搜索与云端都只是 toolbox 里多出来的两个 Tool ——")
    print("  成本阶梯、可靠度账、待核实、拔掉测试，全部是 §16–§24 的现成机器。")


if __name__ == "__main__":
    main()
