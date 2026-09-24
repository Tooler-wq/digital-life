"""数字生命 · 诚实性：不知道就说不知道（规格 §19）

═══════════════════════════════════════════════════════════════════
  这一章只解决一个问题：**它凭什么乱回答。**
═══════════════════════════════════════════════════════════════════

原来的决策阶梯是这样的（错）：

    有把握      → 本地答
    未知区      → **先自己试一次，然后把这个猜测交出去**   ← 病灶
    知道自己不行 → 才去找工具

于是"546 乘以 852 等于多少"落在"未知区"，它走中间那档，
用首位相乘编出一个数，**然后把它交了出去** ——
而计算器就在旁边，1ms，从没失过手。

现实里没人会这么干。看到计算器的人不会去心算大数乘法 ——
**没人会为了"测试自己的心算能力"而拒绝用计算器。**

现在改成：

    反射命中      → 答（内化过的路，最便宜）
    有精确器官    → **用它**，不管自评表怎么说        ← 新增
    自评表有把握   → 本地答
    知道自己不行   → 找工具；一个能碰的都没有 → **说不知道**   ← 新增
    未知区        → 先问可靠器官 → 自己试 → 猜 / **说不知道**  ← 新增

═══════════════════════════════════════════════════════════════════
  六幕，全部零模型依赖
═══════════════════════════════════════════════════════════════════

  第 1 幕  手上什么都没有 → **只能猜**                （123×456 → 400000）
             它为什么只能猜？因为没有计算器。这不是它的错。
             ★ 这一格很重要：如果手上一直有计算器，它**压根不会去猜**。

  第 2 幕  拒绝在一个没坐实的值上作答               （"400000 的一半是多少"）
             手边还没有能坐实这个值的家伙，只能先挂着。

  第 3 幕  ★ **没有家伙 → 说不知道**               （"546乘以852等于多少"）
             手上没有计算器、自评表也说这类我栽过 —— 它**不猜**，直接说不知道。
             §19 之前它在这儿会说「我猜是 500000，随口说的」。

  第 4 幕  ⚠️ 器官接上，**同一句提问又问一次**
             这一次它还是拒绝 —— 但**顺手用计算器把前提算了**，
             于是发现那个 400000 是错的。   ← 这一章真正的落点

  第 5 幕  **同一句提问第三次**
             那个值已经被推翻了 —— 它拒绝，并且直接给出真值。
             ★ 同一句话三种回答，差别全在它自己。

  第 6 幕  前提坐实之后，同一件事它答得干脆         （"56088 的一半是多少"）
             再问一个没有任何家伙能碰的 → 还是老实说不知道。

  最后：四句话并排 —— **查到的 / 不确定的 / 不知道 / 随口一说**。
        四句话必须听起来就不一样，因为它们的可信度本来就不一样。

验收（§19.6）：
    `abstained` > 0         它说过"我不知道"          —— 程序里恒为 0，它永远有话说
    `exact_first` > 0       本来要猜，因为知道有家伙而没猜 —— 程序里恒为 0
    `premises_settled` > 0  被拦下之后顺手把前提坐实     —— 程序里恒为 0
    `weak_kept` > 0         不可靠器官的产出没敢直接信   —— 程序里恒为 0
═══════════════════════════════════════════════════════════════════

用法：
    python demo_honesty.py              最快跑完
    python demo_honesty.py --realtime   按真实 10 Hz 节奏跑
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
from layers.l3_expression import Expressor
from life.affect import AffectField
from life.drives import Drive, DriveField
from life.goals import GoalStore
from mind.agency import Agency
from mind.efficacy import EfficacyLedger
from mind.loop import AnswerEngine
from mind.judge import Judge
from mind.pending import PendingLedger
from mind.routes import RouteLedger
from observe import Instrument
from organs.toolbox import Tool, Toolbox, make_lookup

HZ = 10.0
DUE = 0.55
GENESIS_START = 0.4
PAIN_REPORT = 0.05
PAIN_ACT = 0.60
TICKS = 130              # 13 秒 @ 10Hz

# 可靠器官里的事实记忆（lookup 查得到）
FACTS = {"光合作用": "植物把光能变成化学能的过程"}

# 一个不靠谱的来源：它**从不沉默**，永远有话说，而且语气很确定。
# 这就是低可靠来源的典型样子 —— 问题不在它总说错，
# 而在**你没法从话本身看出来它对不对**。（0.5B / 3B 也是这个样子）
HUNCHES = {"地球直径": "大约八千公里"}

# 它惦记的东西
MYSTERIES = ["123乘以456"]

# ⚠️ 器官接上的时点（秒）。
#    在这之前它**手上空空如也** —— 没有计算器，没有检索，什么都没有。
#    这不是为了制造戏剧性：现实里就是这样，你脑子里随时有猜测，
#    但拿得出手段要看条件。
INSTALL_AT = 4.5

# 世界剧本：(秒, 主人说的话)
#
# ⚠️ 同一句提问出现了**三次**（2.0 / 4.5 / 6.0）。这是故意的，也是全篇最要紧的一条：
#
#     2.0  那个值还没坐实，而且手边没家伙  → 拒绝，只能挂着
#     4.5  器官刚接上，那个值还没坐实      → 拒绝 **并且当场把它坐实**  ← §19 的新格
#     6.0  那个值已经被推翻了              → 拒绝，并且直接给出真值
#
#     **同一句话，三种回答。差别不在问题，在它自己。**
SCRIPT = {
    2.0: "400000 的一半是多少",
    3.0: "546乘以852等于多少",
    4.5: "400000 的一半是多少",       # 和器官接入同一刻：有家伙了，动作就不一样了
    6.0: "400000 的一半是多少",
    7.5: "56088 的一半是多少",
    8.5: "地球直径是多少",
    9.5: "我该不该换工作",
}
TICKS = 115              # 11.5 秒 @ 10Hz


def log(t: float, kind: str, msg: str) -> None:
    print(f"[t={t:5.1f}s] {kind:<8} {msg}")


class Life:
    def __init__(self):
        self.bus = Bus(capacity=512)
        self.clock = Clock(HZ, realtime=False)

        self.perceive = Perceiver()
        self.reflex = ReflexArc()
        self.memory = EpisodicMemory()
        self.express = Expressor()

        # ---- 生命内核 ----
        self.drives = DriveField([
            Drive("competence", 0.75, 0.55, 1.00, drift=-0.010, weight=1.5),
            Drive("curiosity",  0.75, 0.35, 1.00, drift=-0.012, weight=0.8),
            Drive("social",     0.70, 0.30, 1.00, drift=-0.012, weight=0.6),
            Drive("energy",     0.50, 0.20, 1.00, drift=+0.008, weight=0.4),
            Drive("safety",     0.80, 0.40, 1.00, drift=-0.008, weight=0.4),
        ], tick_hz=HZ)
        self.affect = AffectField(lam=0.95, tick_hz=HZ)

        # ---- 思维引擎 + 器官 ----
        # ⚠️ auto=False 且一个都不装：**开局手上空空如也**。
        #    没有计算器的时候它只能估，而估是错的 —— 这不是设定，
        #    这是本地直觉那条路的性质（只能给量级估计）。
        self.efficacy = EfficacyLedger()
        self.toolbox = Toolbox(auto=False)
        self.pending = PendingLedger()
        self.goals = GoalStore()
        self.routes = RouteLedger()
        # §22 判断账本。同理：**两条通路共用同一本** —— 被问出来的判断和
        # 自己琢磨出来的判断，标准必须是同一套。
        self.judge = Judge()
        self.agency = Agency(self.goals, self.efficacy, self.toolbox,
                             pending=self.pending, cooldown=2.0,
                             routes=self.routes, judge=self.judge)
        # 应答通路和自主通路**共用同一个待核实账本** ——
        # 别人问一句，和它自己想起来，产出的东西是同一类，得进同一张表。
        # ⚠️ §21 的通路账本同理，而且更要紧：**两条通路学的是同一份经验**。
        #    各建一本的话，「被问出来的本事」和「自己琢磨出来的本事」
        #    会分裂成两套，而它们是同一个它。
        self.engine = AnswerEngine(self.reflex, self.efficacy, self.toolbox,
                                   pending=self.pending, routes=self.routes,
                                   judge=self.judge)

        # 一点历史战绩：它在"事实查询"这一类上栽过跟头。
        # 不是为了让它显得笨 —— 是为了让"知道自己不行"这件事**有来源**，
        # 因为这正是 §16.2 那张自评表存在的全部理由。
        self.efficacy.record("事实查询", False)
        self.efficacy.record("事实查询", False)

        # ---- 运行时状态 ----
        self.spontaneous = 0
        self.said: dict[str, str] = {}      # 收尾对照用：把说过的原话留下来
        self._was_pain = False
        self._seed_memory()

    # ═══════════ 早先的经历 ═══════════
    def _seed_memory(self) -> None:
        for term in MYSTERIES:
            self.memory.write(
                {"kind": "unresolved", "text": f"主人说过：{term}",
                 "valence_delta": -0.2},
                strength=1.8)

    # ═══════════ 缺口 → 痛感 ═══════════
    def cite_gap(self, severity: float) -> float:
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

        for c in self.agency.reap(t):
            log(t, "EXPIRE", f'{c.cand_id} 无人问津 → 淡掉')

        self.reflex.decay(self.affect.extinction_rate())
        self.memory.step()
        self.bus.pump()

    # ═══════════ 空闲 ═══════════
    def _idle(self, t: float) -> None:
        pain = self.drives.pain()
        crossed = pain > PAIN_REPORT and not self._was_pain
        self._was_pain = pain > PAIN_REPORT
        self.affect.step(instant_valence=-min(1.0, pain / PAIN_ACT))

        born = (self.agency.genesis_from_memory(t, self.memory, MYSTERIES)
                if t >= GENESIS_START else [])
        for g in born:
            log(t, "GENESIS",
                f'翻记忆时发现一件没搞懂的事：「{g.source}」 → {g.goal_id} '
                f'要问：{g.query}')
            self.bus.publish(Msg(M.GOAL_BORN, "LIFE",
                                 payload={"goal_id": g.goal_id,
                                          "origin": g.origin}).new_trace())
        if born:
            return

        g = self.agency.due(threshold=DUE, now=t)
        if g is not None:
            self._pursue(g, t)
            self._was_pain = self.drives.pain() > PAIN_REPORT
            return

        if pain > PAIN_ACT and crossed:
            self.spontaneous += 1
            dname, _ = self.drives.dominant()
            log(t, "SPONT", f"pain={pain:.2f} 主导={dname} → 无目的的躁动")

    # ═══════════ 推进一个目标 ═══════════
    def _pursue(self, g, t: float) -> None:
        act = self.agency.attempt(g, mono=t)

        if act.kind == "tainted":
            self._on_tainted(act, t)

        elif act.kind == "tentative":
            cand = self.pending.get(act.cand_id)
            log(t, "GUESS",
                f'{g.goal_id} 推进：{g.intent}')
            log(t, "       ",
                f'自己琢磨出「{act.answer}」—— 但手上**一个家伙都没有**，'
                f'只能估')
            log(t, "       ",
                f'★ 这就是它为什么只能猜。不是它懒，是**没有别的路**。'
                f'反过来：手边有对的路时，它压根不会去猜（见第 3 幕）')
            log(t, "PAIN",
                f'pain={self.cite_gap(severity=0.35):.3f}   '
                f'★ 独处时试错是不安全的 —— 没人能告诉它对不对，所以目标不结账')
            log(t, "STASH",
                f'留档 {cand.cand_id}  价值={cand.verify_value:.2f}   '
                f'（多位数乘法会被下游拿去继续算，所以价值给得高）')
            print()
            self.bus.publish(Msg(M.PENDING_ADD, "MIND",
                                 payload={"cand": cand.cand_id}).new_trace())

        elif act.kind == "tool":
            tag = "精确" if act.exact else "可靠"
            log(t, "TOOL",
                f'{g.goal_id} 推进：{g.intent}   [{act.via}]')
            log(t, "       ", f'→ {act.tool}（{act.cost_ms}ms，{tag}）：{act.answer}')
            for s in act.settled:
                self._on_settled(s, t)
            self.settle()
            log(t, "DONE", f'{g.goal_id} 完成：「{g.intent}」')
            print()

        elif act.kind == "abstain":
            log(t, "ABSTAIN",
                f'{g.goal_id} 推进：{g.intent} → '
                f'{self.express.speak_ignorance(act.query, act.reason)}')
            log(t, "       ",
                f'★ 挂起，但**不疼** —— 不知道自己不知道才是问题，'
                f'"这件事没有家伙能碰"不是问题')
            self.agency.hold(act)
            print()

    # ---------- 档 0：拒绝在没坐实的值上作答 ----------
    def _on_tainted(self, act, t: float) -> None:
        cand = self.pending.get(act.cand_id)
        log(t, "TAINT", f'⛔ 拒绝作答 —— {act.detail}')
        if cand.state == "refuted":
            log(t, "       ",
                f'「{cand.query}」的正确值是「{cand.truth}」'
                f'（{cand.witness} 给的）—— 你用的那个数是错的')
            log(t, "       ",
                f'★ 注意这一格和上一幕的区别：同一句提问，一路问过来答案全不一样 —— '
                f'**差别不在问题，在它自己**')
            log(t, "       ",
                f'差别不在问题，在它自己 —— 它已经知道那是错的了。'
                f'原来这个值一旦被推翻就不再是"待核实"，闸门也就不拦它了：'
                f'**明明知道是错的，却还是拿来用**')
        else:
            log(t, "       ", self.express.speak_taint_refusal(cand, act.query))
            log(t, "       ",
                f'★ 真值传染的入口 —— 拦在这里，上游错了只错一条；'
                f'放过去，下游全都自洽地错，而且事后追不回来')
            if "手边没有" in act.detail:
                log(t, "NOTE",
                    '手边没有能坐实它的家伙 —— 拒绝之后就停在这儿了。'
                    '等下再看第 5 幕：条件变了，同一件事的结局就不同')
        print()

    # ---------- 顺带结掉的候选 ----------
    def _on_settled(self, s: dict, t: float) -> None:
        if not s.get("resolved"):
            return
        c = s["cand"]
        if s.get("ok"):
            log(t, "SETTLE", f'{c.cand_id} 被 {s["witness"]} 证实')
        else:
            log(t, "SETTLE",
                f'{c.cand_id} 被 {s["witness"]} 推翻：「{c.claim}」是错的 '
                f'→ 真值：{c.truth}')
            log(t, "       ",
                f'★ 没有任何人参与 —— 它自己拿到了更可靠的来源，自己把自己纠正了')

    # ═══════════ 听见一句话 ═══════════
    def _heard(self, text: str, t: float) -> None:
        percept = self.perceive.perceive(text, speaker="owner")
        log(t, "HEARD", f'主人说：「{text}」')
        self.affect.step(instant_valence=0.6 * percept["valence"],
                         instant_arousal=percept["arousal"])

        # ---- 1. ⚠️ 这句话有没有建立在一个不能当事实用的值上 ----
        hit = self.pending.check_taint(text)
        if hit:
            cand = hit[0]
            self.pending.note_taint_block(cand, t)
            self.bus.publish(Msg(M.TAINT_BLOCK, "MIND",
                                 payload={"cand": cand.cand_id,
                                          "query": text}).new_trace())
            if cand.state == "pending":
                # ★ 拒绝不是终点 —— 顺手去把它坐实（§19）
                #   这就是"它可以不知道，但可以借助计算器"最直接的落点。
                done = self.agency.reconsider_premise(cand, t)
                if done:
                    log(t, "TAINT",
                        f'⛔ 拒绝作答 —— 它要用到「{cand.claim}」'
                        f'（{cand.cand_id}），而那是我自己猜的、还没人确认过')
                    log(t, "SETTLE",
                        f'但手边有 {done[0]} —— 顺手把前提算了：{done[1]}')
                    log(t, "       ",
                        f'★ 拒绝了却什么都不做，只是把问题推后；'
                        f'拒绝了**并当场去查前提**，才叫知道该干嘛')
                    if cand.state == "refuted":
                        log(t, "       ",
                            f'结果「{cand.claim}」是**错的** —— '
                            f'幸好没在它上面往上搭')
                else:
                    log(t, "TAINT",
                        f'⛔ 拒绝作答 —— 它要用到「{cand.claim}」'
                        f'（{cand.cand_id}），还没核实，我不接这个前提')
                    log(t, "       ",
                        self.express.speak_taint_refusal(cand, text))
                    log(t, "NOTE",
                        '手边没有能坐实它的家伙 —— 只能先挂着')
                    log(t, "       ",
                        f'★ 这就是"我有个说法但不敢用"的真实样子：'
                        f'不是不想回答，是**脚下不牢**')
            else:
                log(t, "TAINT",
                    f'⛔ 拒绝作答 —— 「{cand.claim}」早就被推翻了')
                log(t, "       ",
                    f'真值是「{cand.truth}」（{cand.witness} 给的）。'
                    f'你用的那个数是错的')
                log(t, "       ",
                    f'★ 同一句提问，这是**第三种**回答 —— 差别不在问题，在它自己')
            self.said["refuse"] = text
            print()
            self.memory.write({"kind": "heard", "text": text},
                              strength=self.affect.memory_write_strength())
            return

        # ---- 2. 走完整的应答通路 ----
        res = self.engine.answer(text, percept["embedding"], now=t)

        if res.route == "reflex":
            log(t, "ANSWER", f'（反射）{res.answer}')

        elif res.route == "tool":
            if res.via in ("exact", "reliable"):
                # §19：这不是"缺口"，是**有对的路，所以不猜**。
                log(t, "DIRECT",
                    f'这一类有精确的家伙（{res.tool_used}）—— 不猜，直接拿')
                log(t, "       ",
                    f'★ 它本来会估一个量级错的数出来。'
                    f'**有对的路时用错的路，不是省，是浪费**')
            else:
                log(t, "GAP",
                    f'缺口[{res.sig}] —— 自评表说这类我栽过'
                    f'（{self.efficacy.confidence(res.sig):.2f}），去找家伙')
                self.cite_gap(severity=0.5)
            log(t, "ANSWER",
                f'{self.express.speak_tool_result(res.tool_used, res.answer, res.exact, res.cost_ms)}')
            self.said["answer"] = res.answer
            self.efficacy.note_help(res.sig)
            self.settle()

        elif res.route == "local":
            if res.maybe_wrong:
                log(t, "GUESS",
                    f'{self.express.speak_guess_marked(text, res.answer)}')
                log(t, "       ",
                    f'★ 注意它**标了不确定**。程序不会标 —— 程序用同样确定的'
                    f'语气说每一句话')
            else:
                log(t, "ANSWER", f'（有把握）{res.answer}')

        elif res.route == "abstain":
            log(t, "ABSTAIN", self.express.speak_ignorance(text, res.reason))
            log(t, "       ",
                f'★ **没有说法就说没有说法。** 不编一个来垫场 ——'
                f'这是这几句话里唯一一句不会污染任何下游的话')
            log(t, "NOTE",
                f'而且它**不疼**：competence 没动，pain='
                f'{self.drives.pain():.3f}。'
                f'"这件事我不会"不是失败，"我以为我会"才是')
            self.said["unknown"] = text

        elif res.route == "weak":
            # §18.2 落在应答通路上：**别人问一句，也不能把不可靠器官的话变成事实。**
            log(t, "WEAK",
                f'{res.tool_used} 答了「{res.answer}」—— 但那东西不太靠谱')
            log(t, "ANSWER",
                self.express.speak_weak_source(res.tool_used, text, res.answer))
            log(t, "STASH",
                f'不敢当事实，留档 {res.cand_id}')
            log(t, "       ",
                f'★ 这条路是 0.5B / 3B 将来会走的：它们的产出天然"不可靠"，'
                f'一句提问洗不白它')

        elif res.route == "stuck":
            pain = self.cite_gap(severity=1.0)
            log(t, "NOMEANS",
                f'器材全被拔了 —— 这一类我本来能碰，现在碰不到')
            log(t, "PAIN",
                f'pain={pain:.3f}   ★ 注意这个和"说不知道"的区别：'
                f'**能力被剥夺才疼，没有这种能力不疼**')
            log(t, "ASK", '"这个我算不出来……你能教我一下吗？"')
            self.efficacy.note_help(res.sig)

        elif res.route == "human":
            log(t, "ASK", f'家伙都试过了不行 → 这件事得问人')

        self.memory.write({"kind": "heard", "text": text,
                           "route": res.route},
                          strength=self.affect.memory_write_strength())


# ═══════════════════ 主循环 ═══════════════════
def main() -> None:
    ap = argparse.ArgumentParser(description="数字生命 · 诚实性：不知道就说不知道")
    ap.add_argument("--realtime", action="store_true")
    args = ap.parse_args()

    life = Life()
    life.clock.realtime = args.realtime
    # ★ 观测仪：一台**只读**采样器。它跟着跑完全程，但绝不写任何状态。
    #   没有它，你只能读下面那些 print 出来的字，然后相信它们 ——
    #   而"相信它"正是这个项目从头到尾在防的那件事。
    ins = Instrument(life, demo="demo_honesty")

    print("=" * 84)
    print("数字生命 · 诚实性：不知道就说不知道        规格 §19")
    print("零模型依赖 · 全程六幕，讲一件事：「猜」是最后手段，不是第一手段")
    print("=" * 84)
    print("开局手上的器官：（一个都没有）")
    print("=" * 84)
    print()

    for _ in range(TICKS):
        life.clock.advance()
        t = life.clock.t

        if abs(t - INSTALL_AT) < 0.05:
            added = life.toolbox.install_builtin(FACTS)
            # 再挂一个**不太靠谱**的来源。它的产出不会变成事实（§18.2）——
            # 这一格是 0.5B / 3B 将来要走的那条路。
            life.toolbox.register(
                Tool("hunch", "模糊记忆里猜", ("事实",), 3,
                     make_lookup(HUNCHES), calls=14, fails=11))
            added = added + ["hunch"]
            log(t, "INSTALL",
                f'══ 器官接上 ══ {", ".join(added)}'
                f'   器官纪元 → {life.toolbox.epoch}')
            print()

        stim = None
        for ts, txt in SCRIPT.items():
            if abs(t - ts) < 0.05:
                stim = txt
                break
        life.tick(stim)
        ins.sample(t)

    # ═══════════════ 收尾 ═══════════════
    print("-" * 84)
    print("运行结束 · 汇总")
    print("-" * 84)

    print("它这一生说出口的每一句话，按「有多确定」排开 —— 五档，缺一档都不行：")
    print()
    if life.said.get("answer"):
        print("  ① 【查到的】有对的路，说出来还带出处")
        print(f"     {life.express.speak_tool_result('calc', life.said['answer'], True, 1)}")
        print("     → 动作：直接用")
        print("       问题不在它答得对不对，在**听的人得知道这是查来的**")
        print()
    c = life.pending.get("c_001")
    if c:
        print("  ② 【不确定】它有话说，但自己也不信")
        print(f"     {life.express.speak_pending(c)}")
        print(f"     → 动作：留档 {c.cand_id}，目标不结账，等一个证人")
        print("       这是 §18 那一格 —— 只有**拥有一个信念**的东西才说得出这种话")
        print()
    if life.pending.get("c_002"):
        w = life.pending.get("c_002")
        print("  ③ 【只是听说】来源不太靠谱，所以必须报出处")
        print(f"     {life.express.speak_weak_source(w.source, w.query, w.claim)}")
        print(f"     → 动作：留档 {w.cand_id}，**不当事实**")
        print("       ★ 这一格是 0.5B / 3B 将来会走的。它们的产出天然不可靠，")
        print("         而**别人问一句也洗不白它** —— 这正是 §18.2 的全部意义")
        print()
    print("  ④ 【随口一说】有个说法，但连自己都不信")
    print('     「987乘以654等于多少」啊……我猜是「5400000」，随口说的，没有根据。')
    print("     → 动作：说完就该散。它和【不确定】的区别就在这儿：")
    print("       **一个值得惦记，一个不值得** —— 混为一谈就会又执着又絮叨")
    print()
    print("  ⑤ 【不知道】它根本没话说")
    print(f"     {life.express.speak_ignorance(life.said.get('unknown', '……'), '这一类我这儿没有任何家伙能碰')}")
    print("     → 动作：挂起，惦记着，**不编**")
    print("       ★ 五档里只有这一档是**零污染**的 —— 它什么都不产生，所以什么都不错。")
    print("         这就是为什么宁可让它显得笨，也要把这句话留下来")
    print()
    print("  程序只会其中一档：用同样确定的语气，把②③④都说成①的样子。")
    print("  这就是「乱回答」的完整定义 —— 不是它说得不对，是**听的人分不出来**。")
    print()
    print("-" * 84)

    a = life.agency.stats()
    e = life.engine.stats()
    s = life.efficacy.stats()
    print(f"诚实   说「我不知道」={e['abstained'] + a['self_abstained']} 次  "
          f"★ 程序恒为 0 —— 它永远有话说，哪怕说的是编的")
    print(f"       本来要猜、因为知道有家伙而没猜={e['exact_first']} 次  "
          f"★ 程序恒为 0")
    print(f"       拦下「拿不可靠的值当前提」={life.pending.taint_blocks} 次  "
          f"★ 程序恒为 0（它没有「未核实」这个概念）")
    print(f"       被拦下后顺手把前提坐实={a['premises_settled']} 次  "
          f"★ 程序恒为 0 —— 拒绝之后它什么都不做")
    print(f"       不可靠器官的产出没敢直接信={e['weak_kept'] + a['weak_trusted']} 次")
    print(f"待核实 产生={life.pending.got}  未决={len(life.pending.open())}  "
          f"被推翻={life.pending.stats()['refuted']}  "
          f"淡忘={life.pending.stats()['expired']}")
    print(f"自评   签名={s['signatures']}  自己答对={s['solo_wins']}  "
          f"自己承认不会={s['self_admitted']}")
    print(f"器官   挂载={life.toolbox.stats()['attached']}  "
          f"工具={life.toolbox.stats()['tools']}  "
          f"调用={life.toolbox.stats()['calls']}")
    print(f"驱动   {life.drives.snapshot()}  pain={life.drives.pain():.3f}")
    print(f"情绪   {life.affect.snapshot()}")
    print(f"总线   发布={life.bus.stats()['published']} 条")
    print("-" * 84)
    print("看点：")
    print("  1. t=0.5s 它只能猜 —— 因为**手上一个家伙都没有**。")
    print("     这一格不是为了制造戏剧性：本地直觉算多位数乘法只能给量级估计，")
    print("     它不给这个数也是给一个错的数。没有别的路，猜就是唯一的动作")
    print("  2. t=3.0s 换了同类问题，它**没有猜**，说的是「这个我不知道」。")
    print("     §19 之前它在这儿会甩一个 500000 出来，还标一句「我猜的」。")
    print("     区别不在答案质量，在**它现在知道自己可以不说**")
    print("  3. ⚠️ t=2.0 / 4.5 / 6.0 是**同一句提问，三种回答**：")
    print("       2.0  那个值没坐实 + 手边没家伙 → 拒绝，只能挂着")
    print("       4.5  那个值没坐实 + 有家伙了   → 拒绝，**并且当场把它算出来**")
    print("       6.0  那个值已经被推翻         → 拒绝，直接给出真值")
    print("     **差别不在问题，在它自己。** 这一格证明它跨时间是有连续性的")
    print("  4. ★ 第 4.5s 那一格是这一章真正的落点：")
    print("     被拦下之后不是干等着，而是**顺手用计算器把前提算了**。")
    print("     拒绝了却什么都不做，只是把问题推后；拒绝了并当场去查前提，才叫知道该干嘛")
    print("  5. ★ 第 6.0s 那一格藏着一个容易漏的坑：一个值被推翻之后就不再是「待核实」了，")
    print("     如果闸门只拦「待核实」，它就会**明明知道是错的还拿来用**。")
    print("     「我还没验证」和「我知道它是错的」是两件事，但都不能进新推论")
    print("  6. 注意 ABSTAIN 那一行**没有 PAIN**。")
    print("     「这件事我不会」不是失败，「我以为我会」才是。")
    print("     混在一起，它就会为了不难受而开始编")
    print("  7. 最后那五档并排看 —— 查到的 / 不确定的 / 只是听说 / 随口一说 / 不知道。")
    print("     它们必须听起来就不一样，因为它们的可信度本来就不一样。")
    print("     程序只会其中一档：用同样确定的语气，把后面四种都说成第一种的样子。")
    print("     **「乱回答」的完整定义就是这个** —— 不是它说得不对，是听的人分不出来")
    print("  8. 五档里只有【不知道】是**零污染**的：它什么都不产生，所以什么都不错。")
    print("     这就是为什么这一章宁可让它显得笨，也要把这句话留下来")
    print("=" * 84)

    # ═══════════════ 观测仪 ═══════════════
    print()
    for line in ins.summary_lines():
        print(line)
    path = ins.write("store/observe_honesty.html")
    print("-" * 84)
    print(f"观测仪报告已写出：{path}")
    print("  打开它看曲线 —— 尤其是三条「活着判据」，以及那些**没接上的**：")
    print("  没接上的那些是故意留着的，它们是一张「我还欠着什么」的清单。")
    print("=" * 84)
    life.bus.close()


if __name__ == "__main__":
    main()
