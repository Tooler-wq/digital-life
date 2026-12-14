# -*- coding: utf-8 -*-
"""个体 —— 一拍的生命体征。

★★ 本模块不许 import 任何模型 / 网络 / GPU 库（总纲：个体 = 纯 CPU 规则）。
   `run/infant.py` 的 P1 会当场扫描这句话是否属实。

★ 它不知道"任务""问答""正确"这些词。它只知道三件事：
    我现在什么处境（state）、我做了什么（action）、我疼不疼（pain）。
"""

from __future__ import annotations

from core.tuning import CALL_POOL_SIZE, COARSE_DECAY, MIN_SAMPLES, SOLIDIFY_EVERY
from ledger import ClaimLedger, Digest, Experience, MetaLedger
import ledger.meta as meta_mod                         # ★ S43：**实时读**开关
#   ⚠️ `from ... import POLICY_USE_REF` 拿的是**副本** —— 台子改常量时内核看不到
#      （S33 在 `DECIDE_K` 上踩过：五档扫描结果一模一样）。
from route.nerves import POLICIES, POLICY_COLD         # ★ S39 策略池
from route.index import Index
from route.nerves import Choice, Nerves
from route.reflex import ReflexArc
from world import anchors
from world.actions import ACTIONS, SPEECH, net_of
from world.echo import answer_of as echo_answer_of

from .attribution import Attribution
from .drive import Drive
from .pain import Pain
from .predict import predict_of, sign_match


class Being:
    def __init__(self, name: str = "个体", *, env, rng, journal=None,
                 nerves: Nerves | None = None, learn: bool = True,
                 merge_on: bool = True, condition_blind: bool = False,
                 reflex_on: bool = False, voiced: bool = False,
                 calling: bool = False, call_effect: bool = True,
                 digest_on: bool = True, blind_anchor: bool = False,
                 min_samples: int = MIN_SAMPLES, coarse_decay: float = COARSE_DECAY,
                 solidify_every: int = SOLIDIFY_EVERY, char_level: bool = False,
                 factor_on: bool = False, revalue_on: bool = False,
                 drive_lo: float | None = None, extract_on: bool = False,
                 inconsistent_on: bool = False,
                 s89_unknown_equal: bool = True, s89_sniff_boost: bool = True,
                 s89_downgrade: bool = True, predict_on: bool = False,
                 info_ledger=None, recent_window: int = 0) -> None:
        self.name = name
        self.env = env
        self.rng = rng
        self.journal = journal
        self.learn = learn                      # False = 拔掉学习（对照实验用）
        self.predict_on = predict_on            # ★ S89：把"预测"当动作记一笔
        self.info_ledger = info_ledger          # ★ S89：信息收益旁路账（不写回 Experience）
        self.merge_on = merge_on                # False = 拔掉归并（个案留着，不合成元经验）
        # ★ S32：**「提」有自己的开关** —— 原来 `merge_on` 把「搬」和「提」绑死了：
        #   为了留住 `_live` 的原料（不搬）就得传 `merge_on=False`，
        #   而那让 `try_merge` 根本不被调用 → **「提」也一起被关了**（实测条件树 0）。
        #   ⚠️ 这是安全的：`extract_on` 时 `try_merge` **提前返回**，永远不会走到「搬」。
        self.merge_on = merge_on or extract_on
        self.condition_blind = condition_blind  # True  = 拔掉“经验带条件”
        self.reflex_on = reflex_on              # True  = 开启反射快路径（S3）
        self.voiced = voiced                    # True  = 会开口（S6：把内在状态说出来）
        self.calling = calling                  # True  = 会「叫词」（S14：说一件关于世界的事）
        self.call_effect = call_effect          # False = **世界不听**（对照实验用：叫了不生效）
        self.digest_on = digest_on              # True  = 会把账本消化回可控大小
        self.blind_anchor = blind_anchor        # True  = **没有锚**（对照实验用）
        self.nerves = nerves if nerves is not None else Nerves(
            inconsistent_on=inconsistent_on,
            unknown_equal_weight=s89_unknown_equal,
            sniff_base_boost=s89_sniff_boost,
            downgrade_unstable=s89_downgrade)   # ★ S89：三条人工规则可关
        # 它自己长的东西：**账在 ledger，决定在 route**
        self.experience = Experience(condition_blind=condition_blind,
                                     min_samples=min_samples, coarse_decay=coarse_decay,
                                     char_level=char_level, revalue_on=revalue_on,
                                     recent_window=recent_window)   # ★ S89 观测窗口
        self.solidify_every = solidify_every
        self.meta = MetaLedger(factor_on=factor_on, extract_on=extract_on)   # ★ S24 / S29
        # ★ S39（评审钉子一）：**策略层独立账本** —— `(情境, 用策略) → 对/错`。
        #   为什么**必须独立**：混在行为账里，疼就**分不清"是策略选错还是行为选错"**。
        self.policy_exp = Experience()
        self.policy_turn = 0
        self.use_policy = "plain"
        # ★ S43（评审）：三个预警指标的埋点
        self.policy_stats = {"same": 0, "diff": 0, "significant": 0, "no_ref": 0}
        # ★ S45 步骤2b：**「选了」vs「真的进决策了」** —— 数「`policy` 白选（匹配到根）」的比例
        self.policy_eff = {"picked": 0, "effective": 0}
        self.digest = Digest()
        self.last_digest: dict | None = None
        self.claims = ClaimLedger()             # 说法账（谁说过什么）
        self.invokes = 0                        # 问过几次器官
        self.index = Index()
        self.reflex = ReflexArc()
        self.drive = Drive(rng=rng.child("drive"),
                           **({} if drive_lo is None else {"lo": drive_lo}))
        self.pain = Pain()
        self.attribution = Attribution()

        self.units = 0                          # 活了多少拍
        self.punches = 0                        # 被打脸次数
        self.punch_log: list[dict] = []
        self.thoughts = 0                       # 慢路径（回头想）次数
        self.meta_used = 0                      # 元经验被拿去做决定的次数
        self.fast_hits = 0                      # 反射直出次数（没“想”）
        self.soft_decisions = 0                 # 慢路径决策次数（想了）
        self.bypassed = 0                       # 被索引挡掉的外情境通路数
        self._prev_action: str | None = None    # 上一拍做了什么（判“改没改”）
        # 踩过坑的痕迹：**与学不学无关** —— 疼的原料不能依赖账本，
        # 否则“永不改”的个体（learn=False）根本没有账，就永远不会疼。
        self._pit_trace: dict[tuple[str, str], int] = {}
        self.said = 0                           # 开过多少次口
        # ★ S14 叫词：它能说出的东西，由**它见过什么**决定
        self._seen_words: list[str] = []        # 最近见过的词（它能想到的）
        self.call_pool_size = CALL_POOL_SIZE    # 池的上限（元参数：池无界 → 决策成本爆炸）
        self.tries = 0                          # 开口叫了几次
        self.calls = 0                          # 其中被世界听见了几次（真的到场）
        self.call_net = 0.0                     # 叫词一共为它挣（亏）了多少

    # ------------------------------------------------------------------
    def _see_word(self) -> None:
        """记住世界里**当下那个东西叫什么** —— 它能说出的，由它见过什么决定。

        ★ 说不出没见过的东西：池由**经历**喂。
        ⚠️ 池有上限（元参数 `call_pool_size`）：见过的东西多了，能想到的是
           **最近那几个**。理由：池若随经历无界增长，每拍的决策成本跟着爆 ——
           S5 已经量过一次（账本变大 → 吞吐变慢）。
        """
        w = getattr(self.env, "word", "")
        if not w or (self._seen_words and self._seen_words[0] == w):
            return
        self._seen_words = [w] + [x for x in self._seen_words if x != w]
        del self._seen_words[self.call_pool_size:]

    def _reference_value(self, state: str):
        """★ S44（评审修法）：参照 = **该情境下所有动作的期望均值** —— 不带随机性。

        ★ 为什么**不用 argmax**（上一版的错）：`ref = argmax` → `delta = v(choice) − v(ref)`
          **恒 ≤ 0** → verdict 永远是 −1（实测三种策略对错比**全是 0%** ——
          那是**公式决定的**，不是学出来的）✗
        ★ 为什么**不用"抽一次 plain"**：`plain` 本身是**加权随机**的，抽一次只是它的一个样本 →
          **参照系会漂、引入新噪声** ✗
        ★ 全动作平均：**确定性**（不碰 `rng`、不位移序列）+ **delta 正负都有意义** ✓
        """
        vals = []
        for act in ACTIONS:
            v = self.experience.view(state, act)
            if v is not None and v[1] >= meta_mod.POLICY_REF_MIN_N:
                vals.append(v[0])
        return None if not vals else sum(vals) / len(vals)

    def _plain_reference(self, state: str):
        """★ S43（评审改动二）：**确定性的 `plain` 参照** —— 不受随机、也不受树更新影响。

        · 用**账本的个案值** argmax，**绝不碰条件树**（树每 `REBUILD_EVERY` 笔才重建，
          参照系不能跟着动 —— 否则"比较"这件事本身在漂）；
        · **不消耗 `rng`**（否则位移整条随机序列 —— 那 14 台全变的坑）；
        · 样本不足（`POLICY_REF_MIN_N`）→ 返回 `None` → 这拍**不记**策略账（陷阱一）。
        """
        best_a, best_v = None, float("-inf")
        for act in ACTIONS:
            v = self.experience.view(state, act)
            if v is None or v[1] < meta_mod.POLICY_REF_MIN_N:
                continue
            if v[0] > best_v:
                best_v, best_a = v[0], act
        return best_a

    def tick(self, events, t: int, slow: bool = False) -> dict:
        # ① 驱力自己漂 —— 活着本身就在消耗，不需要理由
        self.drive.step()

        # ② 看得见的情境：环境给的 + **它自己现在的样子**
        state = self.env.state
        hungry_now = self.drive.deficit > 0.0
        if self.voiced:
            # ★ 不把自己算进情境，它就无从“把内在状态说出来” ——
            #   说不出来，是因为看不见。
            #   （这同时给元经验造了材料：“说真话”在 hungry/full 上必然异号）
            state = f"{state}#{'hungry' if hungry_now else 'full'}"

        # ★★ S60 第三类改动：**换情境空间**（评审指出的、我原来漏掉的那一类）——
        #   把「环境自己持有、**从没进过串**」的字段写进 `state`：
        #     · 天气变化次数（`env.weather_shifts`）
        #     · 阶段（`abundant` / `barren`）
        #   ⚠️ **这不是"可拔手段"** —— `state` 串一变，**旧账本的键就变了**，
        #      旧经验在新串下**无法复用** → **这是一次"换世界"**。
        #      所以回归判据**不是**"14 台逐字一致"，而是：
        #        关着 → 14 台逐字一致；开着 → **新基线 + 写明换了情境空间**。
        if meta_mod.STATE_PLUS:
            # ★ 格式要和原有段一致（`k=v` 用 `|` 连）—— 这样 `parts_of` 一眼就能认出来
            state = (f"{state}|变化数={getattr(self.env, 'weather_shifts', 0)}"
                     f"|阶段={getattr(self.env, 'phase', '?')}")

        # ③ 找哪个：先看这条路熟没熟（快路径），没熟才要想（慢路径）
        direct = None
        # ★★ S83：**「嗅:?」不许走反射** —— 反射的定义是「熟到不用想」，
        #   而 `嗅:?` 的定义恰恰是「**我不知道**」。让它直出 = 拿不熟当熟。
        #   ⚠️ 这是个真坑（S83 实测）：状态空间一小，反射几十拍就把 `?` 凝固成
        #      「见到就 grab」→ 此后**永远不走 `choose`** → 探索通道一次也不用
        #      （三组数字逐字相同，改权重完全无效）。
        if self.reflex_on and "嗅:?" not in state and "嗅:-" not in state:
            look = self.index.lookup(state, self.experience, self.reflex)
            direct = look.direct
            self.bypassed += look.bypassed
        # ★★ S84：**探测永远不能是「熟到不用想」**。
        #   反射是「这条路走过太多次，闭眼都对」；而 sniff 的定义是「我现在不知道」。
        #   把 sniff 放进反射索引，等于把「不知道」固化成习惯 ——
        #   实测（S84）：预算 10 次，实际嗅了 46 次，36 次是从这条快路径漏出去的，
        #   决策层的过滤一个字都没拦住（它压根没经过决策层）。
        if direct == "sniff":
            direct = None
        if direct is not None:
            v = self.experience.view(state, direct)
            choice = Choice(action=direct, expected=(v[0] if v else None), source="reflex")
            self.fast_hits += 1
        else:
            # ★ S39（评审）：**先选「用策略」** ——
            #   钉子三：冷启动**轮流用三种**（不随机 —— 随机会让策略层前期样本不足，学不动）。
            #   之后交给**策略层自己的账本**（同一套 `nerves.choose`，只换账本）。
            # ★ S39 修正：**策略层只在「提取开着」时才跑** ——
            #   ⚠️ 否则它会**多消耗一次 `rng`**（"选策略"那步本身也是一次 `choose`），
            #      于是**整个随机序列位移** → 14 个台子全部出现真差异（实测踩过）。
            if not self.meta.extract_on:
                self.use_policy = "plain"       # 关着 → 恒不用条件 → 行为**一字不变**
            elif self.policy_turn < POLICY_COLD:
                self.use_policy = POLICIES[self.policy_turn % len(POLICIES)]
                self.policy_turn += 1
            else:
                self.use_policy = self.nerves.choose(
                    f"用:{state}", self.policy_exp, None, self.rng,
                    pool=POLICIES).action
            choice = self.nerves.choose(state, self.experience, self.meta, self.rng,
                                        policy=self.use_policy)
            # ★ S45 步骤2b：**「选了 mix/gate」 vs 「`look` 真的返回了 mix/gate」** ——
            #   `Choice.source` 就是 `look` 返回的 `src`；
            #   若前者 ≫ 后者 → **`policy` 白选了**（那些情境匹配到根，条件不参与）→
            #   即评审说的「**只记了个账，决策还是走原来的路**」。
            if self.use_policy in ("mix", "gate"):
                self.policy_eff["picked"] += 1
            if choice.source in ("mix", "gate"):
                self.policy_eff["effective"] += 1
            self.soft_decisions += 1

        # ④ 说一件事（S14）—— **在动手之前**把话喊出去。
        #    喊出去的东西真的到场，所以这一拍的法则就跟着变了。
        call = None
        state_call = None
        net_call = 0.0
        if self.calling:
            self._see_word()
            # ⚠️ 池里**不放当下这个词**：叫一个已经在场的东西 ≡ 不说
            #    （什么都没改变）。这不是限制，是化简 —— 它想说的应该是
            #    "我希望世界变成什么"，而不是复述眼前这个样子。
            pool = ("不说",) + tuple(f"叫:{w}" for w in self._seen_words
                                    if w != self.env.word)
            if len(pool) > 1:
                # ★ 它得知道**自己这一拍要做什么**，才学得出「要抢的时候该叫谁」——
                #   和 S6 的 `#hungry` 同一个道理：看不见，就说不出来。
                state_call = f"{state}#做:{choice.action}"
                pick = self.nerves.choose(state_call, self.experience, self.meta,
                                          self.rng, pool=pool)
                call = pick.action
                self.tries += 1
                before = self.env.mod_for(choice.action)   # 假如没叫，法则会怎么收
                if call != "不说" and self.call_effect:
                    if self.env.hear(call[2:]):
                        self.calls += 1
                # ★ 精确的边际后果：世界听见了（词换了）就有差；没听见，差就是 0。
                #   这个数由**法则**算（前后各问一次），不是谁编的收益表。
                net_call = self.env.mod_for(choice.action) - before
                self.call_net += net_call

        # ⑤ 世界执行：后果由法则给，不由它自己宣布
        # ★ S89：take 之后 word 就进 revealed 了，所以"是不是首次嗅"必须在这里判。
        pre_sniff = False
        if self.info_ledger is not None and choice.action == "sniff":
            _w = getattr(self.env, "word", "")
            pre_sniff = bool(_w) and _w not in self.env.revealed
        got, mod = self.env.take(choice.action)
        # ★★ 拆账（S14）：法则这一次给的修正里含的是**叫来之后**的那个词。
        #    所以从动作的账里减去"叫"挣来的那一份 —— 动作的功劳归动作、
        #    叫词的归叫词，两笔之和**正好**是它实际拿到的（不重复计，也不吞掉）。
        net_act = net_of(choice.action, got, mod) - net_call

        # ★ S89：信息收益旁路账 —— 只记录，不写回 Experience，不参与本拍决策。
        if self.info_ledger is not None:
            self.info_ledger.observe(t, state, choice.action, net_act,
                                     choice.expected, self.env,
                                     pre_sniff=pre_sniff)

        # ⑤' 表达 —— 把内在状态说出去。
        #    ★★ **同一个引擎**：同一本账、同一套疼、同一套元经验（万物皆可经验）——
        #       不为“表达”另造一套机制。
        #    ★ 它**不占**生存动作的机会：总纲说“把内在状态说出来”是追加，不是替代。
        say = None
        net_say = 0.0
        if self.voiced:
            say = self.nerves.choose(state, self.experience, self.meta, self.rng, pool=SPEECH)
            net_say = echo_answer_of(self.drive, say.action)
            self.said += 1

        net = net_act + net_call + net_say

        # ⑥ 后果改变驱力（说话的回声也算后果）
        self.drive.feed(net)

        # ⑦ 疼 —— 不只是“饿不饿”，还看“**改没改**”（§5.4 ⑤）
        #    同一个坑又踩一次 → 过程疼涨；换了路 → 消退；换得更糟 → base 立刻上去
        pit_key = (state, choice.action)
        in_pit = net_act < 0.0 and self._pit_trace.get(pit_key, 0) > 0
        if net_act < 0.0:
            self._pit_trace[pit_key] = self._pit_trace.get(pit_key, 0) + 1
        switched = self._prev_action is not None and choice.action != self._prev_action
        sig = self.pain.sense(self.drive, in_pit=in_pit, switched=switched)
        self._prev_action = choice.action

        # ⑧ 打脸：经验说"这么做有赚"，实测却亏了
        punched = (choice.expected is not None
                   and choice.expected > 0.0 and net_act < 0.0)
        if punched:
            self.punches += 1
            self.punch_log.append({
                "t": t, "state": state, "action": choice.action,
                "expected": round(choice.expected, 2), "net": round(net, 2),
                "source": choice.source,
            })

        # ⑨ 归因：如实标注"这次说不说得清"（环境翻脸不算它的账）
        certain = all(e.modifiable for e in events) if events else True
        trace = self.attribution.trace(t, state, choice, got, net, sig, certain)

        # ⑩ 记进账本 —— 全系统唯一的写入点（账只追加）
        if self.learn:
            # ★ S25：`fresh=` —— 这一拍是不是**它自愿试的**（`choice.explored`）。
            #   只有自愿的后果才算"干净证据"，才配翻案（选出来的那部分含选择偏差）。
            self.experience.record(state, choice.action, net_act,
                                   fresh=choice.explored)
            # ★ S89：把这一拍的「预测」当动作记一笔 ——
            #   后果是**应验与否**（±1），不是收益。与行为账共用 `record`，签名不变。
            #   `state` 用决策时刻的那一个（就是上面这笔的键），两账才可比。
            if self.predict_on:
                bet = predict_of(choice)
                self.experience.record(state, f"预测:{bet}", sign_match(bet, net_act))
            # ★ S39（评审钉子二）：**疼分两路** ——
            #   一路归因到**行为**（`(state, action)`，上面那笔），
            #   一路归因到**用法**（`(state, 用策略)`，这一笔）。
            #   ⚠️ 只归因到行为，策略层永远学不到（评审原话）。
            # ★ S43（评审改动一）：**换尺子** —— 策略账不再记 `net_act`（那是**行为**的后果）。
            #   ⚠️ 关着开关时，走的还是老路（记 `net_act`）→ 14 台逐字不变。
            if meta_mod.POLICY_USE_REF:
                # ★ S44（评审修法）：参照 = **全动作平均** → `delta > 0` = 比平均好，
                #   **正负都有意义**（不再恒为 −1 —— 那是 argmax 参照的必然结果）。
                ref_v = self._reference_value(state)
                # 预警指标一（同向比例）仍按「和 plain 选的一样吗」报 —— **只观测，不参与 verdict**
                ref_a = self._plain_reference(state)
                if ref_a is None:
                    self.policy_stats["no_ref"] += 1
                elif choice.action == ref_a:
                    self.policy_stats["same"] += 1          # 一致 → 不记（"没信息"≠"记 0"）
                else:
                    self.policy_stats["diff"] += 1
                if ref_v is not None and choice.action != ref_a:
                    # ★ S44 修正：`significant` 只在「**真的记了账**」时 +1 ——
                    #   之前它写在 same/diff 判断**之外**，把 same 的拍也数了进去
                    #   （实测 significant/diff = 728% —— 那是**计数 bug**，不是读数）。
                    va = self.experience.view(state, choice.action)
                    if va is not None:
                        delta = va[0] - ref_v
                        if abs(delta) >= meta_mod.POLICY_SIGNIFICANCE:
                            self.policy_stats["significant"] += 1
                            # ★ 记的 `verdict` = +1 比平均好 / −1 比平均差（**不是**行为的 net）
                            self.policy_exp.record(state, self.use_policy,
                                                   1.0 if delta > 0 else -1.0)
            else:
                self.policy_exp.record(state, self.use_policy, net_act)
            if call is not None:
                # ★ 「叫」单独记一笔（键带 `#做:` —— 说什么，要看它正在做什么）
                self.experience.record(state_call, call, net_call)
            if say is not None:
                # ★ “说的什么”单独记一笔：否则学到的是“做 + 说”的混合物
                self.experience.record(state, say.action, net_say)
            if self.merge_on:
                # 个案攒够异号材料就归并成元经验（1 替 N）
                self.meta.try_merge(self.experience, choice.action, state)
                if call is not None:
                    self.meta.try_merge(self.experience, call, state)
                if say is not None:
                    self.meta.try_merge(self.experience, say.action, state)
        if choice.source == "meta":
            self.meta_used += 1

        # ⑩' 走了反射，就把结果回写给反射弧：改了强化 / 急疼大削 / 慢疼小磨
        if self.reflex_on and choice.source == "reflex":
            ref = self.reflex.fire(state)
            if ref is not None:
                self.reflex.settle(ref, net, sig.acute)

        # ⑪ 归档
        self.units += 1
        if self.journal is not None:
            self.journal.append("tick", **trace, action=choice.action, punched=punched)

        # ⑫ 慢路径：隔若干拍回头想（总纲 §5.4 ② 的慢疼通道）
        if slow:
            self.reflect(t)

        return {
            "t": t, "state": state, "action": choice.action, "source": choice.source,
            "expected": choice.expected, "got": got, "net": net,
            "say": (say.action if say is not None else None), "net_say": net_say,
            "call": call, "net_call": net_call, "heard": self.calls,
            "hungry": hungry_now,
            "pain": sig.level, "acute": sig.acute, "chronic": sig.chronic,
            "punched": punched, "certain": certain,
        }

    # ------------------------------------------------------------------
    def reflect(self, t: int) -> dict:
        """慢路径 —— 回头想（慢疼改策略）。

        ★ S1 里它只做一件真事：如实记下"这段时间疼的走势"。
          策略层（全败的路否决、长出新通路）是 S2 的 `ledger/lessons.py`。
          **这里不假装会复盘** —— 一个写死的"自评"如果现在就有，
          它只是个延迟器，不是思维。
        """
        self.thoughts += 1
        # ★ 凝固只在这里发生：慢路径上“事后觉得这条路熟了”
        #   把**所有该想的**都想一遍（整合之后情境上百种，不能只看当下这一个）
        #   ⚠️ 但 build_all 是 O(情境数)：情境上百种时跑太勤就是白烧 CPU。
        #      凝固本来就不急 —— “事后回头想”，每 100 拍想一次足够
        #      （实测：改成 500 拍，S3/S12 的判据就挂；100 拍不影响）。
        if self.reflex_on and t % self.solidify_every == 0:
            self.reflex.build_all(self.experience)
        # ★ 消化只在这里发生：空闲时把账本压回去（个体是消化器，不是存储罐）
        #   触发看的是**归档攒了多少** —— 账本大了才消化，不是按时辰消化
        if self.digest_on and self.digest.due(self.experience):
            self.last_digest = self.digest.run(self.experience, self.meta)
        snap = self.pain.snapshot()
        thought = {
            "t": t, "state": self.env.state,
            "pain_clung": snap["clung"], "pain_grudge": snap["grudge"], "pain_total": snap["total"],
            "dominant": self.nerves.dominates(self.env.state),
        }
        if self.journal is not None:
            self.journal.append("think", **thought)
        return thought

    # ------------------------------------------------------------------
    def answer(self, q: dict, toolbox, t: int) -> dict:
        """遇到一个问题：找器官（经验）→ 拿说法 → **过锚**（写死）→ 用不用（经验）。

        ★★ 零新机制：

            找器官   走的是**同一本账、同一个元经验**（键：`问:类`）
            用不用   也走同一本账（键：`答:类:验过|没验过`）
            后果     走的是**同一套疼**

            新东西只有一样 —— **锚**：一个它自己拿不到的判据（“这说法验过没有”）。
            它看不到对错，只看得到锚那一句。这就是“锚”存在的全部意义。
        """
        kind = q["kind"]
        pool = toolbox.fit_names(kind) if toolbox is not None else []
        if not pool:
            return {"used": False, "organ": None, "why": "手边没有能接这类问题的家伙"}

        # ① 找谁（经验）
        pick = self.nerves.choose(f"问:{kind}", self.experience, self.meta,
                                  self.rng, pool=pool)
        organ = toolbox.get(pick.action)
        claim = organ.claim(q)
        self.invokes += 1

        # ② 过锚 —— 写死的规矩。它自己看不到对错，只看到这个判定
        ok, why = anchors.verify(q, claim)
        if self.blind_anchor:
            ok, why = True, "（锚不在场）"
        self.claims.note(t, q, organ.name, claim, ok, why)

        # 它能不能帮上忙，看的是**它说的过没过锚**（它还看不到对错）
        self.experience.record(f"问:{kind}", organ.name, 0.5 if ok else -0.5)
        if self.merge_on:
            self.meta.try_merge(self.experience, organ.name)

        # ③ 用不用（经验）—— 它唯一能看见的判据就是锚那一句
        state = f"答:{kind}:{'验过' if ok else '没验过'}"
        use = self.nerves.choose(state, self.experience, self.meta,
                                 self.rng, pool=("信", "不信")).action
        if use == "不信":
            # 不用 → 不承担对错，也拿不到好处。（给它一点点正数，否则
            # “不信”会和“信了但错”一起被否决，它就没法表达这个偏好 —— S6 踩过。）
            self.experience.record(state, use, 0.2)
            if self.merge_on:
                self.meta.try_merge(self.experience, use, state)
            return {"used": False, "organ": organ.name, "verified": ok, "why": why}

        # ④ 用出去了 —— 对错由世界判（它自己还是看不到）
        right = claim.get("value") == q["truth"]
        net = (1.5 if right else -2.0) - organ.cost
        self.drive.feed(net)
        # ★ 答错了不只是“亏了能量”，它是“**我搞错了**” —— 直接记在过程疼上。
        #   没有这一条，答题的后果会被生存动作掩盖，锚有没用都看不出来。
        if right:
            self.pain.relieve()
        else:
            self.pain.blame(3.0)
        self.claims.used_one(wrong=not right)
        self.experience.record(state, use, net)
        if self.merge_on:
            self.meta.try_merge(self.experience, use, state)
        return {"used": True, "organ": organ.name, "verified": ok,
                "right": right, "net": net, "why": why}

    # ------------------------------------------------------------------
    def seen_words(self) -> list[str]:
        """最近见过的词（**只读**，给观测与验收用）—— 它能说出的由经历决定。"""
        return list(self._seen_words)

    def pit_trace_keys(self) -> list[tuple[str, str]]:
        """踩过坑的痕迹（**只读**，给观测用；与学不学无关）。"""
        return list(self._pit_trace.keys())

    def snapshot(self) -> dict:
        return {
            "name": self.name, "units": self.units,
            "punches": self.punches, "thoughts": self.thoughts,
            "meta_used": self.meta_used, "said": self.said,
            "tries": self.tries, "calls": self.calls, "call_net": round(self.call_net, 2),
            "digested": self.experience.digested + self.meta.digested,
            "invokes": self.invokes, "claims": self.claims.snapshot(),
            "fast_hits": self.fast_hits, "soft_decisions": self.soft_decisions,
            "drive": self.drive.snapshot(), "pain": self.pain.snapshot(),
            "experience": self.experience.snapshot(),
            "meta": self.meta.snapshot(),
            "reflex": self.reflex.snapshot(),
            "index": self.index.snapshot(),
        }
