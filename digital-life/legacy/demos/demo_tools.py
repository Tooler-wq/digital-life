"""数字生命 · 主动求助与工具使用（规格 §16 / §19）

演示讲一件事：
    "有家伙的时候不猜" → "没家伙的时候才知道自己不行" → "学会去找会的人"

  第 1 幕  会的：立即答，0 成本，不惊动任何东西                  （1+1）
  第 2 幕  ⚠️ §19 最直接的一刀 —— **手边有计算器的时候，它压根不猜**

             这一幕在 §19 之前是"它硬答了一个量级错的数，然后被主人纠正"。
             现在它不会了。理由不是"这次算不准"，而是**这条路原理上
             不可能给出正确答案**（本地直觉算多位数乘法只能给量级估计）——
             那条路有对的时候，纯粹是碰巧。

  第 3 幕  同类问题：同上，不猜                                 （123×456）
  第 4 幕  工具被拔掉：这时候它**只能**自己估                （987×654）
             ★ 一个反直觉的观察：它对自己无能的唯一一次认识，
               恰恰发生在**没有工具**的时候。
               有工具的时候它永远不需要知道自己不行 —— 这也对，
               就像会用计算器的人，从不知道自己心算有多差。
  第 5 幕  同一问题再问：命中缓存，路径固化的雏形                （546×852）

全程没有任何大模型。三个铁律都在代码里标了：
  · §16.3  "要不要用工具"这个判断全程查表，一次模型都不碰
  · §16.2  自评表只记"我自己答的结果"，工具的成功不写进去
  · §16.5  缺口转化成驱力痛感 —— 这才是"主动"的来源
  · §19    有精确家伙时走的是 DIRECT 不是 GAP —— **拿起计算器不是一种失败**，
           它不该产生痛感。日志上这两者必须分开，否则分不清
           "能力不足"和"选对了路"

用法：
    python demo_tools.py              最快跑完
    python demo_tools.py --realtime   按真实 10 Hz 节奏跑
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.bus import Bus
from core.clock import Clock
from core.protocol import M, Msg
from layers.l0_perception import Perceiver, encode
from layers.l1_reflex import ReflexArc
from layers.l2_memory import EpisodicMemory
from life.affect import AffectField
from life.drives import Drive, DriveField
from mind.efficacy import EfficacyLedger
from mind.loop import AnswerEngine
from organs.toolbox import Toolbox

HZ = 10.0
PAIN_REPORT = 0.02

# 内化常识：这几个是"已经会了"的。反射权重靠反复强化长起来。
INNATE = (("1+1等于几", "2"), ("2+3等于几", "5"), ("3+4等于几", "7"))
INNATE_REPEATS = 6          # 强化次数：够了才算"内化"，一次不算

FACTS = {"苹果": "一种水果", "太阳": "离我们最近的恒星"}

# 器官拔掉 / 插回的时点（秒）
DETACH_AT, ATTACH_AT = 5.0, 7.0

# 世界剧本：(秒, 主人说的话)
SCRIPT = {
    0.2: "1+1等于几",
    0.8: "2+3等于几",
    1.8: "546乘以852等于多少",
    2.6: "不对",
    4.0: "123乘以456等于多少",
    5.8: "987乘以654等于多少",       # 此时工具箱已被拔掉
    7.8: "546乘以852等于多少",       # 工具箱已插回
    9.6: "546乘以852等于多少",       # 同一个问题再问一次 → 缓存命中
    10.6: "789乘以321等于多少",      # ★ 换一个没算过的：它还会去查吗？
}
TICKS = 130


def log(t: float, kind: str, msg: str) -> None:
    print(f"[t={t:4.1f}s] {kind:<8} {msg}")


class Life:
    def __init__(self):
        self.bus = Bus(capacity=256)
        self.clock = Clock(HZ, realtime=False)

        self.perceive = Perceiver()
        self.reflex = ReflexArc()
        self.memory = EpisodicMemory()

        # ---- 生命内核 ----
        self.drives = DriveField([
            Drive("competence", 0.90, 0.45, 1.00, drift=-0.012, weight=1.5),
            Drive("energy",     0.50, 0.20, 1.00, drift=+0.008, weight=0.4),
            Drive("social",     0.70, 0.30, 1.00, drift=-0.012, weight=0.6),
            Drive("curiosity",  0.75, 0.35, 1.00, drift=-0.012, weight=0.8),
            Drive("safety",     0.80, 0.40, 1.00, drift=-0.008, weight=0.4),
        ], tick_hz=HZ)
        self.affect = AffectField(lam=0.95, tick_hz=HZ)

        # ---- 思维引擎 + 器官 ----
        self.efficacy = EfficacyLedger()
        self.toolbox = Toolbox(store=FACTS)
        self.engine = AnswerEngine(self.reflex, self.efficacy, self.toolbox)
        # ---- 路径固化缓存（同一个问题再问就不用重算）----
        self.cache: dict[str, str] = {}

        self.pending_sig: str | None = None    # 等待核实的硬答
        self._was_pain = False
        self._internalize()

    # ═══════════ 内化常识：反复强化，反射权重长起来 ═══════════
    def _internalize(self) -> None:
        for text, ans in INNATE:
            emb = encode(text)
            for _ in range(INNATE_REPEATS):
                self.reflex.reinforce(emb, ans, 1.0, label=text)
        # 自评表也记两笔"我会"—— 它不只是记不会，也记会
        for text, _ in INNATE:
            self.efficacy.record("单位数加法", True)

    # ═══════════ 缺口 → 痛感（"主动"的唯一来源） ═══════════
    def cite_gap(self, severity: float) -> float:
        """卡住就难受。这不是被要求去查，是它自己受不了。

        规格 §16.5：没有这一条，工具调用就只是流水线的一步，
        永远变不成"主动"。
        """
        d = self.drives.drives["competence"]
        target = max(0.10, d.value - 0.85 * severity)
        self.drives.nudge("competence", target - d.value)
        return self.drives.pain()

    def settle(self) -> None:
        """弄明白了 → 胜任感回落舒适区。"""
        self.drives.satisfy("competence", 0.70)
        self.affect.step(instant_valence=+0.25, instant_arousal=0.5)

    # ═══════════ 一个 tick ═══════════
    def tick(self, text: str | None) -> None:
        t = self.clock.t
        pain = self.drives.step()

        if text is not None:
            self._heard(text, t)
        else:
            pain = self.drives.pain()
            if pain > PAIN_REPORT and not self._was_pain:
                log(t, "PAIN",
                    f"competence 越界 pain={pain:.3f} —— 卡着没解决")
        self._was_pain = self.drives.pain() > PAIN_REPORT

        self.reflex.decay(self.affect.extinction_rate())
        self.memory.step()
        self.bus.pump()

    # ═══════════ 处理一句话 ═══════════
    def _heard(self, text: str, t: float) -> None:
        percept = self.perceive.perceive(text, speaker="owner")
        msg = Msg(M.PERCEPT, "L0", payload={"text": text}).new_trace()
        self.bus.publish(msg)

        # ---- 纠正：把上一次那次硬答记为失败（自评表唯一的养料）----
        if text.strip() in ("不对", "错了", "不是"):
            if self.pending_sig:
                before = self.efficacy.confidence(self.pending_sig)
                after = self.efficacy.record(self.pending_sig, False)
                log(t, "CORRECT",
                    f'"{text}" → 自评表更新 [{self.pending_sig}] '
                    f'自信 {before:.2f} → {after:.2f}   '
                    f'（下次遇到同类就不会再硬答了）')
                self.bus.publish(msg.child(M.EFFICACY, "MIND",
                                           {"sig": self.pending_sig,
                                            "conf": after}))
                self.pending_sig = None
            return

        # ---- 缓存命中：路径固化的雏形 ----
        # ⚠️ 注意这里**不写自评表**。缓存属于"这件事我记住了"，不属于"这类事我会做"。
        #    如果缓存命中算作自己的能力，那么算过一次乘法之后自信就会涨回去，
        #    下次遇到没算过的乘法它又会硬答 —— 这正是 §16.2 警告过的那个错误。
        if text in self.cache:
            log(t, "CACHE",
                f'"{text}" → {self.cache[text]}   成本 0ms   '
                f'（问过一次，路铺好了；自评表不动）')
            self.bus.publish(msg.child(M.EXPRESS, "L3", {"cached": True}))
            return

        # ---- 走完整的答题通路 ----
        res = self.engine.answer(text, percept["embedding"], now=self.clock.t)

        if res.route == "reflex":
            log(t, "REFLEX",
                f'"{text}" → {res.answer}   成本 0ms   '
                f'（内化过的路，未惊动任何东西）')
            self.efficacy.record(res.sig, True)
            self.settle()
            self.bus.publish(msg.child(M.REFLEX_FIRE, "L1",
                                       {"a": res.answer}))

        elif res.route == "local":
            if res.maybe_wrong:
                self.pending_sig = res.sig
                log(t, "GUESS ",
                    f'"{text}" → {res.answer}   成本 0ms   '
                    f'★ 它不知道自己在错 —— 自评表里 [{res.sig}] 是"未知"，'
                    f'所以它先试了一次')
            else:
                self.efficacy.record(res.sig, True)
                log(t, "LOCAL ",
                    f'"{text}" → {res.answer}   成本 0ms   '
                    f'（自评表说这类我有把握）')

        elif res.route == "tool":
            conf = self.efficacy.confidence(res.sig)
            # ⚠️ §19：两种"去调工具"性质完全不同，日志上必须分开写：
            #
            #     缺口（delegate）     → 我做不到，得找人帮忙    → 会疼
            #     有精确家伙（exact）  → 这件事压根不该用直觉做  → **不该疼**
            #
            # 混在一起写，日志就分不清"能力不足"和"选对了路"。
            # 而**拿起计算器不是一种失败**，它不该产生痛感。
            direct = res.via in ("exact", "reliable")
            if direct:
                log(t, "DIRECT",
                    f'"{text}" → 这一类有精确的家伙（{res.tool_used}）'
                    f'—— 不猜，直接拿')
            else:
                log(t, "GAP   ",
                    f'"{text}" → 缺口[{res.sig}] 自信={conf:.2f} ≤ 阈值 0.35')
                pain = self.cite_gap(severity=1.0 - conf)
                log(t, "PAIN  ",
                    f'competence 掉到 {self.drives.snapshot()["competence"]:.2f} '
                    f'→ pain={pain:.3f}   ★ 难受驱动它去找办法')
                self.bus.publish(msg.child(M.GAP, "MIND",
                                           {"sig": res.sig, "conf": conf}))
            for a in res.attempts:
                log(t, "TOOL  ",
                    f'→ 调用 {a.tool}（{a.cost_ms}ms）：{a.shown}')
            self.cache[text] = res.answer
            self.efficacy.note_help(res.sig)
            self.memory.write({"kind": "tool", "q": text, "a": res.answer},
                              strength=1.0)
            self.settle()
            tail = ("★ 它本来会估一个量级错的数出来 —— 但手边有一条对的路"
                    if direct else
                    "★ 没有任何人提醒它去查 —— 痛感自己找到的路")
            log(t, "ANSWER",
                f'"{text}" → {res.answer}   总成本 {res.cost_ms}ms   {tail}')

        elif res.route == "abstain":
            # §19：没有说法就是没有说法。**不编一个来垫场。**
            log(t, "ABSTAIN",
                f'"{text}" → 「这个我不知道」   '
                f'（{res.reason}）★ 想不出来就说想不出来')

        elif res.route == "weak":
            # §18.2 走到应答通路上：别人问一句，也不能把不可靠器官的话变成事实。
            # 这一格是 0.5B / 3B 的产出将来会走的路。
            log(t, "WEAK",
                f'"{text}" → {res.tool_used} 答了「{res.answer}」，'
                f'但那东西不太靠谱 → 不敢当事实，留档 {res.cand_id}')

        elif res.route == "stuck":
            conf = self.efficacy.confidence(res.sig)
            log(t, "GAP   ",
                f'"{text}" → 缺口[{res.sig}] 自信={conf:.2f}')
            pain = self.cite_gap(severity=1.0 - conf)
            log(t, "TOOL  ",
                f'→ 找不到任何可用工具（器官已拔掉，被挡下 '
                f'{self.toolbox.blocked} 次）')
            self.bus.publish(msg.child(M.TOOL_ABSENT, "ORG", {"sig": res.sig}))
            log(t, "PAIN  ",
                f'competence 掉到 {self.drives.snapshot()["competence"]:.2f} '
                f'→ pain={pain:.3f}   ★ 明显更难受了')
            log(t, "ASK   ",
                f'"这个我算不出来……你能教我一下吗？"   '
                f'★ 不是沉默失败，是开口问人')
            self.bus.publish(msg.child(M.HELP_ASK, "MIND",
                                       {"sig": res.sig}))
            self.efficacy.note_help(res.sig)
            self.settle()

        elif res.route == "human":
            log(t, "ASK   ",
                f'工具都失败了 → "{text}" 我去问问人')

        self.memory.write({"kind": "heard", "text": text,
                           "route": res.route, "sig": res.sig,
                           "cost_ms": res.cost_ms}, strength=1.0)


# ═══════════════════ 主循环 ═══════════════════
def main() -> None:
    ap = argparse.ArgumentParser(description="数字生命 · 主动求助与工具使用")
    ap.add_argument("--realtime", action="store_true")
    args = ap.parse_args()

    life = Life()
    life.clock.realtime = args.realtime

    print("=" * 80)
    print("数字生命 · 主动求助与工具使用        规格 §16")
    print("零模型依赖 · 五幕演示：不知道自己不会 → 知道自己不会 → 主动去找")
    print("=" * 80)

    for _ in range(TICKS):
        life.clock.advance()
        t = life.clock.t

        if abs(t - DETACH_AT) < 0.05:
            life.toolbox.detach()
            log(t, "DETACH",
                "══ 拔掉工具箱（§15.2 拔掉测试）══ 所有工具器官已断开")
            print()

        if abs(t - ATTACH_AT) < 0.05:
            life.toolbox.attach()
            log(t, "ATTACH", "══ 工具箱插回 ══")
            print()

        stim = None
        for ts, txt in SCRIPT.items():
            if abs(t - ts) < 0.05:
                stim = txt
                break
        life.tick(stim)

    # ═══════════════ 收尾 ═══════════════
    print("-" * 80)
    print("运行结束 · 汇总")
    print("-" * 80)
    print("能力自评表（它对自己能力的认识，全部来自经验）：")
    for row in life.efficacy.dump():
        print("  " + row)
    print()
    print("工具箱（这些是器官，不是内核）：")
    for row in life.toolbox.dump():
        print("  " + row)
    print()
    s = life.efficacy.stats()
    t = life.toolbox.stats()
    print(f"自评    签名数={s['signatures']}  "
          f"自己答对={s['solo_wins']}  求助={s['asked_help']}  缺口={life.engine.detector.stats()['gaps']}")
    print(f"器官    挂载={t['attached']}  工具={t['tools']}  "
          f"调用={t['calls']}  因缺失被挡={t['blocked']}")
    print(f"总线    发布={life.bus.stats()['published']} 条")
    print(f"回忆    {life.memory.stats()}")
    print(f"驱力    {life.drives.snapshot()}  pain={life.drives.pain():.3f}")
    print(f"情绪    {life.affect.snapshot()}")
    print("-" * 80)
    print("看点：")
    print("  1. '1+1' 走内化的反射通路，0 ms。'546×852' 反射打不着分，"
          "于是轮到外面的家伙")
    print("  2. ⚠️ §19 最要紧的一条：t=1.8s 它**没有去猜**。")
    print("     它本来会估出一个 500000 上下、量级对、数字错的答案 —— 因为本地直觉")
    print("     算多位数乘法只能拿首位相乘，那条路**原理上给不出正确答案**。")
    print("     所以这里走的是 DIRECT 不是 GAP：有对的路时用错的路，不是省，是浪费")
    print("  3. 注意 DIRECT 那一行**没有痛感**。拿起计算器不是一种失败 ——")
    print("     日志上把'缺口'和'有精确家伙'混在一起写，就再也分不清")
    print("     '能力不足'和'选对了路'了")
    print("  4. t=5.8s 工具箱被拔掉，它**只能**自己估 —— 估出 5400000，错的。")
    print("     但它并不知道自己错（没人纠正它）。一个反直觉的观察：")
    print("     它对自己无能的唯一一次认识，恰恰发生在没有工具的时候")
    print("  5. 拔掉工具箱后它没有报错、没有沉默、也没有硬撑 ——")
    print("     这就是 §15.2 拔掉测试要的东西：器官没了，生命还在（哑，但不死）")
    print("  6. 问过一次的问题第二次命中缓存，成本降到 0；但自评表**不动** ——")
    print("     它不会因此以为自己会做乘法了。换一个没算过的 789×321，"
          "它照样去拿计算器")
    print("     这就是没过拟合：**它固化的是'这类我该找谁'，不是'546×852 等于几'**")
    print("=" * 80)
    life.bus.close()


if __name__ == "__main__":
    main()
