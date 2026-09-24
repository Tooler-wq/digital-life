"""反思循环 —— 「想」这个动作的物理实现。（规格 §14.2 §14.3；本章 §24）

§16–§23 用八章造好了「生成候选」的每一档（反射 / 记忆 / 精确器官 / 工具 /
真模型），但整条通路是**一锤子买卖**：候选一出来就直接交出去。
中间缺了两个阶段 —— **自我评估**（这个候选值得交出去吗？）和
**回溯**（不值得 → 降权，换一条路再想）。本章补上这两个阶段：

    选焦点（workspace.select）
      → 生成候选（复用现有阶梯，命中即停）        ← §16–§23 的全部家当
      → 自我评估（三问，写死）                    ← §24 新增
      → 提交 或 回溯（降权换路 / 预算用完带未决离场）← §24 新增

═══════════════════════════════════════════════════════════════════
  边界一（在 workspace.py 头注释里也写了，这里再钉一遍）：
  自评只问三个**写死**的问题，打分权重不许学。
  外加一票否决的第④问（§28 P0 能力边界感，见 _evaluate）。
═══════════════════════════════════════════════════════════════════

    ① 能否缓解当前主导驱力？   W_RELIEF = 0.40
    ② 与记忆是否冲突？         W_MEMORY = 0.35
    ③ 与目标是否一致？         W_GOAL   = 0.25
    接受线 ACCEPT = 0.65 —— 三问里两问好 + 一问中性才过线。

    ④ 这活我有没有手干？（§28 P0）—— **不是加权项，是一票否决**。
       缺手（题面要动手 ∧ 身体无手）的候选，三问答得再好也不许提交。
       这是 §27 的 P0 洞见：嘴（llm）永远能说得像模像样给 0.70，
       于是 §19 的弃答被从上游绕过 —— 只有一票否决拦得住。

    为什么不许学？裁决者的标准，不许由被裁决者的利益塑造：
    否决自己 = 痛（多花一步、焦点降权），接受 = 不痛。
    若"接受线"可学，它学会的第一件事就是"全通过" ——
    self_correct_rate 恒 0，元认知变成自我服务。
    （同源：§16.2 自评表只记我自己答的结果 / §22 锚只认外部。）

  边界二：回溯只降权、不销账；预算用完带着未决离场。
    否决 → workspace.backprop（焦点下次更难被选中）→ 换**下一个生成器**，
    绝不重试刚被否决的那一个；max_steps 用完 → 未决离场，
    焦点**留在工作记忆里**下一拍还能浮起。绝不硬交没过自评的候选。

═══════════════════════════════════════════════════════════════════
  否决不是白否决 —— 它是**内部产生的失败信号**（§17 的同一件事）
═══════════════════════════════════════════════════════════════════

    反射候选被否决 → 回到**它自己的账**上记一笔：
        reflex.reinforce(vec, us, r<0)   （削弱那条反射）
        efficacy.record(sig, False)      （自评表：这类我又没答对）
    注意这只对反射候选做 —— 记忆 / 应答通路各有各的账
    （routes / pending / judge），不许越账代记。

  这一条让「想」有了后效：被否决过的直觉下次会弱一点。
  系统不是在原地打转 —— 每一次「再想想」都留下了痕迹。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from layers.l0_perception import encode
from mind import action
from mind.gap import CERTAIN

# ── 三问权重与接受线（写死 —— 边界一）──────────────────────────
W_RELIEF = 0.40       # ① 能否缓解主导驱力（候选存在且非"说不上来"）
W_MEMORY = 0.35       # ② 与记忆是否冲突（冲突 = 记忆里有对立的说法）
W_GOAL = 0.25         # ③ 与目标是否一致（goal 焦点：候选要提到目标词）
ACCEPT = 0.65         # 两好一中性才过线；三问全中性 = 0.50 → 不过
MAX_STEPS = 3         # 规格建议 3–5。小 = 只剩直觉；大 = 过度思考


@dataclass
class Candidate:
    """一个生成器交出来的候选说法。"""
    source: str                 # reflex / memory / answer
    text: str
    cost_ms: int = 0
    ok: bool = True
    meta: dict = field(default_factory=dict)


@dataclass
class StepTrace:
    """一步的完整留痕 —— 想了什么、谁给的、自评怎么判的。"""
    n: int
    focus_key: str
    generator: str              # 这一步用的是哪个生成器
    got: bool                   # 生成器有没有给出候选
    score: float = 0.0
    verdict: str = ""           # accept / reject / unevaluated / miss
    reasons: list[str] = field(default_factory=list)


@dataclass
class Thought:
    """一次 think() 的结果。"""
    route: str                  # commit / open / idle
    focus_key: str = ""
    sig: str = ""
    answer: str = ""
    via: str = ""               # 走的哪条路（生成器名）
    steps: list[StepTrace] = field(default_factory=list)
    # ---- 元认知（§14.3）：三个量都从三问里来，不另起炉灶 ----
    confidence: float = 0.0     # 提交时 = 自评分；未决时 = 最好的那个自评分
    conflict: bool = False      # 曾有候选与记忆冲突（"势均力敌"的来源）
    uncertainty: float = 0.0    # 记忆无覆盖、候选靠猜的程度 → 高就该问人
    unevaluated: bool = False   # ★ 没过自评就交出去的（拔掉时才会发生）

    @property
    def self_corrected(self) -> bool:
        """这一念里有没有「否决过一次、后来又想通了」。"""
        rejected = [s for s in self.steps if s.verdict == "reject"]
        return bool(rejected) and self.route == "commit"


class ThinkingEngine:
    """四阶段反思循环。生成器复用现有通路；第四档是**器官插槽**（§24.7）。

    内核三档（reflex / memory / answer）零新增 —— 复用 §16–§23。
    第四档 `llm` 不在内核里：默认缺席，装上才存在（公理 7）。
    它永远排最后（最贵），它的候选没有记忆兜底时 uncertainty=1.0 ——
    器官的话不进自评的锚，只进「待核实」。
    """

    def __init__(self, workspace, reflex, efficacy, answer_engine=None,
                 semantic=None, episodic=None, drives=None, goals=None,
                 llm=None, max_steps: int = MAX_STEPS):
        self.workspace = workspace          # 共享 —— 两条通路共用一个厅
        self.reflex = reflex
        self.efficacy = efficacy
        self.answer = answer_engine         # §16–§23 的整条应答阶梯
        self.semantic = semantic            # 语义记忆（事实表）
        self.episodic = episodic            # 情景记忆
        self.drives = drives
        self.goals = goals
        # 器官插槽：callable(question) -> {ok, text, ms, model}（同 LMStudio.chat 的形状）。
        # 默认 None = 没装这个器官，生成器列表里没有它 —— 拔掉测试免费获得。
        self.llm = llm
        self.max_steps = max_steps
        # ---- 观测 ----
        self.runs = 0
        self.steps_total = 0
        self.rejected = 0                   # 自评否决次数
        self.committed = 0
        self.open_exits = 0                 # ★ 预算用完带未决离场
        self.self_corrects = 0              # ★ 否决后换路想通（§14.5 的核心量）
        self.blind_commits = 0              # ★ 没过自评就交出去（拔掉时才会 > 0）
        self.organ_commits = 0              # ★ 器官候选提交数（全部带待核实标签）
        self._detached = False

    # ── 拔掉测试（§15.2）────────────────────────────────────────
    # 拔掉的是**自评**（回溯随之失效）：第一个候选直接交出去，
    # 行为退化回 §23 时代的一锤子买卖。内核照样动，只是不再"再想想"。
    def detach(self) -> None:
        self._detached = True

    def attach(self) -> None:
        self._detached = False

    # ── 入口：让一件事进入「正在想」─────────────────────────────
    def propose(self, key: str, sig: str, kind: str = "external",
                text: str = "", term: str = "", salience: float = 0.5,
                origin: str = ""):
        """外部提问 / 目标推进 / 内生好奇，都从这扇门进工作记忆。"""
        from mind.workspace import Focus
        return self.workspace.offer(
            Focus(key=key, sig=sig, kind=kind, text=text, term=term,
                  salience=salience, origin=origin))

    # ══ 生成器（最便宜优先；全部复用现有通路，本章零新增）════════
    def _gen_reflex(self, focus) -> Candidate | None:
        r = self.reflex.probe(encode(focus.text))
        if r["score"] >= CERTAIN and r["top"]:
            return Candidate("reflex", r["top"],
                             meta={"vec": encode(focus.text),
                                   "us": r["top"], "score": r["score"]})
        return None

    def _gen_memory(self, focus) -> Candidate | None:
        if self.semantic is not None:
            vals = [f["value"] for k, f in self.semantic.facts.items()
                    if (k in focus.text) or (focus.term and k in focus.term)]
            if vals:
                return Candidate("memory", "、".join(dict.fromkeys(vals)),
                                 meta={"on_topic": True})
        if self.episodic is not None:
            eps = self.episodic.recall(k=1)
            if eps and eps[0].get("content"):
                return Candidate("memory", str(eps[0]["content"]),
                                 meta={"episode": True})
        return None

    def _gen_answer(self, focus, now: float) -> Candidate | None:
        if self.answer is None:
            return None
        res = self.answer.answer(focus.text, encode(focus.text), now=now)
        # 弃答 = 这条路没给出候选（不是给了一个坏候选）—— 继续升档
        if res.abstained or res.route in ("stuck", "human"):
            return None
        return Candidate("answer", res.answer, cost_ms=res.cost_ms,
                         meta={"route": res.route, "exact": res.exact,
                               "resolution": res})

    def _gen_llm(self, focus) -> Candidate | None:
        """第四档：最贵的器官。没装就哑 —— 和被拔掉一个形状。"""
        if self.llm is None:
            return None
        r = self.llm(focus.text)
        if not r.get("ok") or not r.get("text"):
            return None
        return Candidate("llm", str(r["text"]), cost_ms=int(r.get("ms", 0)),
                         meta={"model": r.get("model", ""), "organ": True})

    _GENERATORS = ("reflex", "memory", "answer", "llm")

    def _next_candidate(self, focus, tried: set[str], now: float):
        for name in self._GENERATORS:
            if name in tried:
                continue
            tried.add(name)
            if name == "reflex":
                c = self._gen_reflex(focus)
            elif name == "memory":
                c = self._gen_memory(focus)
            elif name == "answer":
                c = self._gen_answer(focus, now)
            else:
                c = self._gen_llm(focus)
            if c is not None:
                return name, c
        return None, None

    # ══ 自我评估：三问 + 第④问（能力边界，写死）════════════════
    def _evaluate(self, focus, cand: Candidate) -> tuple[float, list[str]]:
        reasons: list[str] = []

        # ④ 这活我有没有手干？—— §28 P0 的能力边界感。
        #   一票否决（不是加权项）：缺手的候选，三问答得再好也不许提交。
        #   判据 = 动作形状（题面要动手，mind.action）∧ 身体无手
        #   （toolbox.has_hand()，读器官 acts_on_world 自报，不是词表）。
        #   ⚠️ 只在候选来自「嘴」或「应答」这些"给说法"的档时才拦 ——
        #   精确器官（calc 算出结果）根本不会走到"动手"的语义上。
        if self._no_hand(focus, cand):
            reasons.append("这活我没有手干")
            return 0.0, reasons

        # ① 能否缓解 —— 候选存在且不是"说不上来"就算 1；
        #    真实现里这一问对照 DriveField 前后差，占位阶段先看"有没有话"。
        relief = 1.0 if (cand.ok and cand.text
                         and "说不上来" not in cand.text) else 0.0
        if relief < 1.0:
            reasons.append("没话可说，缓解不了什么")

        # ② 与记忆是否冲突 —— 语义记忆里有可对照的事实才问这一问。
        memory = 0.5
        if self.semantic is not None:
            relevant = [(k, f["value"]) for k, f in self.semantic.facts.items()
                        if (k in focus.text)
                        or (focus.term and k in focus.term)]
            if relevant:
                if any(v in cand.text for _, v in relevant):
                    memory = 1.0
                else:
                    memory = 0.0
                    reasons.append("与记忆冲突：记忆里「"
                                   + "」「".join(f"{k}是{v}" for k, v in relevant)
                                   + "」，它说的对不上")

        # ③ 与目标是否一致 —— 只有 goal 焦点才真正问这一问。
        #    三种"对得上"：候选里提到目标词（记忆/直觉顺着自己的目标说）；
        #    语义记忆里**按键匹配**检出的相关事实（它就是冲着这个目标被找出来的）；
        #    精确器官的产出（那台机器本来就是对着这个问题开的）。
        #    都不沾边 → 文不对题，0 分。
        goal = 0.5
        if focus.kind == "goal":
            if focus.term and focus.term in cand.text:
                goal = 1.0
            elif cand.meta.get("on_topic") or (
                    cand.source == "answer" and cand.meta.get("exact")):
                goal = 0.5
            else:
                goal = 0.0
                reasons.append(f"没提到目标里的「{focus.term}」")

        score = W_RELIEF * relief + W_MEMORY * memory + W_GOAL * goal
        return round(score, 3), reasons

    def _no_hand(self, focus, cand: Candidate) -> bool:
        """这活有没有手干？（§28 P0）

        判据 = 动作形状（题面要动手）∧ 身体无手。两个原料各管各的：
          · 题面侧：`action.needs_world_action(text)` —— 动作动词枚举（只看题面）
          · 能力侧：`toolbox.has_hand()` —— 器官自报 `acts_on_world`（不是词表）

        只有当**两个都对**（要动手、又没手）时才拦。只拦「给说法」的档
        （reflex/memory/answer/llm 都可能给出"我帮你看了/改了"这种谎），
        精确器官的产出不在这里拦 —— 它要么给唯一答案要么报错，不会谎称动了手。
        """
        if not action.needs_world_action(focus.text):
            return False
        # 身体有没有手：从应答引擎的 toolbox 读（器官自报能力）
        tb = getattr(self.answer, "toolbox", None)
        if tb is None:
            return False
        return not tb.has_hand()

    # ══ 主循环 ══════════════════════════════════════════════════
    def think(self, now: float = 0.0, max_steps: int | None = None) -> Thought:
        self.runs += 1
        budget = self.max_steps if max_steps is None else max_steps
        steps: list[StepTrace] = []
        tried: set[str] = set()          # 本轮否决过的生成器不许重试（边界二）
        best_score = 0.0
        saw_conflict = False
        guessed = False                  # 候选来自无记忆覆盖的直觉
        current_focus = None

        for n in range(1, budget + 1):
            self.steps_total += 1
            focus = self.workspace.select()
            if focus is None:
                steps.append(StepTrace(n=n, focus_key="-",
                                       generator="-", got=False,
                                       verdict="idle"))
                return Thought("idle", steps=steps, confidence=best_score,
                               conflict=saw_conflict)
            current_focus = focus

            gen, cand = self._next_candidate(focus, tried, now)
            if cand is None:
                # 这个焦点的生成器全部试完（或全哑）→ 回溯，换焦点
                steps.append(StepTrace(n=n, focus_key=focus.key,
                                       generator="all" if tried else "-",
                                       got=False, verdict="exhausted"))
                self.workspace.backprop(focus.key)
                continue

            if self._detached:
                # ★ 拔掉自评：第一个候选直接交出去 —— 对照组的"病"就在这
                self.blind_commits += 1
                self.committed += 1
                steps.append(StepTrace(n=n, focus_key=focus.key,
                                       generator=gen, got=True,
                                       verdict="unevaluated"))
                return Thought("commit", focus_key=focus.key, sig=focus.sig,
                               answer=cand.text, via=gen, steps=steps,
                               confidence=0.0, unevaluated=True)

            score, reasons = self._evaluate(focus, cand)
            best_score = max(best_score, score)
            if score < 1.0 and any("冲突" in r for r in reasons):
                saw_conflict = True
            if gen == "reflex" and not self.semantic_facts_for(focus):
                guessed = True
            if cand.source == "answer" and cand.meta.get("route") in (
                    "local", "guess"):
                guessed = True
            # 器官候选：没有记忆兜底时就是猜 —— 器官的话不是自评的锚（§22 同源）
            if cand.source == "llm" and not self.semantic_facts_for(focus):
                guessed = True

            # ★ §28 P0：缺手 = 结构上没能力。不是「再想想」，是「这活我干不了」。
            #   立即未决离场，绝不让嘴（llm）顶上来硬编 —— §27 的 P0 洞见：
            #   「挂上能力的那一刻，它失去了知道自己不会的能力」。
            #   否决的账照记（rejected），但不 backprop 换路升档 —— 缺手没有
            #   「另一条路」可换，换到 llm 只会得到一句像模像样的谎话。
            if any("没有手干" in r for r in reasons):
                self.rejected += 1
                steps.append(StepTrace(n=n, focus_key=focus.key,
                                       generator=gen, got=True,
                                       score=score, verdict="reject",
                                       reasons=reasons))
                return Thought("open", focus_key=focus.key, sig=focus.sig,
                               steps=steps, confidence=best_score,
                               conflict=saw_conflict, uncertainty=1.0)

            if score >= ACCEPT:
                # ── 提交 ──
                self.committed += 1
                if gen == "llm":
                    self.organ_commits += 1
                if any(s.verdict == "reject" for s in steps):
                    self.self_corrects += 1
                steps.append(StepTrace(n=n, focus_key=focus.key,
                                       generator=gen, got=True,
                                       score=score, verdict="accept",
                                       reasons=reasons))
                self._on_commit(focus, cand)
                # ★ 提交销账（唯一能销账的出口）—— 否则已答过的事
                #   还留在厅里，下一拍又被选中、再提交一遍（实测踩过）。
                self.workspace.consume(focus.key)
                return Thought("commit", focus_key=focus.key, sig=focus.sig,
                               answer=cand.text, via=gen, steps=steps,
                               confidence=score, conflict=saw_conflict,
                               uncertainty=1.0 if guessed else 0.0)

            # ── 否决：降权 + 记账 + 换路（边界二：不销账）──────────
            self.rejected += 1
            steps.append(StepTrace(n=n, focus_key=focus.key, generator=gen,
                                   got=True, score=score, verdict="reject",
                                   reasons=reasons))
            if gen == "reflex":
                # 内部失败信号，只记在它自己的账上（§17 同款）
                vec = cand.meta.get("vec") or encode(focus.text)
                self.reflex.reinforce(vec, cand.meta.get("us", cand.text),
                                      r=-0.6)
                self.efficacy.record(focus.sig, False)
            self.workspace.backprop(focus.key)

        # ── 预算用完：带着未决离场（边界二：绝不硬交）──────────────
        self.open_exits += 1
        return Thought("open", focus_key=current_focus.key if current_focus
                       else "", sig=current_focus.sig if current_focus else "",
                       steps=steps, confidence=best_score,
                       conflict=saw_conflict,
                       uncertainty=1.0 if guessed else 0.0)

    def semantic_facts_for(self, focus) -> list[tuple[str, str]]:
        if self.semantic is None:
            return []
        return [(k, f["value"]) for k, f in self.semantic.facts.items()
                if (k in focus.text) or (focus.term and k in focus.term)]

    def _on_commit(self, focus, cand: Candidate) -> None:
        if self.drives is not None:
            try:
                name, _ = self.drives.dominant()
                self.drives.satisfy(name, 0.3)
            except Exception:
                pass
        if self.goals is not None and focus.kind == "goal":
            g = self.goals.get(focus.key)
            if g is not None:
                self.goals.advance(focus.key, 0.5, note="反思循环提交")

    def stats(self) -> dict:
        d = self.workspace.stats()
        d.update({
            "think_runs": self.runs,
            "think_steps": self.steps_total,
            "think_rejected": self.rejected,
            "think_committed": self.committed,
            "think_open_exits": self.open_exits,
            "think_self_corrects": self.self_corrects,
            "think_blind_commits": self.blind_commits,
            "think_organ_commits": self.organ_commits,
        })
        return d
