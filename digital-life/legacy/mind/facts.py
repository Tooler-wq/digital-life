"""事实卡 —— 「学过的知识」的账本。（规格 §25.1，知识内化）

═══════════════════════════════════════════════════════════════════
  自主学习缺的后两环之一：自己补 → 沉淀
═══════════════════════════════════════════════════════════════════

§16–§24 造完了整条应答与自主通路，但有一个缺口一直没人管：

    问「光合作用是什么」→ 器官答了 → 挂起 / 交出去
    下次**再问同一句** → 又要重新花钱（上网 2000ms / 云端 30000ms）

活物不是这样的。查过一次、核实过的东西，第二次应该**张口就来** ——
不是因为它聪明，是因为它**记了**。本章把"查到的答案"沉淀成**事实卡**：

    学过 = 「问题 → 答案（来源 + 证人）」的一张卡，落进账本
    会用 = 下次同类问题，先翻卡（2ms），翻到就不用再惊动外人

⚠️ 它是**记忆**，不是神谕。卡上的内容是"别人说的、有证人点过头的话"，
   所以 `facts` 器官 `exact=False` —— 翻出来的照样走 §18/§22 的老闸门，
   一行信任机制都不新增。

═══════════════════════════════════════════════════════════════════
  ⚠️ 本账本唯一的一条铁律：**没有证人的话，绝不成卡**
═══════════════════════════════════════════════════════════════════

写卡的**唯一**入口是 `learn(verified=True)`，而 verified=True 只有两处来源：

    ① §18 结案 —— 待核实候选被证人（人 / 精确器官）坐实（`pending.verify`）
    ② §22 判审定案 —— 锚 = 精确器官（`anchor == "exact"`）

为什么这么死板？因为**真值传染**（§18.3）：一张没核实的卡不是一条脏数据，
它是一个**会主动繁殖的污染源** —— 翻卡通路比上网便宜，于是它会**优先**
被命中，然后被当前提拿去推下游。错了都不知道错在哪儿。

所以：
    web / cloud / llm 随口给的说法   → 不许成卡（blocked 计数，程序恒 ≥ 0）
    有证人点过头 / 精确锚定过的      → 成卡，卡上**留着证人是谁**

卡被**证伪**怎么办？§18 的 refuted 不写成卡；已经写成的卡靠
`source` / `witness` 留痕，观测仪看得见它是谁说的 —— 不做静默删除。
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

# ═══════════════════ 问题归一化 ═══════════════════
#
# 「光合作用是什么」「光合作用是怎么回事」「请问光合作用是什么？」
# 是**同一张卡**。归一化 = 去空白标点 + 迭代剥问句尾巴。
# 一次正则 + 几次 endswith，<0.1ms —— 翻卡必须比翻书便宜，否则白学。
_TAILS = ("是什么意思", "是怎么回事", "是什么", "什么是", "怎么回事",
          "是多少", "多少", "怎么办", "怎么算", "的意思", "请问",
          "告诉我", "到底", "究竟", "吗", "呢", "啊", "？", "?")
_PUNCT = re.compile(r"[\s，。、,.!！?？;；:：\"'「」『』（）()\[\]【】]+")
MIN_KEY = 2          # 归一化后比这还短的键不收 —— 「为什么」这种全是尾巴

# ⚠️ §26 实锤踩过：小数点当标点删掉，会把两个相差十倍的问题**合成一张卡**
#
#     「2.5 平方的铜线能带多少安」 ┐
#                                 ├→ 都归一化成「25平方的铜线能带多少安」
#     「25 平方的铜线能带多少安」 ┘
#
#   于是问 25 平方，翻出 2.5 平方的卡（20A）—— 还报着"复算过"的名头。
#   这就是 §18.3「自洽地错」的形状：错误被一层可信的外壳包住了。
#   根因是**以前没有带小数的领域**，这条一直没被触发。
#   修法：先把"数字之间的小数点"藏起来，删完标点再放回去。
_DOT_SAFE = "\x00"
_DOT = re.compile(r"(?<=\d)\.(?=\d)")


def _strip_punct(q: str) -> str:
    """去标点 —— 但**保住数字之间的小数点**（见上面那段）。"""
    t = _DOT.sub(_DOT_SAFE, str(q or ""))
    t = _PUNCT.sub("", t).lower()
    return t.replace(_DOT_SAFE, ".")


def normalize(q: str) -> str:
    t = _strip_punct(q)
    # 前缀套话也剥 —— 「请问」「告诉我」不带走，同一个问题就是两张卡了
    for head in ("请问", "告诉我", "你说", "你知道"):
        if t.startswith(head) and len(t) > len(head) + 1:
            t = t[len(head):]
    changed = True
    while changed:
        changed = False
        for tail in _TAILS:
            if t.endswith(tail) and len(t) > len(tail):
                t = t[:-len(tail)]
                changed = True
    return t


@dataclass
class FactCard:
    """一张「学过的知识」。

    ⚠️ `witness` 是这张卡的命根子：没有证人的卡根本不允许存在（见文件头
    铁律）。卡上留着"谁点过头"，将来翻了旧账才有得追。
    """
    key: str                       # 归一化后的问题（查卡键）
    query: str                     # 原始问题（给人看的）
    sig: str                       # 当时归在哪个桶
    answer: str                    # 卡上的说法
    source: str                    # 说法最初来自哪个器官（web / llm / cloud…）
    witness: str = ""              # 谁核实/点头的（人 / 精确器官 / judge:exact）
    born_at: float = 0.0
    support: int = 1               # 同一个问题又被核实过几次
    uses: int = 0                  # 翻出来用过几次（= 免网答对的次数）

    def __str__(self) -> str:
        return (f"「{self.query}」→「{self.answer[:40]}」"
                f"  来源={self.source} 证人={self.witness or '—'}"
                f"  支持={self.support} 用过={self.uses}")


class FactLedger:
    """事实卡账本。可拔掉 —— 拔掉后翻卡通路哑了，退回问外人（不崩）。"""

    def __init__(self, capacity: int = 200, attached: bool = True):
        self.cards: dict[str, FactCard] = {}
        self.capacity = capacity
        self.attached = attached
        # ---- 观测 ----
        self.learned = 0       # ★ 成卡的次数（= 真学会了一条知识）
        self.blocked = 0       # ★ 想成卡但没有证人、被铁律拦下的次数
        self.uses = 0          # ★ 翻卡命中、免问外人的次数

    # ---------------- 拔掉开关（§15.2） ----------------
    def detach(self) -> None:
        self.attached = False

    def attach(self) -> None:
        self.attached = True

    # ---------------- 写（唯一入口，带铁律闸门） ----------------
    def learn(self, query: str, sig: str, answer: str, source: str,
              verified: bool = False, witness: str = "", now: float = 0.0) -> bool:
        """把一条**被核实过的**说法沉淀成卡。

        ⚠️ `verified=False` 一律拒收 —— 这不是参数默认值给宽了，
        是整章的铁律：没有证人的知识不许进账本（真值传染，§18.3）。
        返回 False 表示"没学"，调用方不该假装它学了。
        """
        if not self.attached:
            return False
        if not verified:
            self.blocked += 1
            return False
        key = normalize(query)
        if len(key) < MIN_KEY or not str(answer or "").strip():
            return False
        old = self.cards.get(key)
        if old is not None:
            # 同一个问题又被核实了一次 → 支持数 +1，说法/证人以新的为准
            old.support += 1
            old.answer = str(answer)
            old.witness = witness or old.witness
            self.learned += 1
            return True
        if len(self.cards) >= self.capacity:
            # 卡满：扔支持数最低、最没人用的（遗忘是特征不是 bug，§5）
            victim = min(self.cards.values(), key=lambda c: (c.support, -c.uses))
            del self.cards[victim.key]
        self.cards[key] = FactCard(key=key, query=str(query), sig=sig,
                                   answer=str(answer), source=str(source),
                                   witness=str(witness), born_at=now)
        self.learned += 1
        return True

    # ---------------- 读 ----------------
    def hit(self, query: str) -> FactCard | None:
        """翻卡。精确键优先，退而求"你问我答"的双向包含。

        ⚠️ 双向包含只在键够长时才认（≥ 3 字），不然「跑步」这种键
        会沾上「跑步机怎么选」以外的所有含"跑步"的句子 —— 宁可翻空。
        """
        if not self.attached:
            return None
        key = normalize(query)
        if not key:
            return None
        card = self.cards.get(key)
        if card is not None:
            return card
        if len(key) >= 3:
            best = None
            for c in self.cards.values():
                if len(c.key) < 3:
                    continue
                if c.key in key or key in c.key:
                    if best is None or len(c.key) > len(best.key):
                        best = c          # 键最长的当答案 —— 最具体的那张
            return best
        return None

    def note_used(self, card: FactCard) -> None:
        card.uses += 1
        self.uses += 1

    # ---------------- 观测 ----------------
    def stats(self) -> dict:
        return {
            "facts_cards": len(self.cards),
            "facts_learned": self.learned,   # ★ 成卡次数
            "facts_uses": self.uses,         # ★ 免问外人的次数
            "facts_blocked": self.blocked,   # ★ 无证人被铁律拦下
        }

    def dump(self) -> list[str]:
        return [str(c) for c in
                sorted(self.cards.values(), key=lambda c: -c.support)]

    def to_json(self) -> list[dict]:
        return [asdict(c) for c in self.cards.values()]


# ═══════════════════ 为什么翻卡不是 Tool（一个差点犯的错） ═══════════════════
#
# 最初把翻卡包成 Tool 注册进阶梯（cost=2ms，排最前）。跑起来才发现两个坑：
#
#   ① 空账本的 miss 是常态 —— 学得越少 miss 越多，每 miss 一次 fails +1，
#      翻卡器官的可靠度被自己的"还没学到"毒化了。
#   ② 档 5 只试一家（§19 原设计）：翻卡 miss 之后整条阶梯就地弃答，
#      **排在后面的搜索/云端永远轮不到** —— 缓存挡住了正主。
#
# 两条坑是同一个误解：**卡是记忆，不是器官。** 公理 4 说记忆是唯一连续性
# 载体 —— 它长在内核里（档 1.5，反射之后、工具之前），不该有可靠度账，
# miss 也不该有任何代价（查记忆没查到，天经地义）。所以：
#     翻卡入口 = AnswerEngine / Agency 的档 1.5（直接调 `hit()`）
#     写卡入口 = PendingLedger.on_verified / 判定精确锚（带铁律闸门的 learn）
# 账本本身仍然可拔（detach → hit 返回 None → 失忆，但活着）。

def card_shown(card: FactCard) -> str:
    """翻出来的话怎么说出口 —— 来源和证人**必须**跟着一起说（§19 报出处）。"""
    return (f"我记得（{card.source}说的，{card.witness or '有人'}核实过）："
            f"{card.answer[:80]}")


# ═══════════════════ E1 护栏：模糊命中 ≠ 同一个问题 ═══════════════════
#
# 双向包含让卡从「精确记忆」泛化成了「主题记忆」——
# 「黑洞里面有什么」会命中「黑洞里面是什么」的卡。泛化是真省网费，
# 但问句里**带疑问词的部分**说明它问的和卡答的**不是一回事**
# （「里面温度是多少」也会得到奇点答案，还报着证人的名头）。
# 护栏：模糊命中的多余部分含疑问词 → 只当「相关的事」降级说出，
# 精确键命中不受影响（那是真的同一个问题）。
_QWORDS = ("什么", "怎么", "多少", "几", "哪", "谁", "为什么",
           "吗", "呢", "意思", "多大", "多长", "多高", "多远", "多重")


def is_related(query: str, card: FactCard) -> bool:
    """这次翻卡是「同一个问题」还是「沾着主题的另一问」。

    精确键命中 → False（就是它）。模糊命中时，问句去掉卡键之后
    剩下的部分带疑问词 → True（问的另有其事，卡只当参考）。

    ⚠️ 疑问词要查**轻归一化**的原文（只去标点、不剥尾巴）——
    normalize 会把「是多少」「冷吗」整个剥掉，疑问词就漏网了
    （探针 v2 实锤过这一格：「黑洞里面温度是多少」被当成了精确命中）。
    """
    key = normalize(query)
    if key == card.key:
        return False
    t = _strip_punct(query)          # ⚠️ 同样保住小数点，见 _strip_punct
    for head in ("请问", "告诉我", "你说", "你知道"):
        if t.startswith(head) and len(t) > len(head) + 1:
            t = t[len(head):]
    rest = t.replace(card.key, "", 1) if card.key in t else t
    return any(w in rest for w in _QWORDS)


def related_shown(card: FactCard) -> str:
    """沾着主题的另一问的话术 —— 降级为「相关的事」，不冒充答案。"""
    return (f"我想起一件相关的事（{card.source}说的，"
            f"{card.witness or '有人'}核实过）：{card.answer[:80]}"
            f"——不过你问的和这个不完全是一回事，只当参考。")
