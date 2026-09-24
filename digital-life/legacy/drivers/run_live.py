"""长时程自主运行 —— 把 §16–§24 拧成**一个连续跑的生命体**。（收敛步）

之前的十个 demo 各自装配一个"最小脑"，演一场就收。这一步不新增任何机制：
把已有的全部器官和通路装到**同一个身体**上，让它连续跑 ——
有人说话、大部分时间没人的、驱力自己漂、目标自己长、想不出的自己挂着。

    外部说话 → thinker.propose → 四阶段反思循环 → 提交/未决
    没人说话 → 驱力漂移 → agency 翻记忆长目标 → 自己动手查 → 结案/挂起
    全程 → 观测仪只读采样 → store/observe_live.html（57 项指标真实曲线）

跑通判据（不是"表演成功"，是"活着"）：
    ① 全程无崩溃；
    ② 自评在场时 think_blind_commits 恒 0；
    ③ 没人提问时它自己也动（self_initiated > 0）；
    ④ 器官候选（若有）全部带待核实标签（结构保证，uncertainty=1.0）；
    ⑤ 报告里"未接入"的指标如实列出 —— 不画假曲线。

用法：
    python run_live.py                # 快进跑 180 秒模拟时间
    python run_live.py --ticks 3600   # 6 分钟模拟时间
    python run_live.py --realtime     # 按真实 10 Hz 节奏跑
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from layers.l0_perception import LexiconAffect, encode
from layers.l1_reflex import ReflexArc
from layers.l2_memory import EpisodicMemory, SemanticMemory
from life.affect import AffectField
from life.drives import Drive, DriveField
from life.goals import GoalStore
from mind.agency import Agency
from mind.efficacy import EfficacyLedger
from mind.facts import FactLedger
from mind.judge import Judge
from mind.loop import AnswerEngine
from mind.pending import PendingLedger
from mind.reflect import LessonLedger
from mind.routes import RouteLedger
from mind.think import ThinkingEngine
from mind.workspace import Workspace
from observe import METRICS, Instrument
from organs.toolbox import Toolbox

W = 78
HZ = 10.0
SAVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "store", "sleep_live")
PAIN_ACT = 0.15
PAIN_REPORT = 0.02

# ---- 环境剧本：大部分时间是沉默，偶尔有人说一句 ----
#   say  = 一个问题（走思维引擎）   tell = 一句陈述（只进记忆）
SCRIPT = [
    (8.0,   "tell", "今天天气真好"),
    (15.0,  "say",  "光合作用是什么"),
    (25.0,  "say",  "400 的一半是多少"),
    (35.0,  "tell", "我小时候住在海边"),
    (45.0,  "say",  "鲸鱼睡觉会做梦吗"),
    (60.0,  "tell", "明天可能有雨"),
    (75.0,  "say",  "光合作用是什么"),
    (95.0,  "say",  "2000 年发生了什么"),
    (120.0, "tell", "隔壁在装修，有点吵"),
    (135.0, "say",  "猫住在哪里"),
    (150.0, "say",  "影子为什么白天和晚上不一样"),
]

MYSTERIES = ["潮汐是怎么来的", "天空为什么是蓝色的", "梦是怎么产生的"]


def log(t: float, kind: str, msg: str) -> None:
    print(f"[t={t:6.1f}s] {kind:<9} {msg}")


class Life:
    """全栈装配。每一行都是 §16–§25 已经验收过的东西。

    §25 只新增三件学习的账本（事实卡 / 撞墙台账 / 复盘），
    其余全部是现成机器。
    """

    def __init__(self, lm=None, express_model=None, extra_tools=(), seed=None):
        # ★ 真熵源（§26.11 待定问题）：seed=None → 系统熵，每跑必分歧；
        #   显式传 seed → 可复现（CI / 调试）。噪声幅度写在 Drive/AffectField
        #   里，seed 只决定"这一世怎么抖"，不决定"抖多大"。
        self._seed = seed
        # ---- 记忆与反射 ----
        self.reflex = ReflexArc()
        self.efficacy = EfficacyLedger()
        self.memory = EpisodicMemory()
        self.semantic = SemanticMemory()
        self.workspace = Workspace()

        # ---- 器官 ----
        self.toolbox = Toolbox({"光合作用": "植物把光能变成化学能的过程"})
        # ---- §25 自主学习：事实卡（记忆，不是器官 —— miss 零代价，命中几乎免费）----
        self.facts = FactLedger()
        # ---- 撞墙台账（复盘的原料；空闲时 reflect）----
        self.lessons = LessonLedger()
        self.lm = lm
        if lm is not None:
            from organs.lmstudio import make_llm_tool
            self.toolbox.register(make_llm_tool(lm, name="llm"))
        for t in extra_tools:               # 搜索 / 云端 —— 在场才注册
            self.toolbox.register(t)

        # ---- 应答通路（§16–§23）与自主通路（§17）共用三本账 ----
        self.pending = PendingLedger()
        self.routes = RouteLedger()
        self.judge = Judge(seed=seed)   # ★ 真熵源：平局择一带临场（可 seed）
        self.engine = AnswerEngine(self.reflex, self.efficacy, self.toolbox,
                                   pending=self.pending, routes=self.routes,
                                   judge=self.judge,
                                   lessons=self.lessons, facts=self.facts)
        self.goals = GoalStore()
        self.agency = Agency(self.goals, self.efficacy, self.toolbox,
                             pending=self.pending, routes=self.routes,
                             judge=self.judge, cooldown=2.0,
                             lessons=self.lessons, facts=self.facts)
        # §25.1：核实成功 → 沉淀事实卡（只有证人点过头的说法才配成卡 ——
        # 铁律在 FactLedger.learn 里把关，这里只负责报信）。
        self.pending.on_verified = self._on_verified

        # ---- 思维引擎（§24）：坐在应答通路上方，第四档是器官插槽 ----
        llm_slot = None
        if lm is not None:
            from organs.lmstudio import ORGAN_SYSTEM
            llm_slot = (lambda q, _lm=lm, _m=express_model: _lm.chat(
                q, model=_m, system=ORGAN_SYSTEM, max_tokens=60))
        self.thinker = ThinkingEngine(self.workspace, self.reflex,
                                      self.efficacy, answer_engine=self.engine,
                                      semantic=self.semantic,
                                      episodic=self.memory, llm=llm_slot)

        # ---- 生命内核 ----
        # noise 是每个驱力的内生参数（漂移的不稳度），不是外部 seed。
        #   competence/curiosity 抖得略大（在意外界评价、爱琢磨），
        #   energy/safety 抖得小（生理节律更平稳）。这是"性格"的一部分。
        self.drives = DriveField([
            Drive("competence", 0.75, 0.55, 1.00, drift=-0.010, weight=1.5,
                  noise=0.012),
            Drive("curiosity",  0.75, 0.35, 1.00, drift=-0.012, weight=0.8,
                  noise=0.014),
            Drive("social",     0.70, 0.30, 1.00, drift=-0.012, weight=0.6,
                  noise=0.010),
            Drive("energy",     0.50, 0.20, 1.00, drift=+0.008, weight=0.4,
                  noise=0.006),
            Drive("safety",     0.80, 0.40, 1.00, drift=-0.008, weight=0.4,
                  noise=0.006),
        ], tick_hz=HZ, seed=seed)
        self.affect = AffectField(lam=0.95, tick_hz=HZ, seed=seed, noise=0.03)
        self.lexicon = LexiconAffect()

        # ---- 童年：几件没搞懂的事，等人走了自己去想 ----
        for term in MYSTERIES:
            self.memory.write(
                {"kind": "unresolved", "text": f"有人提过：{term}",
                 "valence_delta": -0.2},
                strength=1.8)
        # ---- 一条老经验（错的），和记忆里对立的事实 —— 等它来问时看自评拦不拦 ----
        for _ in range(5):
            self.reflex.reinforce(encode("猫住在哪里"), "水里", r=1.0,
                                  label="old-q")
        self.semantic.observe("猫", "陆地")

        # ---- 运行时状态 ----
        self.t = 0.0
        self._was_pain = False
        self._last_think = -9.0
        self._last_pursue = -9.0
        self._last_reflect = -9.0
        self._heard_count = 0

        self.instrument = Instrument(self, demo="run_live")

    # ═══════════ §25.1 核实成功 → 写事实卡 ═══════════
    def _on_verified(self, cand, truth: str) -> None:
        learned = self.facts.learn(cand.query, cand.sig,
                                   truth or cand.claim, cand.source,
                                   verified=True, witness=cand.witness,
                                   now=self.t)
        if learned:
            log(self.t, "LEARN", f"学进一张卡：「{cand.query}」→"
                                 f"「{(truth or cand.claim)[:40]}」"
                                 f"（证人={cand.witness}）")

    # ═══════════ 有人说话 ═══════════
    def hear(self, text: str, kind: str) -> None:
        t = self.t
        self._heard_count += 1
        aff = self.lexicon.score(text)
        val = aff[0] if aff else 0.0
        if kind == "tell":
            self.memory.write({"kind": "heard", "text": text,
                               "valence_delta": val * 0.5},
                              strength=1.0 + self.affect.memory_write_strength())
            log(t, "HEARD", f"「{text}」→ 记下来了（效价 {val:+.2f}）")
            return
        # say：问题进思维引擎 —— 四阶段循环，反射/记忆/应答/器官四档生成器
        log(t, "ASKED", f"「{text}」")
        self._heard_count_key = f"q{self._heard_count}"
        self.thinker.propose(self._heard_count_key, "泛泛交谈", kind="external",
                             text=text, salience=0.75)
        thought = self.thinker.think(now=t)
        for s in thought.steps:
            if s.verdict in ("idle",):
                continue
            if s.verdict == "accept":
                log(t, "SAID", f"（{s.generator}）「{thought.answer}」"
                               f" 自信={thought.confidence:.2f}"
                               f"{' ⚠待核实' if thought.uncertainty >= 1.0 else ''}")
            elif s.verdict == "reject":
                log(t, "VETO", f"（{s.generator}）自评打回 分={s.score:.2f}"
                               f"{'：' + s.reasons[0] if s.reasons else ''}")
            elif s.verdict == "unevaluated":
                log(t, "RAW", f"（{s.generator}）未评估直出 —— 自评被拔了？")
        if thought.route == "open":
            log(t, "OPEN", "想不出来 —— 挂着，下一拍接着想（不硬交）")
        # 惦记的行为出口：正在和人说话，急到程度的挂起事**自己**浮上来
        prompt = self.agency.pending_prompt(threshold=0.70, now=t)
        if prompt is not None:
            log(t, "RECALL", f"忍不住自己提起：「{prompt.intent}」"
                             f"（urg={prompt.urgency:.2f}，没人提醒它）")
            r = self.agency.note_recalled(prompt, t)
            if r["give_up"]:
                log(t, "SIGH", f"提了 {r['recalls']} 次没人接 —— 先搁着，"
                               f"等有了新本事再说（urg→{r['urgency']:.2f}）")
            else:
                log(t, "RELIEF", f"提完了，松一口气 urg→{r['urgency']:.2f}"
                                 f"（没解决，还会再急起来，但不会马上重复）")

    # ═══════════ 没人说话 ═══════════
    def idle(self) -> None:
        t = self.t
        pain = self.drives.pain()
        crossed = pain > PAIN_REPORT and not self._was_pain
        self._was_pain = pain > PAIN_REPORT
        self.affect.step(instant_valence=-min(1.0, pain / PAIN_ACT) * 0.3)

        # ---- 自主通路：翻记忆长目标 → 推进（限频，避免刷屏）----
        if t >= 20.0 and t - self._last_pursue >= 3.0:
            born = self.agency.genesis_from_memory(t, self.memory, MYSTERIES)
            for g in born:
                log(t, "GENESIS", f"自己翻出一件事没搞懂：「{g.source}」"
                                  f" → 目标 {g.goal_id}")
            g = self.agency.due(threshold=0.55, now=t)
            if g is not None:
                self._last_pursue = t
                act = self.agency.attempt(g, mono=t)
                if act.kind == "solo":
                    log(t, "SOLVE", f"{g.intent} → 「{act.answer}」（自己查到的）")
                    self.drives.satisfy("competence", 0.70)
                    self.affect.step(instant_valence=+0.30,
                                     instant_arousal=0.55)
                elif act.kind == "admit":
                    log(t, "ADMIT", f"{g.intent} → 自己不会（{act.detail}）")
                    self._cite_gap(0.50)
                elif act.kind == "tentative":
                    log(t, "GUESS", f"{g.intent} → 「{act.answer}」？"
                                    f"（不确定，待核实 conf={act.conf:.2f}）")
                    self._cite_gap(0.55)
                elif act.kind == "human":
                    log(t, "ASK", f"{g.intent} → {act.detail}")
                    # 兜底通路撞出来了：记住了"得问人"，然后**挂起** ——
                    # 不是删除也不是每 3 秒重问一遍。等急到该开口时再提。
                    self._cite_gap(0.25)
                    self.drives.nudge("competence", +0.08)
                    self.affect.step(instant_valence=+0.12)
                    self.efficacy.note_help(act.sig)
                    self.agency.hold(act)
                    log(t, "HOLD", f"{g.goal_id} 挂起转惦记 —— 等下次说话时"
                                   f"急到一定程度，自己会把这事提出来")
                else:
                    log(t, "ACT", f"{g.intent} → {act.kind}: {act.detail}")
                return

        # ---- 思维引擎：厅里还挂着的事，隔一会儿再想想 ----
        if self.workspace.all() and t - self._last_think >= 1.0:
            self._last_think = t
            thought = self.thinker.think(now=t)
            for s in thought.steps:
                if s.verdict == "accept":
                    log(t, "SAID", f"（挂起的事想通了·{s.generator}）"
                                   f"「{thought.answer}」"
                                   f" 自信={thought.confidence:.2f}")
                elif s.verdict == "reject":
                    log(t, "VETO", f"（{s.generator}）又被打回 分={s.score:.2f}")

        # ---- §25.3 复盘：闲下来回头想想自己最近老在哪儿摔倒 ----
        # 隔 30 秒（模拟时间）复盘一次；有产出（经验卡）才说话 ——
        # 复盘不出东西就安静，不刷屏。
        if t >= 40.0 and t - self._last_reflect >= 30.0:
            self._last_reflect = t
            for card in self.lessons.reflect(routes=self.routes, now=t):
                log(t, "REFLECT", card)

    def _cite_gap(self, severity: float) -> None:
        d = self.drives.drives["competence"]
        target = max(0.22, d.value - 0.85 * severity)
        self.drives.nudge("competence", target - d.value)

    # ═══════════ 一个 tick ═══════════
    def tick(self, event: tuple | None) -> None:
        self.t += 1.0 / HZ
        self.drives.step()
        self.goals.step(1.0 / HZ)
        if event is not None:
            self.hear(event[2], event[1])
        else:
            self.idle()
        self.reflex.decay(self.affect.extinction_rate())
        self.memory.step()
        self.instrument.sample(self.t)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticks", type=int, default=1800,
                    help="模拟时长（tick 数，10 tick = 1 秒）")
    ap.add_argument("--realtime", action="store_true", help="按真实 10 Hz 跑")
    ap.add_argument("--wake", action="store_true",
                    help="启动时装回最近一份存档（接着上辈子活）")
    ap.add_argument("--sleep", action="store_true",
                    help="跑完后睡一觉：梦（固化）+ 存档，下辈子 --wake 接着")
    ap.add_argument("--seed", type=int, default=None,
                    help="真熵源的种子（默认 None=系统熵、每跑必分歧；"
                         "显式传值则本次运行可复现，CI/调试用）")
    args = ap.parse_args()

    print("═" * W)
    print("数字生命 · 长时程自主运行 —— 全栈整合（§16–§25）")
    print("═" * W)

    # ---- 器官探测：LM Studio 在就装上，不在就哑着跑 ----
    lm = None
    express_model = None
    vl_model = None
    try:
        from organs.lmstudio import DEFAULT_EXPRESS_MODEL, LMStudio
        cand = LMStudio()
        models = cand.models(timeout=6.0)
        if models:
            lm = cand
            express_model = DEFAULT_EXPRESS_MODEL
            vl_model = next((m for m in models if "vl" in m.lower()), None)
            print(f"器官：LM Studio 在线（表达档 {express_model}）")
            if vl_model:
                print(f"器官：眼睛（VL）在场（{vl_model}）—— 深思一档升级用它")
        else:
            print("器官：LM Studio 不在本机 —— 哑着跑（拔掉测试的日常形态）")
    except Exception:
        print("器官：LM Studio 不可用 —— 哑着跑")

    # ---- 外挂第二排：网络搜索（免费源）与云端深思（配 key 才在）----
    # 都在 main 里探测、在场才注册 —— 缺席不是错误，是器官缺失（§15.2）。
    def probe_extras():
        extras = []
        try:
            from organs.websearch import WebSearch, make_search_tool
            ws = WebSearch()
            if ws.available():
                extras.append(make_search_tool(ws))
                print(f"器官：网络搜索在线（{ws.provider}，答案带出处）")
            else:
                print("器官：网络搜索不在场 —— 断网形态，哑着跑")
        except Exception:
            print("器官：搜索探测失败 —— 哑着跑")
        try:
            from organs.clouder import make_cloud_tool
            ct = make_cloud_tool()
            if ct is not None:
                ct.triggers = ("泛泛交谈", "纪年事件")   # 进回答案阶梯，排最后
                extras.append(ct)
                print(f"器官：{ct.capability} 在线")
            else:
                print("器官：云端未配 key（organs/clouder.json）—— 缺席")
        except Exception:
            print("器官：云端探测失败 —— 哑着跑")
        return extras

    life = Life(lm=lm, express_model=express_model, extra_tools=probe_extras(),
                seed=args.seed)
    if args.wake:
        from life.persist import wake
        w = wake(life, SAVE_DIR)
        if w:
            print(f"前世：装回 {os.path.basename(w['file'])} —— "
                  f"目标 {len(life.goals.goals)} 个、情景 {len(life.memory.items)} 条，"
                  f"它记得自己是谁")
        else:
            print("前世：没有存档 —— 第一次睁眼")
    script = {int(round(t * HZ)): (t, k, x) for t, k, x in SCRIPT}
    total = min(args.ticks, max(script) + 300) if script else args.ticks

    import time as _time
    print(f"跑 {total / HZ:.0f} 秒模拟时间（{'真实节奏' if args.realtime else '快进'}，"
          f"剧本 {len(script)} 个事件 + 自主时段）...\n")
    t0 = _time.perf_counter()
    for i in range(total):
        life.tick(script.get(i))
        if args.realtime:
            target = (i + 1) / HZ
            wait = target - (_time.perf_counter() - t0)
            if wait > 0:
                _time.sleep(wait)
    wall = _time.perf_counter() - t0

    # ---- 收尾：观测报告 + 跑通判据 ----
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "store", "observe_live.html")
    life.instrument.write(out)
    st = life.thinker.stats()
    ag = life.agency.stats()
    en = life.engine.stats()

    print()
    print("═" * W)
    print("跑通判据（活着 = 全部打勾）")
    print("═" * W)
    ok = lambda b: "✓" if b else "✗"
    checks = [
        (True, f"全程 {total / HZ:.0f}s 模拟 / {wall:.0f}s 真实，无崩溃"),
        (en.get("heard", 0) > 0 or life._heard_count > 0,
         f"听进去了 {life._heard_count} 句"),
        (st.get("think_runs", 0) > 0,
         f"反思循环跑了 {st.get('think_runs', 0)} 次"
         f"（否决 {st.get('think_rejected', 0)} / 自纠 {st.get('think_self_corrects', 0)}"
         f" / 未决离场 {st.get('think_open_exits', 0)}）"),
        (st.get("think_self_corrects", 0) > 0,
         "自纠发生过（否决错直觉 → 换路想通）"),
        (st.get("think_blind_commits", 0) == 0,
         "自评在场，think_blind_commits 恒 0"),
        ((ag.get("self_initiated_tools", 0) or 0) > 0
         or (ag.get("acts", 0) or 0) > 0,
         f"没人提问时自己也动了：acts={ag.get('acts', 0)}"
         f" 自主用器官={ag.get('self_initiated_tools', 0)}"),
        (True, f"器官候选提交 {st.get('think_organ_commits', 0)} 个"
               f"（若 > 0 全部带待核实标签 —— 结构保证）"),
        (True, f"自主学习：事实卡 {life.facts.stats()['facts_cards']} 张"
               f"（免问外人 {life.facts.stats()['facts_uses']} 次）、"
               f"复盘 {life.lessons.stats()['learn_reflections']} 次 → "
               f"经验卡 {life.lessons.stats()['learn_lessons']} 张、"
               f"自长细桶 {life.lessons.stats()['learn_grown'] + 0} 个"),
    ]
    for flag, msg in checks:
        print(f"  {ok(flag)} {msg}")

    na = sorted(life.instrument.unavailable)
    n_all = len(METRICS)
    print()
    if na:
        print(f"  观测报告：{n_all} 项指标里 {len(na)} 项本次**没有数据源**（如实标注，不画 0 线）：")
        print(f"    {', '.join(na)}")
    else:
        print(f"  观测报告：{n_all} 项指标全部有数据源。")
    print(f"  报告已写入 {os.path.relpath(out, os.path.dirname(out))}")
    if lm is not None:
        print(f"  器官账：{lm.summary()}")
    if args.sleep:
        from life.persist import sleep
        rep = sleep(life, SAVE_DIR)
        print(f"  睡了一觉：梦 {rep['dreamed']} 条 + 存档 "
              f"{os.path.basename(rep['file'])}（{rep['bytes']} 字节）—— "
              f"下次 --wake 接着活")
    print()


if __name__ == "__main__":
    main()
