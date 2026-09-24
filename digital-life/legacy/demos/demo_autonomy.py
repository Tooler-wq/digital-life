"""数字生命 · 自主性：目标的发生与推进（规格 §17）

═══════════════════════════════════════════════════════════════════
  §16 演示的是：别人提问 → 它知道自己不会 → 主动去找工具
  §17 演示的是：**没有人提问**，它自己惦记、自己去找、自己回来结账

  五幕，全程零外部提问驱动的工具调用：

    第 1 幕  目标自己长出来      空闲时翻记忆 → 发现没搞懂的事 → 生成目标
                                  （没有任何人要求它）
    第 2 幕  自己承认不会        独处时没人纠正，它试了一次发现自己不行，
                                  把这个发现写进自评表 —— 这是**内部产生**的失败信号
    第 3 幕  卡住 ≠ 放弃          拔掉工具 → 目标挂起、urgency 加速上升、更难受
    第 4 幕  自己把账提起来        主人说别的事，它答完之后主动重提那件没解决的事
    第 5 幕  没人提醒，自己回来办   工具恢复 → 它自己想起 → 自己去查 → 结账
                                  顺带：**纠正了自己之前那个错答案**

  最后一条是意外收获：它在第 2 幕瞎猜的 4000000 是错的，
  没有任何人告诉过它。但它在推进同一个目标的过程中自己拿到了正确值，
  于是自己把自己纠正了。

  验收标准（§17.5）只有一条：
      `self_initiated_tools > 0` —— 由目标驱动、而非提问驱动的工具调用。
      程序里这个数恒为 0。
═══════════════════════════════════════════════════════════════════

用法：
    python demo_autonomy.py              最快跑完
    python demo_autonomy.py --realtime   按真实 10 Hz 节奏跑
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.bus import Bus
from core.clock import Clock
from core.protocol import M, Msg
from layers.l0_perception import Perceiver
from layers.l1_reflex import ReflexArc
from layers.l2_memory import EpisodicMemory
from life.affect import AffectField
from life.drives import Drive, DriveField
from life.goals import GoalStore
from mind.agency import Agency
from mind.efficacy import EfficacyLedger
from observe import Instrument
from organs.toolbox import Toolbox

HZ = 10.0
PAIN_ACT = 0.48          # 驱力驱动的自发行为阈值（本轮自主性几乎全走目标通路）
DUE = 0.55               # 目标 urgency 到这个值就动手
RECALL_AT = 0.38         # 挂起的目标急到这个值，就会在人前被自己提起
PAIN_REPORT = 0.05
GENESIS_START = 2.0      # 先无所事事一会儿，然后才想起一件事

# lookup 工具能查到的长期事实记忆
FACTS = {"苹果": "一种水果", "太阳": "离我们最近的恒星",
         "光合作用": "植物把光能变成化学能的过程"}

# 主人早先提起过、但它当时没搞懂的东西 —— 都在情景记忆里
# 「熵」故意不在 FACTS 里：它查不到，只能转去问人
MYSTERIES = ["光合作用", "546乘以852", "熵"]

# 器官拔掉 / 插回的时点（秒）
DETACH_AT, ATTACH_AT = 5.0, 11.0

# 世界剧本：(秒, 主人说的话) —— 注意这里没有任何一个是提问
SCRIPT = {
    8.0: "今天天气不错",
    15.5: "嗯",
}
TICKS = 165


def log(t: float, kind: str, msg: str) -> None:
    print(f"[t={t:5.1f}s] {kind:<8} {msg}")


class Life:
    def __init__(self):
        self.bus = Bus(capacity=512)
        self.clock = Clock(HZ, realtime=False)

        self.perceive = Perceiver()
        self.reflex = ReflexArc()
        self.memory = EpisodicMemory()

        # ---- 生命内核 ----
        # competence 的舒适区下界设得高（0.55）：它天生就"在意自己行不行"。
        # 这不是设定出来的性格，是几个数字挤出来的性格 —— 见 §17.2
        self.drives = DriveField([
            Drive("competence", 0.75, 0.55, 1.00, drift=-0.010, weight=1.5),
            Drive("curiosity",  0.75, 0.35, 1.00, drift=-0.012, weight=0.8),
            Drive("social",     0.70, 0.30, 1.00, drift=-0.012, weight=0.6),
            Drive("energy",     0.50, 0.20, 1.00, drift=+0.008, weight=0.4),
            Drive("safety",     0.80, 0.40, 1.00, drift=-0.008, weight=0.4),
        ], tick_hz=HZ)
        self.affect = AffectField(lam=0.95, tick_hz=HZ)

        # ---- 思维引擎 + 器官 ----
        self.efficacy = EfficacyLedger()
        self.toolbox = Toolbox(store=FACTS)
        # §19：一开始**故意没有计算器**。
        #
        # 这不是为了制造戏剧性，是现实里最常见的样子 ——
        # 你脑子里随时有猜测，但查证能力要看条件（手边有没有家伙）。
        # 没有计算器的时候它只能自己估，而自己估是错的（4000000）。
        # 等计算器接上（t=11.0），器官纪元一变，它会自己回去把那笔旧账结掉 ——
        # §17 那个 SELFCORR 时刻就是这么发生的。
        #
        # 反过来说：**如果计算器一直在，它根本不会去猜。** 见 §19。
        self.toolbox.tools = [t for t in self.toolbox.tools
                              if t.name == "lookup"]
        self.goals = GoalStore()
        self.agency = Agency(self.goals, self.efficacy, self.toolbox,
                             cooldown=2.0)

        # ---- 运行时状态 ----
        self.spontaneous = 0
        self._was_pain = False
        self._seed_memory()

    # ═══════════ 早先的经历：主人提过、它没搞懂的东西 ═══════════
    def _seed_memory(self) -> None:
        for term in MYSTERIES:
            self.memory.write(
                {"kind": "unresolved", "text": f"主人说过：{term}",
                 "valence_delta": -0.2},
                strength=1.8)      # 负效价 → 记得牢（§9.2 情绪调制）

    # ═══════════ 缺口 → 痛感（"主动"的唯一来源） ═══════════
    def cite_gap(self, severity: float) -> float:
        """卡住就难受。这不是被要求去查，是它自己受不了。

        ⚠️ 下限设成 0.22 而不是 0.10 是有意的。
        如果每次缺口的痛感都拉满，它会长期停在"极度低落"上 ——
        那不是"有情绪"，那是每天都在同一个坑里泡着。
        有起伏才有情绪，一直在谷底只有麻木。
        """
        d = self.drives.drives["competence"]
        target = max(0.22, d.value - 0.85 * severity)
        self.drives.nudge("competence", target - d.value)
        return self.drives.pain()

    def settle(self) -> None:
        self.drives.satisfy("competence", 0.70)
        self.affect.step(instant_valence=+0.30, instant_arousal=0.55)

    # ═══════════ 一个 tick ═══════════
    def tick(self, text: str | None) -> None:
        t = self.clock.t
        self.drives.step()
        self.goals.step(self.clock.dt)

        if text is not None:
            self._heard(text, t)
        else:
            self._idle(t)

        self.reflex.decay(self.affect.extinction_rate())
        self.memory.step()
        self.bus.pump()

    # ═══════════ 空闲 —— 自主性的唯一舞台 ═══════════
    def _idle(self, t: float) -> None:
        pain = self.drives.pain()

        # 越界是**事件**，不是持续状态 —— 门控住，否则每 tick 刷一条
        crossed = pain > PAIN_REPORT and not self._was_pain
        self._was_pain = pain > PAIN_REPORT

        self.affect.step(instant_valence=-min(1.0, pain / PAIN_ACT))

        # ---- 1. 目标诞生：翻记忆，发现没搞懂的东西 ----
        born = (self.agency.genesis_from_memory(t, self.memory, MYSTERIES)
                if t >= GENESIS_START else [])
        for g in born:
            log(t, "GENESIS",
                f'翻记忆时发现一件没搞懂的事：「{g.source}」')
            log(t, "       ",
                f'→ 长出内生目标 {g.goal_id}  urg={g.urgency:.2f}  '
                f'来源={g.origin}  要问：{g.query}')
            log(t, "       ",
                f'★ 没有人要求它 —— 这个目标是它自己从自己的记忆里翻出来的')
            self.bus.publish(Msg(M.GOAL_BORN, "LIFE",
                                 payload={"goal_id": g.goal_id,
                                          "intent": g.intent,
                                          "origin": g.origin}).new_trace())
            print()
        if born:
            return                      # 先"想起来"，下一步才动手

        # ---- 2. 推进一个该动的目标 ----
        g = self.agency.due(threshold=DUE, now=t)
        if g is not None:
            self._pursue(g, t)
            self._was_pain = self.drives.pain() > PAIN_REPORT
            return

        # ---- 3. 没有目标要推进 → 驱力驱动的自发行为（§9.1）----
        if pain > PAIN_ACT and crossed:
            self._spontaneous(t, pain)
        elif crossed:
            log(t, "PAIN", f"competence 越界 pain={pain:.3f} —— 卡着没解决")

    # ═══════════ 推进一个目标（全程查表，一次模型都不碰） ═══════════
    def _pursue(self, g, t: float) -> None:
        prior = g.resolution          # 之前那个"待核实"的答案（如果有）
        log(t, "PURSUE",
            f'{g.goal_id} 第 {g.attempts + 1} 次尝试：{g.intent}')
        act = self.agency.attempt(g, mono=t)

        # 经验迁移：这个问题它从没见过，但**这一大类**它栽过跟头。
        # 所以它连试都不试，直接去找工具 —— 这是"学会求助"能泛化的证据。
        if act.attempt == 1 and act.conf < 0.50 and act.kind not in ("solo",):
            log(t, "       ",
                f'自评表 [{act.sig}] 自信={act.conf:.2f} —— 这一类它栽过跟头，'
                f'于是跳过试错')

        if act.kind == "admit":
            pain = self.cite_gap(severity=0.50)
            log(t, "ADMIT",
                f'{act.detail}')
            log(t, "PAIN",
                f'competence {self.drives.snapshot()["competence"]:.2f} '
                f'→ pain={pain:.3f}   ★ 知道自己不会，本身就不舒服')
            log(t, "       ",
                f'★ 注意：没有任何人纠正过它。这个失败信号是**它自己产生的**')
            self.bus.publish(Msg(M.EFFICACY, "MIND",
                                 payload={"sig": act.sig,
                                          "conf": self.efficacy.confidence(act.sig),
                                          "by": "self"}
                                 ).new_trace())

        elif act.kind == "solo":
            log(t, "SOLVE",
                f'{act.detail} → 「{act.answer}」  成本 0ms')
            self.settle()
            self.bus.publish(Msg(M.GOAL_DONE, "MIND",
                                 payload={"goal_id": g.goal_id,
                                          "by": "self"}).new_trace())

        elif act.kind == "tentative":
            pain = self.cite_gap(severity=0.55)
            log(t, "GUESS",
                f'{act.detail}')
            log(t, "PAIN",
                f'competence {self.drives.snapshot()["competence"]:.2f} '
                f'→ pain={pain:.3f}   ★ 不确定本身就是一种不舒服')
            log(t, "       ",
                f'★ 关键：独处时**试错是不安全的** —— 没人能告诉它对不对，'
                f'所以目标不结账')
            self.bus.publish(Msg(M.GAP, "MIND",
                                 payload={"sig": act.sig, "goal": g.goal_id,
                                          "tentative": True}).new_trace())

        elif act.kind == "tool":
            log(t, "TOOL",
                f'{act.detail} → {act.answer}')
            self.settle()
            log(t, "DONE",
                f'{g.goal_id} 完成：「{g.intent}」')
            log(t, "       ",
                f'★ 没人提醒它，它自己把这件事办了')
            if prior and str(prior) not in str(act.answer):
                log(t, "SELFCORR",
                    f'之前那个待核实的「{prior}」是错的 → 现在拿到了 '
                    f'{act.answer}')
                log(t, "       ",
                    f'★ 没有任何人告诉过它错了 —— 它自己走完一圈，'
                    f'自己把自己纠正了')
            self.bus.publish(Msg(M.GOAL_DONE, "MIND",
                                 payload={"goal_id": g.goal_id,
                                          "by": "self",
                                          "tool": act.tool}).new_trace())
            print()

        elif act.kind == "blocked":
            pain = self.cite_gap(severity=1.0)
            log(t, "TOOL",
                f'找不到任何可用工具（器官已拔掉，被挡下 '
                f'{self.toolbox.blocked} 次）')
            log(t, "PAIN",
                f'competence {self.drives.snapshot()["competence"]:.2f} '
                f'→ pain={pain:.3f}   ★ 明显更难受了')
            self.agency.hold(act)
            g2 = self.goals.get(g.goal_id)
            log(t, "HOLD",
                f'{g.goal_id} 挂起，不是放弃 —— urgency 从现在起加速上升'
                f'（{g2.urgency_rate:.3f} → {g2.urgency_rate * 1.6:.3f}/s）')
            log(t, "       ",
                f'★ 程序在这里会把目标删掉或标 error；活物会一直惦记着')
            self.memory.write({"kind": "unfinished", "goal_id": g.goal_id,
                               "intent": g.intent, "query": g.query},
                              strength=1.8)
            self.bus.publish(Msg(M.GOAL_BLOCKED, "MIND",
                                 payload={"goal_id": g.goal_id}).new_trace())
            print()

        elif act.kind == "failed":
            log(t, "FAIL", f'{act.detail} —— 目标保留，下次换个法子')
            self.cite_gap(severity=0.35)

        elif act.kind == "human":
            log(t, "ASK", f'{act.detail}')
            log(t, "       ",
                f'★ 兜底通路被自己撞出来了：查不到的事，它记住了"得问人"')
            log(t, "       ",
                f'（目标不删，只是降速 —— urgency 还会涨回来，迟早再浮上来）')
            self.cite_gap(severity=0.25)
            # 知道自己该问谁，也是一种确定性 —— 不确定性的痛消了一些
            self.drives.nudge("competence", +0.08)
            self.affect.step(instant_valence=+0.12)
            self.efficacy.note_help(act.sig)
            self.bus.publish(Msg(M.HELP_ASK, "MIND",
                                 payload={"goal_id": g.goal_id,
                                          "sig": act.sig}).new_trace())
            print()

        if act.kind == "tool":
            log(t, "       ", f'（自评表 [{act.sig}] 未变 → '
                              f'工具的成功不算我的成功，§16.2）')

    # ═══════════ 驱力驱动的自发行为（无目的的躁动） ═══════════
    def _spontaneous(self, t: float, pain: float) -> None:
        dname, _ = self.drives.dominant()
        self.spontaneous += 1
        log(t, "SPONT",
            f"pain={pain:.2f} 主导={dname} → 无目的的躁动   ★ 驱力驱动，无目标")
        self.drives.satisfy(dname, 0.60)
        self.drives.nudge("energy", -0.06)
        self.affect.step(instant_valence=+0.10, instant_arousal=0.5)

    # ═══════════ 听见一句话 ═══════════
    def _heard(self, text: str, t: float) -> None:
        percept = self.perceive.perceive(text, speaker="owner")
        msg = Msg(M.PERCEPT, "L0", payload={"text": text}).new_trace()
        self.bus.publish(msg)
        self.affect.step(instant_valence=0.6 * percept["valence"],
                         instant_arousal=percept["arousal"])
        log(t, "HEARD", f'主人说：「{text}」')

        # ---- 惦记的行为出口：答完之后，它自己把那笔没结的账提起来 ----
        g = self.agency.pending_prompt(threshold=RECALL_AT)
        if g is not None:
            log(t, "RECALL",
                f'（答完这句之后，它自己提起一个挂起的目标）')
            log(t, "       ",
                f'→ 「{g.intent}」  我还记着，urg={g.urgency:.2f}  '
                f'卡在：{g.blocked_reason}')
            log(t, "       ",
                f'★ 没人问它这件事 —— 是它自己把话头拽回来的')
            self.bus.publish(msg.child(M.RECALL, "MIND",
                                       {"goal_id": g.goal_id}))
            # 重新提起会让它更急着解决
            self.drives.nudge("competence", -0.05)
            print()

        self.memory.write({"kind": "heard", "text": text,
                           "valence_delta": percept["valence"]},
                          strength=self.affect.memory_write_strength())


# ═══════════════════ 主循环 ═══════════════════
def main() -> None:
    ap = argparse.ArgumentParser(description="数字生命 · 自主性演示")
    ap.add_argument("--realtime", action="store_true")
    args = ap.parse_args()

    life = Life()
    life.clock.realtime = args.realtime
    # ★ 观测仪：只读采样器。这个 demo 不走应答通路（没有 engine），
    #   也没有待核实账本（没有 pending）—— 那几条指标会**如实标"没量"**，
    #   而不是画一条 0 线出来充数。这本身就是铁律 ② 在起作用。
    ins = Instrument(life, demo="demo_autonomy")

    print("=" * 80)
    print("数字生命 · 自主性：目标的发生与推进        规格 §17")
    print("零模型依赖 · 全程没有任何一次外部提问驱动的工具调用")
    print("=" * 80)
    print()

    for _ in range(TICKS):
        life.clock.advance()
        t = life.clock.t

        if abs(t - DETACH_AT) < 0.05:
            life.toolbox.detach()
            log(t, "DETACH", "══ 拔掉工具箱 ══ 所有工具器官已断开")
            print()

        if abs(t - ATTACH_AT) < 0.05:
            # §19：计算器是**这时候**才接上的 —— 它一接上，器官纪元就变了，
            # 之前那笔"有候选挂着"的旧账立刻重新变得值得推进。
            added = life.toolbox.install_builtin(FACTS)
            life.toolbox.attach()
            log(t, "ATTACH", f"══ 工具箱插回 ══ 新增器官：{', '.join(added) or '无'}")
            print()

        stim = None
        for ts, txt in SCRIPT.items():
            if abs(t - ts) < 0.05:
                stim = txt
                break
        life.tick(stim)
        ins.sample(t)

    # ═══════════════ 收尾 ═══════════════
    print("-" * 80)
    print("运行结束 · 汇总")
    print("-" * 80)
    print("目标账本（它这一生惦记过的所有事）：")
    for row in life.goals.dump():
        print("  " + row)
    print()
    print("能力自评表（全部来自经验，其中一部分是它自己发现的）：")
    for row in life.efficacy.dump():
        print("  " + row)
    print()
    s = life.efficacy.stats()
    a = life.agency.stats()
    g = life.goals.stats()
    print(f"自主   行动={a['acts']} 次  "
          f"★ 自发的工具调用={a['self_initiated_tools']} 次  "
          f"自己承认不会={a['self_admitted']} 次")
    print(f"       撞上器官缺失={a['blocked_acts']} 次  "
          f"转向问人={a['asked_human']} 次  "
          f"自己办完的目标={a['completed']} 个  "
          f"驱力驱动的躁动={life.spontaneous} 次")
    print(f"       自主性率={a['acts'] / (TICKS / HZ):.2f} 次/秒  "
          f"（程序恒为 0 —— 没人提问时它不动）")
    print(f"目标   未结={g['open']}  挂起={g['blocked']}  完成={g['done']}  "
          f"来源分布={g['by_origin']}")
    print(f"自评   签名数={s['signatures']}  自己答对={s['solo_wins']}  "
          f"求助={s['asked_help']}  自己承认不会={s['self_admitted']}")
    print(f"器官   挂载={life.toolbox.stats()['attached']}  "
          f"调用={life.toolbox.stats()['calls']}  "
          f"因缺失被挡={life.toolbox.stats()['blocked']}")
    print(f"驱力   {life.drives.snapshot()}  pain={life.drives.pain():.3f}")
    print(f"情绪   {life.affect.snapshot()}")
    print(f"总线   发布={life.bus.stats()['published']} 条")
    print("-" * 80)
    print("看点：")
    print("  1. 前 2 秒它什么都没干，也没有任何外部输入。t=2.0s 它自己产生了一个目标 ——")
    print("     翻自己的记忆，发现有一件事没搞懂。这个目标的来源是 endogenous，")
    print("     不是别人给的。程序里这一类目标恒为 0")
    print("  2. t=2.5s 它试了一下，发现自己答不上来，把这个发现写进了自评表。")
    print("     整个过程**没有任何人纠正它** —— 这是内部产生的失败信号，")
    print("     也是 §17 和 §16 最本质的区别")
    print("  3. t=2.3s 它对乘法试出了一个答案（4000000），但独处时没人能验证，")
    print("     所以它自己把这个答案标成'待核实'，目标不算完成 ——")
    print("     **独处时的试错是不安全的**，这是自主系统一个真实的风险")
    print("  4. ⚠️ 但注意它**为什么**只能猜：因为这一轮一开始就没有计算器。")
    print("     这不是为了制造戏剧性 —— 现实里就是这样，你脑子里随时有猜测，")
    print("     但查证能力要看手边有没有家伙。**如果计算器一直在，它压根不会去猜**（§19）")
    print("  5. t=6.5s 工具箱被拔掉后，目标被**挂起**，不是被删除。")
    print("     urgency 加速上升、competence 掉得更狠。程序会标 error，活物会一直惦记着")
    print("  6. t=8.0s 主人在说完全无关的事，它答完之后**自己把那笔账提起来** ——")
    print("     这行 RECALL 就是'惦记'的行为出口")
    print("  7. t=11.0s 计算器接上了（器官纪元前进）—— 没人提醒它，它自己想起那笔旧账、")
    print("     自己去查、自己结账，拿到 465192，**自己纠正了自己之前那个 4000000**。")
    print("     触发它的不是时间，是**条件变了**：现在有比猜更靠谱的手段了")
    print("  8. 『熵』查不到，试了两次之后它转向问人 —— 兜底通路不是写死的，")
    print("     是它自己撞出来的")
    print("=" * 80)

    # ═══════════════ 观测仪 ═══════════════
    print()
    for line in ins.summary_lines():
        print(line)
    path = ins.write("store/observe_autonomy.html")
    print("-" * 80)
    print(f"观测仪报告已写出：{path}")
    print("  这个 demo 没有应答通路和待核实账本，所以那几条会标「本次没量」——")
    print("  那是诚实的：没量就是没量，不画 0 线。")
    print("=" * 80)
    life.bus.close()


if __name__ == "__main__":
    main()
