# -*- coding: utf-8 -*-
"""专业生态位实验 —— 空记忆起步 + 行业器官，看专业能力能不能自己长出来。（§26）

═══════════════════════════════════════════════════════════════════
  这个实验要回答的问题
═══════════════════════════════════════════════════════════════════

§25 长跑证明：**没证人的地方，卡恒为 0**。那么：

    如果一个专业领域里，权威来源是**可复算**的（载流量表、公式、单位），
    能不能让 §25 那条闭环在这个领域里真正跑起来 ——
    而且**一条事实都不预载**？

要看的六件事（每一条都对应一个可能崩掉的地方）：

    ① 空记忆起步，六个专业问题能不能答上并成卡
    ② 再问一遍，能不能免器官（翻卡，不花外呼）
    ③ 表里塞一条**越界**的错数据 → 复算拦不拦得住
    ④ 塞一条**换算因子不对**的错数据 → 十进制判据拦不拦得住
    ⑤ 把行业器官全拔掉 → 还活不活（该诚实弃答，但旧卡还在）
    ⑥ 审计：有没有绕过闸门的假卡（结构上应为 0）

⚠️ 错数据由本脚本**运行时注入**（monkeypatch），产品表里只放正确的数据 ——
   演示用的假货不许混进 `organs/trade.py`。
"""
import sys
sys.path.insert(0, ".")

from mind import classify, domain
from mind.facts import FactLedger, card_shown, related_shown
from mind.recompute import RecomputeGate
from organs import trade
from organs.toolbox import Toolbox

SEP = "─" * 62


class Expert:
    """最小可跑的专业通路：档 1.5 翻卡 → 器官 → 复算 → 写卡。

    刻意**不用**完整的 AnswerEngine —— 这里只验一条链，
    不引入 §16–§24 的其他机制，免得读数混在一起说不清。

    ⚠️ §26 F3 之后这里多了一步：题面先过**领域标注**（`domain_of`），
    再拿 (形状, 题材) 两个维度去挑器官 —— 而不是把题面改名成领域桶。
    """

    def __init__(self):
        self.tb = Toolbox(auto=False)
        self.tb.install_builtin({})               # calc / clock / lookup / cloud
        for t in trade.make_tools():
            self.tb.register(t)
        self.facts = FactLedger()
        self.gate = RecomputeGate()
        self.organ_calls = 0                      # 花掉的"外呼"次数
        self.unknown = 0                          # 诚实弃答次数

    def ask(self, q: str) -> tuple[str, str]:
        # ── 档 1.5：翻卡（记忆，不是器官）
        card = self.facts.hit(q)
        if card is not None:
            self.facts.note_used(card)
            return "memory", card_shown(card)

        # ── 器官。⚠️ 形状（§23）与题材（§26）是两个正交维度，分别去问。
        sig = classify.signature(q)
        dom = domain.domain_of(q)
        for t in self.tb.candidates(sig, domain=dom):
            self.organ_calls += 1
            out = self.tb.invoke(t, q)
            if not out.get("ok"):
                continue
            if not t.exact:
                return "organ", out.get("shown", "")
            # 精确器官 → 过复算闸门
            v = self.gate.check(out)
            if v.ok:
                self.gate.verified_card(self.facts, q, sig, out)
                return "organ+card", out.get("shown", "")
            # ⚠️ 核不过：**话照说（它是精确器官说的），但绝不入记忆**。
            #    并且把"我核不过"当场说出来 —— 这是本项目最看重的那种诚实。
            kind = ("复算不一致" if not v.why.startswith("没有")
                    else "复算不了")
            return ("organ-nocard",
                    f"{out.get('shown', '')}　⚠️ 但这条我{kind}（{v.why}），"
                    f"所以我不记它。")
        self.unknown += 1
        return "abstain", "这件事我这儿没有家伙能碰。"


QS = [
    "1.5 平方的铜线能带多少安",
    "2.5 平方铜线载流量是多少",
    "4 平方铜线能带多大电流",
    "6 平方的线载流量",
    "3 kW 换算成 W 是多少",
    "220V 下 3000W 的电流是多少",
]

print(SEP)
print("实验：把电工这个职业做成「生态位」——器官接进来，记忆空着")
print(SEP)
bucket = trade.register_domain()
print(f"领域骨头：独立标注层登记了「{bucket}」"
      f"（锚词 {len(trade.DOMAIN_ANCHOR)} + 弱词 {len(trade.DOMAIN_WEAK)}）")
print(f"         这是**人写的骨头**，性质和 §23 的 _SPLIT 表一样，不是学习。")
print(f"         它**不再是分类桶** —— §26 F3：题材和任务形状是两个维度。")
print(f"器官：{len(trade.make_tools())} 件行业器官（全部 exact，成本各 3ms）")
print(f"      其中「载流量」挑题材（只对用电规范上场），换算/公式两件是通用的。")
print(f"记忆：{len(Expert().facts.cards)} 张卡　← 空着起步")
print()

# ═════════ ① 第一轮：空记忆 + 器官 ═════════
print(SEP)
print("① 第一轮：六个专业问题（记忆是空的，只能问器官）")
print(SEP)
e = Expert()
for q in QS:
    via, ans = e.ask(q)
    print(f"  [{via:<11}] {q}")
    print(f"                {ans}")
print()
print(f"  器官调用 {e.organ_calls} 次 ／ 成卡 {len(e.facts.cards)} 张 ／ "
      f"复算通过 {e.gate.verified} 次")

# ═════════ ② 第二轮：同一批问题再问一遍 ═════════
print()
print(SEP)
print("② 第二轮：同样的问题再问一遍（该走记忆，不该再花外呼）")
print(SEP)
before = e.organ_calls
for q in QS:
    via, ans = e.ask(q)
    flag = "★" if via == "memory" else " "
    print(f" {flag}[{via:<11}] {q}")
print()
print(f"  这一轮器官调用 {e.organ_calls - before} 次　← 应为 0")

# ═════════ ③ 越界错数据 ═════════
print()
print(SEP)
print("③ 往规范表里塞一条**越界**的错数据（10 mm² 写成 140A）")
print(SEP)
good = trade.AMPACITY[10.0]
trade.AMPACITY[10.0] = 140.0        # 140/10 = 14 A/mm²，超过物理上界 11
out = trade.ampacity(10.0)
print(f"  手册说：{out['shown']}")
v = e.gate.check(out)
print(f"  复算判：{'通过' if v.ok else '★拦下'}  —— {v.why}")
via, ans = e.ask("10 平方的铜线载流量")
print(f"  问它：「10 平方的铜线载流量」→ [{via}]")
print(f"        {ans}")
print(f"  卡里有这条吗：{'★有（不该有！）' if e.facts.hit('10 平方的铜线载流量') else '没有 ✓'}")
trade.AMPACITY[10.0] = good         # 复原

# ═════════ ④ 换算因子错数据 ═════════
print()
print(SEP)
print("④ 塞一条**换算因子不对**的错数据（把 kW→W 的因子改成 42）")
print(SEP)
old = trade.UNITS["W"]
trade.UNITS["W"] = ("功率", 42.0)
out = trade.convert(3.0, "kW", "W")
print(f"  手册说：{out['shown']}")
v = e.gate.check(out)
print(f"  复算判：{'通过' if v.ok else '★拦下'}  —— {v.why}")
print(f"          （单位换算的因子天生是 10 的整数次幂 —— 42 当场露馅）")
trade.UNITS["W"] = old              # 复原

# ═════════ ⑤ 拔掉行业器官 ═════════
print()
print(SEP)
print("⑤ 把行业器官全拔掉 —— 它还活不活？")
print(SEP)
e.tb.detach()
via, ans = e.ask("1.5 平方的铜线能带多少安")
print(f"  旧问题（卡里有）→ [{via}]  {ans[:52]}…")
via, ans = e.ask("16 平方的铜线载流量")
print(f"  新问题（卡里没有）→ [{via}]  {ans}")
e.tb.attach()

# ═════════ ⑥ 审计 ═════════
print()
print(SEP)
print("⑥ 审计：绕过闸门的假卡")
print(SEP)
print(f"  账本里带「复算」凭据、闸门账上却没有记录的卡：{e.gate.audit(e.facts)} 张"
      f"　← 结构上恒 0（写卡唯一入口自带闸门）")

# ═════════ ⑦ 题材与形状**正交**（§26 F3） ═════════
print()
print(SEP)
print("⑦ §26 F3：题材与任务形状是两个维度 —— 陷阱题不该被领域抢走")
print(SEP)
traps = ["3 的平方是多少", "回路和死循环的区别", "说点接地气的话",
         "漏电一样的比喻", "什么叫短路思维"]
reals = ["1.5 平方的铜线能带多少安", "6 平方的线载流量", "2.5 平方铜线载流量是多少"]
print("  陷阱题（含领域词，但语义**不是**电工）——形状照旧判，题材应为空：")
for q in traps:
    print(f"    {q:<18} 形状={classify.signature(q):<10} "
          f"题材={domain.domain_of(q) or '（无）'}")
print()
print("  真专业题 —— 题材该标上；注意形状和上面的陷阱题**是同一种**：")
for q in reals:
    print(f"    {q:<18} 形状={classify.signature(q):<10} "
          f"题材={domain.domain_of(q) or '（无）'}")
print()
print("  结构性保证：领域名在分类层是**保留名**，再也长不出桶 ——")
print(f"    classify.grow('{bucket}', '载流量', '事实查询') = "
      f"{classify.grow(bucket, '载流量', '事实查询')}　← 应 False")
print(f"    classify._GROWN = {list(classify._GROWN)}　← 领域不在里面")
print(f"    领域标注偷看结果的次数：{domain.peeks()}　← 恒 0")

print()
print(SEP)
print("总账")
print(SEP)
print(f"  卡：{len(e.facts.cards)} 张（全部由复算签发）")
print(f"  复算 通过 {e.gate.verified} ／ 不一致 {e.gate.conflicts} ／ "
      f"十进制判错 {e.gate.dim_fails} ／ 核不了 {e.gate.uncheckable}")
print(f"  免器官回答 {e.facts.uses} 次　诚实弃答 {e.unknown} 次")
print(f"  分类偷看结果的次数：{classify.peeks()}　← 恒 0")
print()
print("  账本明细：")
for c in e.facts.dump():
    print(f"    • {c}")
