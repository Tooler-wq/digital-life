"""思维引擎演示 —— 工作记忆 + 四阶段反思循环。（规格 §14.2 §14.3；本章 §24）

前八章把「生成候选」的每一档都造好了（反射 / 记忆 / 精确器官 / 工具 / 真模型），
但整条通路是一锤子买卖：候选一出来就直接交出去。本章补上缺的两个阶段：

    选焦点 → 生成候选 → **自我评估（三问，写死）** → 提交 或 回溯

五幕（+幕6 真模型，器官不在自动跳过）：
    幕 1  对照组 —— 拔掉自评，第一念头直出（§23 之前的老行为）
    幕 2  新能力 —— 自评拦下与记忆冲突的直觉，换路想通 ★ self_correct 第一次 > 0
    幕 3  更硬一档 —— 目标一致问 + 预算用完带着未决离场（绝不硬交）
    幕 4  两条通路 —— 外部提问和内生目标进**同一个**工作记忆（容量硬顶 + 挤出）
    幕 5  它会错 —— 自评的锚是**记忆**不是真值：记忆错，它一致地错、还很自信 ★
    幕 6  第四档 —— 真模型接上器官插槽：最贵、排最后、提交带待核实标签；
           拔掉后回到未决离场，循环不塌 ★

用法：
    python demo_think.py
"""
from __future__ import annotations

from layers.l0_perception import encode
from layers.l1_reflex import ReflexArc
from layers.l2_memory import EpisodicMemory, SemanticMemory
from mind.efficacy import EfficacyLedger
from mind.loop import AnswerEngine
from mind.think import ACCEPT, MAX_STEPS, W_GOAL, W_MEMORY, W_RELIEF
from mind.workspace import Workspace
from observe import Instrument
from organs.toolbox import Toolbox

W = 84
CERTAIN_LINE = 0.65          # 反射直出的门槛（mind.gap.CERTAIN，抄来只为了打印）

# 教反射的错答案 —— 一个"老经验"：以前不知从哪学来的错误联想
OLD_Q = "猫住在哪里"
OLD_ANSWER = "水里"
# 语义记忆里的对立事实 —— 反思循环靠它抓住那个错直觉
FACT_KEY = "猫"
FACT_VAL = "陆地"


class Brain:
    """思维引擎的最小装配。

    ⚠️ 结构：ThinkingEngine 坐在 AnswerEngine **之上**（组合，不是改造）——
    应答通路（§16–§23）原封不动，它整体成了反思循环的第三个生成器。
    工作记忆是共享单例：外部提问和内生目标从同一扇门进同一个厅。
    """

    def __init__(self, lm=None, model=None):
        self.reflex = ReflexArc()
        self.efficacy = EfficacyLedger()
        self.workspace = Workspace()
        self.semantic = SemanticMemory()
        self.episodic = EpisodicMemory()
        self.toolbox = Toolbox({"光合作用": "植物把光能变成化学能的过程"})
        self.engine = AnswerEngine(self.reflex, self.efficacy, self.toolbox)
        # 第四档生成器：器官插槽（§24.7）。不传 lm = 没装这个器官 ——
        # 内核三档原封不动，这就是「默认缺席、装上才存在」的形状。
        llm = None
        if lm is not None:
            from organs.lmstudio import ORGAN_SYSTEM
            llm = (lambda q, _lm=lm, _m=model: _lm.chat(
                q, model=_m, system=ORGAN_SYSTEM, max_tokens=80))
        self.thinker = ThinkingEngine0(self.workspace, self.reflex,
                                       self.efficacy, answer_engine=self.engine,
                                       semantic=self.semantic,
                                       episodic=self.episodic, llm=llm)
        self.instrument = Instrument(self, demo="demo_think")

    def teach_old_wrong(self) -> None:
        """把那个错联想灌进反射弧（灌 5 次，让它过直出线）。"""
        v = encode(OLD_Q)
        for _ in range(5):
            self.reflex.reinforce(v, OLD_ANSWER, r=1.0, label="old-q")

    def think(self, key: str, text: str, sig: str = "泛泛交谈",
              kind: str = "external", term: str = "", salience: float = 0.7,
              t: float = 0.0):
        self.thinker.propose(key, sig, kind=kind, text=text, term=term,
                             salience=salience)
        thought = self.thinker.think(now=t)
        self.instrument.sample(t + 0.1)
        return thought


# 延迟导入别名（避免文件头一长串 import 喧宾夺主）
from mind.think import ThinkingEngine as ThinkingEngine0  # noqa: E402


def hr(ch: str = "─", n: int = W) -> None:
    print(ch * n)


def head(n: int, title: str, sub: str) -> None:
    print()
    hr("═")
    print(f"  幕 {n}　{title}")
    print(f"        {sub}")
    hr("═")


def show(thought) -> None:
    """把一次「想」的完整轨迹打出来 —— 每一步都要能对账。"""
    print(f"    结果：{ {'commit': '✓ 提交', 'open': '… 未决离场',
                        'idle': '· 没事可想'}[thought.route] }"
          f"　自信={thought.confidence:.3f}（过线={ACCEPT}）")
    for s in thought.steps:
        if s.verdict == "idle":
            continue
        gen = {"reflex": "反射", "memory": "记忆", "answer": "应答阶梯",
               "llm": "真模型（器官）",
               "all": "（生成器全哑）"}.get(s.generator, s.generator)
        mark = {"accept": "✓ 提交", "reject": "✗ 否决",
                "exhausted": "∅ 没给出候选", "unevaluated": "⚠ 未评估直出"
                }.get(s.verdict, s.verdict)
        print(f"      步{s.n}　{gen}　{mark}　分={s.score:.3f}")
        for r in s.reasons:
            print(f"         └ {r}")
    print(f"      元认知：冲突={thought.conflict}　"
          f"不确定={thought.uncertainty:.1f}　"
          f"未评估直出={thought.unevaluated}")


# ═══════════════════════════════════════════════════════════════════

def main() -> None:
    print("═" * W)
    print("数字生命 · 思维引擎　工作记忆 + 自我评估 + 回溯")
    print(f"三问权重（写死）：缓解 {W_RELIEF} / 记忆 {W_MEMORY} / 目标 {W_GOAL}"
          f"　接受线 {ACCEPT}　max_steps={MAX_STEPS}")
    print("零第三方依赖 · 内核三档复用 §16–§23 · 第四档是器官插槽（装真模型才存在）")
    print("═" * W)

    # ───────── 幕 1：对照组（拔掉自评）─────────────────
    head(1, "对照组：拔掉自评 —— 第一念头直出",
         "同一个它、同一段错经验，唯一变量是「想不想一下」。")
    b1 = Brain()
    b1.teach_old_wrong()
    b1.semantic.observe(FACT_KEY, FACT_VAL)
    p = b1.reflex.probe(encode(OLD_Q))
    print(f"  背景：反射弧里有一条老经验「{OLD_Q}→{OLD_ANSWER}」"
          f"（强度 {p['score']:.2f}，过了直出线 {CERTAIN_LINE}）")
    print(f"        语义记忆里有一条对立事实：「{FACT_KEY}是{FACT_VAL}」")
    print()
    print(f"  拔掉自评（thinker.detach()），问它：「{OLD_Q}」")
    b1.thinker.detach()
    t1 = b1.think("q1", OLD_Q)
    print(f"    它说：「{t1.answer}」"
          f"{'　← 就是那条错直觉，没人拦它' if t1.answer == OLD_ANSWER else ''}")
    print(f"    未评估直出的候选：{b1.thinker.blind_commits} 个 —— "
          f"拔掉自评后，这个数不再是 0")
    print()
    print("  ★ 对照组说明两件事：")
    print("    ① 「能答」跟思维引擎没关系 —— 反射直出是 §4 的老路，照样走。")
    print("    ② 「答对」才跟它有关系 —— 错的答案以前也是这么直出的，")
    print("       系统里没有任何东西看它一眼。这就是 §24 之前的世界。")

    # ───────── 幕 2：新能力 —— 自评拦下错直觉 ★────────
    head(2, "再想想：自评拦下与记忆冲突的直觉",
         "同一个问题、同样的经验 —— 这次让它想。这是 self_correct 第一次 > 0。")
    b2 = Brain()
    b2.teach_old_wrong()
    b2.semantic.observe(FACT_KEY, FACT_VAL)
    t2 = b2.think("q1", OLD_Q, salience=0.8)
    print(f"  问：「{OLD_Q}」")
    show(t2)
    print(f"  ★ 它先想起「{OLD_ANSWER}」（最便宜的路最先试），")
    print(f"    但三问里的第②问发现「记忆里 {FACT_KEY}是{FACT_VAL}，对不上」→ 否决；")
    print(f"    第二步换记忆这条路 →「{t2.answer}」→ 三问全过 → 提交。")
    print()
    p2 = b2.reflex.probe(encode(OLD_Q))
    print(f"  ⚠️ 想这一次留下了痕迹：被否决的直觉**削弱**了")
    print(f"     （{p['score']:.2f} → {p2['score']:.2f}，跌破直出线）——")
    print("     否决是内部产生的失败信号，回到反射自己的账上记一笔。")
    print("     **不是原地打转：每一次「再想想」都有后效。**")
    print()
    print(f"  元认知三量（§14.3）就出在这一步：")
    print(f"    confidence = {t2.confidence:.3f}（自评分）　"
          f"conflict = {t2.conflict}（有过一个被否决的对立候选）　"
          f"uncertainty = {t2.uncertainty:.1f}")

    # ───────── 幕 3：更硬一档 —— 目标与预算 ────────
    head(3, "目标一致问 + 预算用完带着未决离场",
         f"max_steps={MAX_STEPS}：想不出来的事，宁可挂着，不硬交。")
    b3 = Brain()
    print("  ① 目标焦点：第③问开始咬人")
    b3.semantic.observe("信天翁", "能连续飞上千公里")
    t3a = b3.think("g1", "弄清楚信天翁一次能飞多远", kind="goal",
                   term="信天翁", salience=0.7, t=1.0)
    print(f"     惦记的事：「弄清楚信天翁一次能飞多远」（goal）")
    show(t3a)
    print(f"     ← 记忆里按键匹配检出相关事实，三问全过，提交。")
    print()
    print("  ② 什么都没有的问题：三个生成器全哑")
    t3b = b3.think("x1", "夸克内部还有什么结构", salience=0.6, t=2.0)
    print(f"     问：「夸克内部还有什么结构」")
    show(t3b)
    still = b3.workspace.peek("x1") is not None
    print(f"     ★ 它**没有**为了给个交代而硬编一个答案 —— 这是边界二。")
    print(f"       而且焦点**还在工作记忆里**（销了吗：{not still}）——")
    print(f"       未决的事下一拍还能浮起。「惦记」的物理载体就在这。")
    print()
    print("  ③ 对称的那一半：提交是唯一能销账的出口")
    print(f"     ①里那件事答完了，就离开工作记忆"
          f"（此刻正在想的事：{len(b3.workspace.all())} 件）——")
    print("     **提交销账，否决销不了账。** 两半合起来才是「惦记」的完整语义。")

    # ───────── 幕 4：两条通路共用一个厅 ────────────────
    head(4, "两条通路，同一个工作记忆",
         f"外部提问和内生目标从同一扇门进（容量硬顶 {4}）—— 满了就挤。")
    b4 = Brain()
    print("  往厅里让四件事入场，再让第五件进来：")
    b4.thinker.propose("a", "泛泛交谈", text="今天天气真好", salience=0.45)
    b4.thinker.propose("b", "泛泛交谈", text="午饭吃什么", salience=0.50)
    b4.thinker.propose("c", "泛泛交谈", text="那本书还没读完", salience=0.68)
    b4.thinker.propose("d", "泛泛交谈", text="明天的汇报怎么写", salience=0.85)
    print(f"    在场 {len(b4.workspace)} 件："
          f"{[f.key for f in b4.workspace.all()]}")
    victim = b4.thinker.propose("e", "泛泛交谈", text="顺便该浇水了",
                                salience=0.60)
    print(f"    第 5 件「顺便该浇水了」(0.60) 进来 → "
          f"挤掉的是「{victim.key if victim else '？'}」"
          f"（在场分最低的那个，不是最早的那个）")
    print()
    print("  ★ 三个细节：")
    print("    · 挤的是**最无聊**的，不是**最旧**的 —— 惦记的留得住（d 没被挤）")
    print("    · 挤不动的入场会失败 —— 连最低分都比不过，就别硬塞")
    print("    · 这就是「注意力」的全部物理实现：一座只能坐 4 个人的候客厅")
    print(f"    观测：在场={len(b4.workspace)}　"
          f"累计挤出={b4.workspace.evicted}")

    # ───────── 幕 5：它会错 —— 自评的锚是记忆，不是真值 ★
    head(5, "它会错：记忆错了，自评就一致地错",
         "三问里的第②问拿记忆当对照 —— 记忆本身是错的呢？")
    b5 = Brain()
    # 一个流传很广的错误常识，被它当事实记住了
    b5.semantic.observe("驼峰", "水")
    print("  它的语义记忆里有一条**错**事实：「驼峰里存的是水」")
    print("  （流传极广的误解 —— 真相是脂肪。没人替它核实过。）")
    print()
    t5 = b5.think("q5", "骆驼的驼峰里存的是什么", salience=0.8, t=3.0)
    print(f"  问：「骆驼的驼峰里存的是什么」")
    show(t5)
    print(f"  ★ 它答「{t5.answer}」，自信 {t5.confidence:.3f}，"
          f"三问全过 —— 因为候选**和记忆一致**。")
    print("     自评能防「直觉与记忆打架」，防不了「记忆本身是错的」：")
    print("     第②问的锚是记忆，**不是真值** —— 和 §22「锚只认外部」")
    print("     讲的是同一条道理：记忆也不是外部锚。")
    print()
    print("  那记忆的错归谁管？—— §18：只有外部核实能定案。")
    print("  反思循环让「想」变得可信；**它不能让「记忆」变得可信**。")
    print("  两章各管一半，拼起来才是完整的诚实。")

    # ───────── 幕 6：第四档 —— 真模型进思维引擎 ★────────
    b6 = None
    head(6, "第四档：真模型进思维引擎（器官插槽）",
         "最贵的候选排最后 —— 便宜的路全哑了，才轮得到它说话。")
    from organs.lmstudio import DEFAULT_EXPRESS_MODEL, LMStudio
    lm6 = LMStudio()
    if not lm6.available():
        print("  （LM Studio 不在本机 / 没开 —— 幕 6 跳过。")
        print("    器官不在就不演：内核三档的结论不依赖它，这才是 §24 的骨架。）")
    else:
        b6 = Brain(lm=lm6, model=DEFAULT_EXPRESS_MODEL)
        print("  内核三档一毫米没动。新装的是第四档插槽：")
        print("    · 排最后 —— 反射/记忆/应答全哑了才轮到它（便宜优先，公理 3）")
        print("    · 可拔 —— thinker.llm = None 就是拔掉，内核不知道它来过")
        print()
        q6 = "夸克内部还有什么结构"          # 幕 3 ②里那个三生成器全哑的问题
        print(f"  幕 3 ②里，这个问题三个生成器全哑 → 未决离场。")
        print(f"  现在第四档接上了，再问一遍：「{q6}」")
        t6a = b6.think("x6a", q6, salience=0.6, t=4.0)
        show(t6a)
        if t6a.route == "commit":
            print(f"    ← 便宜的路照样先试（全哑），最后才轮到器官：")
            print(f"      它说：「{t6a.answer}」")
            print(f"      三问过线（{t6a.confidence:.2f}）提交 —— 但"
                  f" uncertainty={t6a.uncertainty:.1f}：")
            print("      器官的话**没有记忆兜底**，出口就带着「待核实」的标签。")
            print("      这不是缺陷 —— §18 的账本接下来才会消化它；")
            print("      自评能拦「跟记忆打架的」，拦不了「没根据的」，")
            print("      所以没根据的必须自己举手。")
        print()
        print("  拔掉器官（thinker.llm = None），同一问再来一遍：")
        b6.thinker.llm = None
        t6b = b6.think("x6b", q6, salience=0.6, t=5.0)
        show(t6b)
        if t6b.route == "open":
            print("    ← 生成器列表减一，循环没塌：回到未决离场。")
            print("      拔掉测试在思维层照样成立 —— 它活着，只是这一问又想不出了。")

    # ───────── 收尾 ────────────────────────────────────
    last = b6 if b6 is not None else b5
    last.instrument.sample(6.0)
    last.instrument.write("store/observe_think.html")
    print()
    hr("═")
    print("  汇总：那些程序恒为 0 的数（§24 版，六幕累计）")
    hr("═")
    thinkers = [b.thinker for b in (b1, b2, b3, b4, b5, b6) if b is not None]
    tot = lambda k: sum(t.stats().get(k, 0) for t in thinkers)
    wm_t = lambda k: sum(t.workspace.stats().get(k, 0) for t in thinkers)
    print(f"  think_blind_commits（没过自评就提交）= "
          f"{tot('think_blind_commits')}　★ 自评在场时结构上不可能 > 0")
    print(f"      （幕 1 拔掉自评的那一次贡献了 1 —— 拔掉测试把它放了出来）")
    print(f"  think_self_corrects（否决后想通）　= "
          f"{tot('think_self_corrects')}　★ §14.5 的 self_correct_rate 有了分子")
    print(f"  think_open_exits（预算用完未决离场）= "
          f"{tot('think_open_exits')}　★ 宁可挂着，不硬交")
    print(f"  think_rejected（自评否决）　　　　　= "
          f"{tot('think_rejected')}")
    print(f"  think_organ_commits（器官候选提交）= "
          f"{tot('think_organ_commits')}　★ 全部带 uncertainty=1.0 的待核实标签")
    print(f"  wm_evicted（被挤出）／wm_consumed（提交销账）= "
          f"{wm_t('wm_evicted')} / {wm_t('wm_consumed')}")
    print()
    print("  一句话：**想，不是把念头说出口，是在出口之前先问三句、")
    print("     问不过就换一条路再想，想不出就诚实地挂着。**")
    print("  反射直出的老路一毫米没动 —— 想得起的，才轮得到「再想想」。")
    hr("═")
    print()
    print("  观测仪报告已写入 store/observe_think.html（含「思维」组 8 项指标）")


if __name__ == "__main__":
    main()
