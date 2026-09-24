"""数字生命 · 待核实候选的验证（规格 §18）

═══════════════════════════════════════════════════════════════════
  §17 留下了四件事没做完，这是第三件
═══════════════════════════════════════════════════════════════════

§17 说独处时试出来的答案"标为待核实、目标不结账"。这句话是对的，
但它只说了**不许做什么**，没说**接下来做什么** ——
于是那个答案躺在 goal.resolution 里，再也没人管。

这一章补上出口。要看清的东西有四个：

  第 1 幕  一个没验证的答案，|  它猜 123×456 = 400000（错）。
           会挡住别的事      |  这时有人问"400000 的一半是多少" ——
                             |  它**拒绝作答**。见下面的"真值传染"。

  第 2 幕  什么时候开口     |  顺语境提（自然）vs 憋不住硬提（生硬）。
                             |  还有：提了没人理，会怎样。

  第 3 幕  三条结案通路     |  ① 人否定 → 扣我自己的分
                             |  ② 人确认 → 但那是器官说的，**不给我加分**
                             |  ③ 更可靠的器官推翻它

  第 4 幕  遗忘             |  没人问、没机会说的那条，自己淡掉 ——
                             |  忘的不是事实，是"不确定"这个状态本身。

验收标准（§18.7）三条：
    `taint_blocks > 0`    —— 拦下过"拿未核实值当前提"（程序恒为 0）
    `contextual_ratio`    —— 主动开口里"顺话头"的占比（生硬的不该占多数）
    `refuted/verified/expired` 三种结案都出现过

跑法：
    python demo_verify.py              最快跑完
    python demo_verify.py --realtime   按真实 10 Hz 节奏跑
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
from mind.pending import PendingLedger
from organs.toolbox import Tool, Toolbox, make_lookup

HZ = 10.0
PAIN_ACT = 0.60
DUE = 0.55
GENESIS_START = 2.0
PAIN_REPORT = 0.05

# 它脑子里那个"总觉得差不多"的东西给的答案 —— 注意它**从不沉默**，
# 永远有话说，而且语气很确定。这就是不可靠来源的典型样子（小模型也是）。
#
# ⚠️ 注意这两条**都是错的**。这是故意的：不可靠的来源的问题不在于
#    它总说错，而在于**你没法从话本身看出来它对不对**。
HUNCHES = {
    "量子纠缠": "一种通信方式",
    "水的沸点": "一百二十度",
}

# 可靠器官里的事实记忆
FACTS = {
    "量子纠缠": "两个粒子的状态互相关联的现象",
    "水的沸点": "标准大气压下一百摄氏度",
}

# 主人早先提过、它当时没搞懂的东西 —— 都在情景记忆里
MYSTERIES = ["123乘以456", "量子纠缠", "水的沸点"]

# 「可靠器官」接上的时点（秒）。在那之前它只有一个不太靠谱的直觉器官。
ATTACH_AT = 17.0

# 世界剧本：(秒, 主人说的话)
#
# ⚠️ 注意 t=6.0 —— 那是全篇最关键的一句话：它**不是提问**，
#    它是一个把未核实的值当成了前提的提问。
SCRIPT = {
    6.0: "400000 的一半是多少",
    7.2: "我们刚才是不是在说 123 乘以 456 来着",
    8.0: "不对，是 56088",
    13.0: "今天天气不错",
    15.5: "嗯",
    16.2: "算了",
}
TICKS = 200

# ---- 判断上一句话是不是在回答它（一次字符串扫描，不是一次推理）----
# ⚠️ 顺序要紧：先判否定再判肯定（"不对"里也含"对"）
_DENY = ("不对", "不是这样", "错了", "弄错", "没对", "说错", "不是")
_AFFIRM = ("对", "是的", "没错", "正确", "对呀")
_ANSWER_MAXLEN = 18      # 长句子不是在回答你，是在说别的


def classify_reply(text: str) -> str:
    """上一句是不是在回答它提的那个问题。返回 answer_deny / answer_ok / none"""
    t = (text or "").strip()
    if len(t) > _ANSWER_MAXLEN:
        return "none"            # ← 太长的一律不当回答。人说话不是每句都在应你
    for k in _DENY:
        if k in t:
            return "answer_deny"
    for k in _AFFIRM:
        if k in t:
            return "answer_ok"
    return "none"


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
        # ⚠️ auto=False：一开始**只有**一个不太靠谱的直觉器官。
        #    不可靠的猜测一直在（它不用外挂），可靠的查证要等条件。
        self.efficacy = EfficacyLedger()
        self.toolbox = Toolbox(auto=False)
        # calls/fails 是它过去的战绩：用过 14 次、错了 11 次 → 可靠度 25%。
        # 这个数不能设得太靠近阈值 —— 否则它答对一次就"变可信"了，
        # 而"我这次答对了所以我这次可信"恰恰是循环论证（见 agency.attempt）。
        self.toolbox.register(
            Tool("hunch", "模糊记忆里猜", ("事实", "什么"), 3,
                 make_lookup(HUNCHES), calls=14, fails=11))
        self.pending = PendingLedger()
        self.goals = GoalStore()
        self.agency = Agency(self.goals, self.efficacy, self.toolbox,
                             pending=self.pending, cooldown=2.0)

        # ---- 运行时状态 ----
        self.spontaneous = 0
        self.awaiting = None          # 上一次开口求核实的是哪条（等回应）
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

        # ---- 遗忘：没人问、没机会说的，自己淡掉 ----
        for c in self.agency.reap(t):
            log(t, "EXPIRE",
                f'{c.cand_id} 无人问津 {self.pending.age(c, t):.1f}s '
                f'→ 淡掉')
            log(t, "       ",
                f'★ 忘掉的不是那条"事实"，是**它自己那个不确定** —— '
                f'人从没关心过这件事，就没有理由一直挂着')
            g = self.goals.get(c.goal_id)
            if g:
                log(t, "QUIET",
                    f'连"惦记"也一起放下了：{g.goal_id} urgency → '
                    f'{g.urgency:.2f}（{g.blocked_reason}）')
                log(t, "       ",
                    f'★ 这一步不做，就会变成：猜 → 忘 → 立刻重猜同一个东西 —— '
                    f'看着很努力，一步都没走')
            self.bus.publish(Msg(M.PENDING_EXPIRE, "MIND",
                                 payload={"cand": c.cand_id}).new_trace())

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

    # ═══════════ 推进一个目标（全程查表，一次模型都不碰） ═══════════
    def _pursue(self, g, t: float) -> None:
        log(t, "PURSUE", f'{g.goal_id} 推进：{g.intent}')
        act = self.agency.attempt(g, mono=t)

        if act.kind == "tainted":
            self._on_tainted(act, t)
        elif act.kind == "tentative":
            self._on_tentative(act, t)
        elif act.kind == "weak":
            self._on_weak(act, t)
        elif act.kind == "admit":
            log(t, "ADMIT", act.detail)
            self.cite_gap(severity=0.45)
        elif act.kind == "tool":
            tool = self.toolbox.get(act.tool)
            log(t, "TOOL",
                f'{act.detail} → {act.answer}   '
                f'★ 采信（{tool.name} 可靠度 {tool.reliability:.0%}）')
            for s in act.settled:
                self._on_settled(s, t)
            self.settle()
            log(t, "DONE", f'{g.goal_id} 完成：「{g.intent}」')
            print()
        elif act.kind == "blocked":
            pain = self.cite_gap(severity=1.0)
            log(t, "NOMEANS",
                f'没有任何器官能处理「{act.sig}」这一类 '
                f'（现有器官：{", ".join(t_.name for t_ in self.toolbox.tools)}）')
            log(t, "PAIN",
                f'competence {self.drives.snapshot()["competence"]:.2f} '
                f'→ pain={pain:.3f}   ★ 想弄明白，但手上没有任何办法')
            self.agency.hold(act)
            g2 = self.goals.get(g.goal_id)
            log(t, "HOLD",
                f'{g.goal_id} 挂起 —— 而且**不再重试**：'
                f'除非有新的器官接上（器官纪元={self.toolbox.epoch}）')
            self.memory.write({"kind": "unfinished", "goal_id": g.goal_id,
                               "intent": g.intent, "query": g.query},
                              strength=1.8)
            self.bus.publish(Msg(M.GOAL_BLOCKED, "MIND",
                                 payload={"goal_id": g.goal_id}).new_trace())
            print()

    # ---------- 档 0：拒绝在未核实的前提上作答（§18.3）----------
    def _on_tainted(self, act, t: float) -> None:
        cand = self.pending.get(act.cand_id)
        pain = self.cite_gap(severity=0.60)
        log(t, "TAINT",
            f'⛔ 拒绝作答 —— 这个问题要用到「{cand.claim}」，'
            f'而它（{cand.cand_id}）还没被核实')
        log(t, "       ", self.express.speak_taint_refusal(cand, act.query))
        log(t, "       ",
            f'★ 程序会把 400000 当变量直接算下去，返回 200000。'
            f'它拒绝 —— 因为接受被污染的前提**不可恢复**')
        log(t, "       ",
            f'★ 但被依赖是个信号：这件事从"我自己瞎想"升级成"得坐实"，'
            f'价值 {cand.verify_value:.2f} → 1.00（以后不会再被遗忘）')
        log(t, "PAIN", f'pain={pain:.3f}   ★ 答不上来，而且是自己的原因')
        self.bus.publish(Msg(M.TAINT_BLOCK, "MIND",
                             payload={"cand": cand.cand_id,
                                      "query": act.query}).new_trace())
        print()

    # ---------- 独处时的猜测 → 留档，不是当结论 ----------
    def _on_tentative(self, act, t: float) -> None:
        cand = self.pending.get(act.cand_id)
        pain = self.cite_gap(severity=0.45)
        log(t, "GUESS", f'「{act.query}」→ 自己琢磨出「{act.answer}」')
        log(t, "       ",
            f'★ 独处，没人能验证 → **留档 {cand.cand_id}，目标不结账**')
        log(t, "       ",
            f'（§17 停在这一步就没了 —— 留档之后呢？就是这个问题的正文）')
        log(t, "PAIN", f'pain={pain:.3f}   不确定本身就不舒服')
        self.bus.publish(Msg(M.PENDING_ADD, "MIND",
                             payload={"cand": cand.cand_id,
                                      "claim": cand.claim,
                                      "origin": cand.origin}).new_trace())

    # ---------- 低可靠器官的产出 → 同样留档 ----------
    def _on_weak(self, act, t: float) -> None:
        cand = self.pending.get(act.cand_id)
        tool = self.toolbox.get(act.tool)
        log(t, "WEAK",
            f'{tool.name}（{act.cost_ms}ms）答了「{act.answer}」，'
            f'但它失手过 {tool.fails} 次、可靠度只有 {tool.reliability:.0%}')
        log(t, "       ",
            f'★ 器官的权威不是全有全无的 → 留档 {cand.cand_id}，不当事实')
        log(t, "       ",
            f'★ 这一格就是 0.5B / 3B 将来要走的路：**它们的产出天然是待核实**')
        self.bus.publish(Msg(M.PENDING_ADD, "MIND",
                             payload={"cand": cand.cand_id,
                                      "claim": cand.claim,
                                      "origin": cand.origin,
                                      "organ": act.tool}).new_trace())
        print()

    # ---------- 可靠器官顺带结掉的候选 ----------
    def _on_settled(self, s: dict, t: float) -> None:
        c = s["cand"]
        if s["ok"]:
            log(t, "SETTLE", f'{c.cand_id} 被 {s["witness"]} 确认 → 升格')
        else:
            log(t, "SETTLE",
                f'{c.cand_id} 被 {s["witness"]} 推翻：「{c.claim}」是错的'
                f' → 真值：{s["truth"]}')
            log(t, "       ",
                f'★ 没有任何人参与 —— 它自己拿到了更可靠的来源，'
                f'自己把自己纠正了')
        if s.get("weak_organ"):
            self.toolbox.demote(s["weak_organ"])
            w = self.toolbox.get(s["weak_organ"])
            log(t, "       ",
                f'（{w.name} 的可靠度降到 {w.reliability:.0%} —— 记在**它自己**的账上，'
                f'内核的自评表不动，§16.2）')
        self.bus.publish(Msg(M.VERIFY_RESULT, "MIND",
                             payload={"cand": c.cand_id,
                                      "ok": s["ok"],
                                      "witness": s["witness"]}).new_trace())

    # ═══════════ 听见一句话 ═══════════
    def _heard(self, text: str, t: float) -> None:
        percept = self.perceive.perceive(text, speaker="owner")
        log(t, "HEARD", f'主人说：「{text}」')
        self.affect.step(instant_valence=0.6 * percept["valence"],
                         instant_arousal=percept["arousal"])

        # ---- 1. 先结算上一次开口：这句话是在回答我吗 ----
        self._settle_awaiting(text, t)

        # ---- 2. ⚠️ 这句话有没有建立在未核实的东西上 ----
        hit = self.pending.check_taint(text)
        if hit:
            pain = self.cite_gap(severity=0.60)
            self.pending.note_taint_block(hit[0], t)
            log(t, "TAINT",
                f'⛔ 主人的这句话要用到「{hit[0].claim}」（{hit[0].cand_id}，'
                f'还没核实）→ 不接这个前提')
            log(t, "       ",
                f'★ 这是真值传染的入口 —— 拦在这里，上游错了只错一条；'
                f'放过去，下游全都自洽地错')
            log(t, "PAIN", f'pain={pain:.3f}')
            self.bus.publish(Msg(M.TAINT_BLOCK, "MIND",
                                 payload={"cand": hit[0].cand_id,
                                          "query": text}).new_trace())

        self.memory.write({"kind": "heard", "text": text,
                           "valence_delta": percept["valence"]},
                          strength=self.affect.memory_write_strength())

        # ---- 3. 轮到我说话了吗：三重门 ----
        self._maybe_speak(text, t)

    # ---------- 结算上一次开口 ----------
    def _settle_awaiting(self, text: str, t: float) -> None:
        c = self.awaiting
        if c is None:
            return
        verdict = classify_reply(text)
        if verdict == "none":
            # ⚠️ "没人接"不是收不到信号，是**下一个人开口时话头没对上**。
            if c.is_pending:
                self.pending.note_ignored(c)
                log(t, "IGNORED",
                    f'{c.cand_id} 提了没人接 → 这件事在它心里变轻了'
                    f'（价值 → {c.verify_value:.2f}）')
                log(t, "       ",
                    f'★ 执着和絮叨的区别就在这：执着的人越来越不安，'
                    f'絮叨的人只是重复')
            self.awaiting = None
            return

        ok = (verdict == "answer_ok")
        self.awaiting = None
        s = self.pending.verify(c.cand_id, ok, t, witness="owner",
                                truth="" if ok else text)
        if not s.get("resolved"):
            return
        cand = s["cand"]
        if ok:
            log(t, "VERIFY",
                f'{cand.cand_id} 被主人确认 → 升格为可信')
            log(t, "       ",
                f'★ 但这条说法是 {cand.source or "hunch"} 给的，不是它自己答的 —— '
                f'所以**自评表不动**（§16.2 铁律的延续）')
            self.drives.nudge("competence", +0.10)
            self.affect.step(instant_valence=+0.25)
        else:
            log(t, "VERIFY",
                f'{cand.cand_id} 被主人否定：「{cand.claim}」是错的')
            if s["touches_efficacy"]:
                before = self.efficacy.confidence(cand.sig)
                self.efficacy.record(cand.sig, False)
                after = self.efficacy.confidence(cand.sig)
                log(t, "       ",
                    f'★ 这是**它自己**答的 → 自评表 [{cand.sig}] '
                    f'{before:.2f} → {after:.2f}（扣我自己的分）')
            self.cite_gap(severity=0.55)
            if s["derive_intent"]:
                g2 = self.goals.add(s["derive_intent"], urgency=0.50,
                                    rate=0.030, origin="derived",
                                    query=cand.query, source=cand.cand_id)
                log(t, "DERIVE",
                    f'被否定不只是删掉 —— 派生 {g2.goal_id}「{g2.intent}」')
                log(t, "       ",
                    f'★ 它现在知道自己错了，于是多了一个「到底该怎么算」的追索')
        self.bus.publish(Msg(M.VERIFY_RESULT, "MIND",
                             payload={"cand": cand.cand_id, "ok": ok,
                                      "witness": "owner"}).new_trace())
        print()

    # ---------- 三重门 ----------
    def _maybe_speak(self, text: str, t: float) -> None:
        cand, mode = self.pending.pick(text, t, someone_here=True,
                                       channel_free=True)
        if cand is None:
            return
        self.pending.note_brought(cand, t, mode)
        self.awaiting = cand
        tag = {"contextual": "顺着话头提（自然）",
               "overdue": "憋不住硬提（生硬）"}[mode]
        log(t, "ASKSELF",
            f'轮到它说话了 → 主动提一件没核实的事   [{tag}]')
        log(t, "SPEAK ", self.express.speak_pending(cand))
        log(t, "       ",
            f'★ 注意句式：不是"400000 对吗"，是"我觉得是 400000，'
            f'但没人跟我说过对不对"')
        log(t, "       ",
            f'★ 前者是求确认，后者是**拥有一个信念并承认它不确定** —— '
            f'这需要自我模型（§9.3）')
        self.bus.publish(Msg(M.VERIFY_ASK, "MIND",
                             payload={"cand": cand.cand_id,
                                      "mode": mode,
                                      "urge": round(self.pending.urge(cand, t), 2)}
                             ).new_trace())
        print()


# ═══════════════════ 主循环 ═══════════════════
def main() -> None:
    ap = argparse.ArgumentParser(description="数字生命 · 待核实候选的验证演示")
    ap.add_argument("--realtime", action="store_true")
    args = ap.parse_args()

    life = Life()
    life.clock.realtime = args.realtime

    print("=" * 84)
    print("数字生命 · 待核实候选的验证        规格 §18")
    print("零模型依赖 · 「要不要验证」这个判断从不经过任何模型")
    print("=" * 84)
    print(f"起始器官：{', '.join(t.name for t in life.toolbox.tools)}"
          f"（可靠度 {life.toolbox.tools[0].reliability:.0%} —— 不太靠谱）")
    print()

    for _ in range(TICKS):
        life.clock.advance()
        t = life.clock.t
        if abs(t - ATTACH_AT) < 0.05:
            life.toolbox.install_builtin(FACTS)
            log(t, "ATTACH",
                f'══ 可靠器官接上 ══ {", ".join(x.name for x in life.toolbox.tools)}'
                f'   器官纪元 → {life.toolbox.epoch}')
            print()
        stim = None
        for ts, txt in SCRIPT.items():
            if abs(t - ts) < 0.05:
                stim = txt
                break
        life.tick(stim)

    # ═══════════════ 收尾 ═══════════════
    t = life.clock.t
    print("-" * 84)
    print("运行结束 · 汇总")
    print("-" * 84)
    print("待核实账本（它这一生拿不准过的每一件事）：")
    for row in life.pending.dump():
        print("  " + row)
    print()
    print("能力自评表（**只记它自己答的结果**）：")
    for row in life.efficacy.dump():
        print("  " + row)
    print()
    print("器官（各自记账，不混进自评表）：")
    for row in life.toolbox.dump():
        print("  " + row)
    print()
    p = life.pending.stats(t)
    a = life.agency.stats()
    s = life.efficacy.stats()
    g = life.goals.stats()
    print(f"待核实 产生={p['got']}  未决={p['pending']}  "
          f"★ 人确认={p['verified']}  被推翻={p['refuted']}  淡忘={p['expired']}")
    print(f"       ★ 拦下污染前提={p['taint_blocks']} 次"
          f"（程序恒为 0 —— 它没有「未核实」这个概念）")
    print(f"       主动开口={p['brings']} 次  "
          f"顺语境={p['contextual']} / 硬提={p['overdue']}  "
          f"→ '自然'占比={p['contextual_ratio']:.0%}"
          f"（这个数太低说明它没有说话的时机）")
    print(f"       最久未决={p['max_staleness']:.1f}s")
    print()
    print(f"自主   行动={a['acts']} 次  留档待核实={a['tentative_kept']} 次  "
          f"低可靠器官没敢直接信={a['weak_trusted']} 次")
    print(f"       可靠器官调用={a['self_initiated_tools']} 次  "
          f"没有任何办法={a['blocked_acts']} 次  "
          f"目标推进时拦下污染={a['taint_blocks']} 次")
    print(f"自评   签名={s['signatures']}  自己答对={s['solo_wins']}  "
          f"→ 它答错扣了自己的分，但 **hunch 答错没算在它头上**")
    print(f"目标   未结={g['open']}  挂起={g['blocked']}  完成={g['done']}  "
          f"来源分布={g['by_origin']}")
    print(f"驱力   {life.drives.snapshot()}  pain={life.drives.pain():.3f}")
    print(f"情绪   {life.affect.snapshot()}")
    print(f"总线   发布={life.bus.stats()['published']} 条")
    print("-" * 84)
    print("看点：")
    print("  1. t=6.0 主人问「400000 的一半是多少」—— 这不是难题，它却拒绝了。")
    print("     因为 400000 是它自己猜的、没人验证过。**接受被污染的前提不可恢复**：")
    print("     错值本身只是一条脏数据，但它一旦成为前提，污染会沿推论链一直传下去，")
    print("     而且下游看起来全都自洽 —— 事后追不回来")
    print("  2. t=7.2 主人提到 123 乘以 456，它顺着话头把自己那个猜测提了出来 ——")
    print("     这是 contextual。t=13.0 主人说无关的话，它却憋不住把量子纠缠那件事")
    print("     提了出来 —— 这是 overdue。两个触发的气质完全不同")
    print("  3. t=15.5 提了没人接。**被忽略不是空操作**：那件事在它心里变轻了（0.35→0.26），")
    print("     但它还在，t=16.2 又提了一次。执着是越来越不安，絮叨才只是重复")
    print("  4. 三种结案都出现了，而且每一个都在争同一个问题的答案：")
    print("       c_001 它自己猜的  → 人否定 → 自评表扣我自己的分，并派生一个追索目标")
    print("       c_002 hunch 说的   → 被 lookup 推翻 → **只扣 hunch 的账，自评表不动**")
    print("       c_003 谁都没问过   → 淡忘")
    print("     c_002 和 c_003 的对比就是 §16.2 那条铁律：器官错了是器官的问题，")
    print("     不是我的。反过来，器官对了也不给我加分")
    print("  5. t=15.9 「水的沸点」那条淡掉时，**惦记也一起放下了** ——")
    print("     这一步漏掉就会出现：猜 → 忘 → 立刻重猜同一个东西。看着很努力，一步没走")
    print("  6. t=17.0 可靠器官接上后它**重新去动了那件挂着的旧账**。它本来有一个候选，")
    print("     不该重复推进 —— 变的是条件：有了更可靠的手段（器官纪元变了）")
    print("=" * 84)
    life.bus.close()


if __name__ == "__main__":
    main()
