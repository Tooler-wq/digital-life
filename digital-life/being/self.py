# -*- coding: utf-8 -*-
"""个体 —— 一拍的生命体征。

★★ 本模块不许 import 任何模型 / 网络 / GPU 库（总纲：个体 = 纯 CPU 规则）。
   `run/infant.py` 的 P1 会当场扫描这句话是否属实。

★ 它不知道"任务""问答""正确"这些词。它只知道三件事：
    我现在什么处境（state）、我做了什么（action）、我疼不疼（pain）。
"""

from __future__ import annotations

from ledger import Digest, Experience, MetaLedger
from route.index import Index
from route.nerves import Choice, Nerves
from route.reflex import ReflexArc
from world.actions import SPEECH, net_of
from world.echo import answer_of as echo_answer_of

from .attribution import Attribution
from .drive import Drive
from .pain import Pain


class Being:
    def __init__(self, name: str = "个体", *, env, rng, journal=None,
                 nerves: Nerves | None = None, learn: bool = True,
                 merge_on: bool = True, condition_blind: bool = False,
                 reflex_on: bool = False, voiced: bool = False,
                 digest_on: bool = True) -> None:
        self.name = name
        self.env = env
        self.rng = rng
        self.journal = journal
        self.learn = learn                      # False = 拔掉学习（对照实验用）
        self.merge_on = merge_on                # False = 拔掉归并（个案留着，不合成元经验）
        self.condition_blind = condition_blind  # True  = 拔掉“经验带条件”
        self.reflex_on = reflex_on              # True  = 开启反射快路径（S3）
        self.voiced = voiced                    # True  = 会开口（S6：把内在状态说出来）
        self.digest_on = digest_on              # True  = 会把账本消化回可控大小
        self.nerves = nerves if nerves is not None else Nerves()
        # 它自己长的东西：**账在 ledger，决定在 route**
        self.experience = Experience(condition_blind=condition_blind)
        self.meta = MetaLedger()
        self.digest = Digest()
        self.last_digest: dict | None = None
        self.index = Index()
        self.reflex = ReflexArc()
        self.drive = Drive(rng=rng.child("drive"))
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

    # ------------------------------------------------------------------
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

        # ③ 找哪个：先看这条路熟没熟（快路径），没熟才要想（慢路径）
        direct = None
        if self.reflex_on:
            look = self.index.lookup(state, self.experience, self.reflex)
            direct = look.direct
            self.bypassed += look.bypassed
        if direct is not None:
            v = self.experience.view(state, direct)
            choice = Choice(action=direct, expected=(v[0] if v else None), source="reflex")
            self.fast_hits += 1
        else:
            choice = self.nerves.choose(state, self.experience, self.meta, self.rng)
            self.soft_decisions += 1

        # ④ 世界执行：后果由法则给，不由它自己宣布
        got, mod = self.env.take(choice.action)
        net_act = net_of(choice.action, got, mod)

        # ④' 表达 —— 把内在状态说出去。
        #    ★★ **同一个引擎**：同一本账、同一套疼、同一套元经验（万物皆可经验）——
        #       不为“表达”另造一套机制。
        #    ★ 它**不占**生存动作的机会：总纲说“把内在状态说出来”是追加，不是替代。
        say = None
        net_say = 0.0
        if self.voiced:
            say = self.nerves.choose(state, self.experience, self.meta, self.rng, pool=SPEECH)
            net_say = echo_answer_of(self.drive, say.action)
            self.said += 1

        net = net_act + net_say

        # ⑤ 后果改变驱力（说话的回声也算后果）
        self.drive.feed(net)

        # ⑥ 疼 —— 不只是“饿不饿”，还看“**改没改**”（§5.4 ⑤）
        #    同一个坑又踩一次 → 过程疼涨；换了路 → 消退；换得更糟 → base 立刻上去
        pit_key = (state, choice.action)
        in_pit = net_act < 0.0 and self._pit_trace.get(pit_key, 0) > 0
        if net_act < 0.0:
            self._pit_trace[pit_key] = self._pit_trace.get(pit_key, 0) + 1
        switched = self._prev_action is not None and choice.action != self._prev_action
        sig = self.pain.sense(self.drive, in_pit=in_pit, switched=switched)
        self._prev_action = choice.action

        # ⑦ 打脸：经验说"这么做有赚"，实测却亏了
        punched = (choice.expected is not None
                   and choice.expected > 0.0 and net_act < 0.0)
        if punched:
            self.punches += 1
            self.punch_log.append({
                "t": t, "state": state, "action": choice.action,
                "expected": round(choice.expected, 2), "net": round(net, 2),
                "source": choice.source,
            })

        # ⑧ 归因：如实标注"这次说不说得清"（环境翻脸不算它的账）
        certain = all(e.modifiable for e in events) if events else True
        trace = self.attribution.trace(t, state, choice, got, net, sig, certain)

        # ⑨ 记进账本 —— 全系统唯一的写入点（账只追加）
        if self.learn:
            self.experience.record(state, choice.action, net_act)
            if say is not None:
                # ★ “说的什么”单独记一笔：否则学到的是“做 + 说”的混合物
                self.experience.record(state, say.action, net_say)
            if self.merge_on:
                # 个案攒够异号材料就归并成元经验（1 替 N）
                self.meta.try_merge(self.experience, choice.action)
                if say is not None:
                    self.meta.try_merge(self.experience, say.action)
        if choice.source == "meta":
            self.meta_used += 1

        # ⑨' 走了反射，就把结果回写给反射弧：改了强化 / 急疼大削 / 慢疼小磨
        if self.reflex_on and choice.source == "reflex":
            ref = self.reflex.fire(state)
            if ref is not None:
                self.reflex.settle(ref, net, sig.acute)

        # ⑩ 归档
        self.units += 1
        if self.journal is not None:
            self.journal.append("tick", **trace, action=choice.action, punched=punched)

        # ⑪ 慢路径：隔若干拍回头想（总纲 §5.4 ② 的慢疼通道）
        if slow:
            self.reflect(t)

        return {
            "t": t, "state": state, "action": choice.action, "source": choice.source,
            "expected": choice.expected, "got": got, "net": net,
            "say": (say.action if say is not None else None), "net_say": net_say,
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
        if self.reflex_on:
            self.reflex.build(self.env.state, self.experience)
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
    def pit_trace_keys(self) -> list[tuple[str, str]]:
        """踩过坑的痕迹（**只读**，给观测用；与学不学无关）。"""
        return list(self._pit_trace.keys())

    def snapshot(self) -> dict:
        return {
            "name": self.name, "units": self.units,
            "punches": self.punches, "thoughts": self.thoughts,
            "meta_used": self.meta_used, "said": self.said,
            "digested": self.experience.digested + self.meta.digested,
            "fast_hits": self.fast_hits, "soft_decisions": self.soft_decisions,
            "drive": self.drive.snapshot(), "pain": self.pain.snapshot(),
            "experience": self.experience.snapshot(),
            "meta": self.meta.snapshot(),
            "reflex": self.reflex.snapshot(),
            "index": self.index.snapshot(),
        }
