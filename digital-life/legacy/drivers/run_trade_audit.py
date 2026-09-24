# -*- coding: utf-8 -*-
"""专业生态位 · 规模测试（§26 实验稿）

═══════════════════════════════════════════════════════════════════
  先说清楚：这不是"长跑"
═══════════════════════════════════════════════════════════════════

项目里 §25 那次长跑量的是**时间尺度上的行为**（记忆衰减、空闲复盘、
卡容量淘汰）。本章的机制里**没有时间项** —— 复算闸门是纯函数，
领域标注是查表，卡靠支持数活着。

所以这次要压的不是"跑多久"，是**样本量与干扰**：

    ① 领域词表会不会**贪心抢问题**（§25.7 的 E4 在领域里的形状）
       「3 的平方是多少」「回路和死循环的区别」这类题：
       **形状**（§23）会不会被领域词带歪？**题材**（§26）会不会误标？
    ② 表外的问题（16 平方）会不会被硬答 → 诚实弃答守不守得住
    ③ 规模上来之后，复算闸门会不会误伤（把正确数据拦掉）
    ④ 复用率随规模怎么变

⚠️ §26 F3 之前，① 的答案是"会，8 题错 7 题"。修法是让领域搬出分类维度 ——
   本脚本的 ① 组就是那条修复的**回归测试**。
"""
import sys
sys.path.insert(0, ".")

from mind import classify, domain
from mind.facts import FactLedger, card_shown
from mind.recompute import RecomputeGate
from organs import trade
from organs.toolbox import Toolbox

SEP = "─" * 62


# ═══════════════════ 最小通路（同 probe_trade，实验稿） ═══════════════════
#
# ⚠️ 成章时这一坨应该**接进 AnswerEngine / Agency 的既有通路**
#    （档 1.5 之后、器官之间），而不是另起一个壳。
#    现在独立写着，是为了让读数不掺 §16–§24 的其他机制。

class Expert:
    def __init__(self):
        self.tb = Toolbox(auto=False)
        self.tb.install_builtin({})
        for t in trade.make_tools():
            self.tb.register(t)
        self.facts = FactLedger()
        self.gate = RecomputeGate()
        self.organ_calls = 0
        self.unknown = 0

    def ask(self, q: str) -> str:
        card = self.facts.hit(q)
        if card is not None:
            self.facts.note_used(card)
            return "memory"
        # §26 F3：形状与题材是两个正交维度，分别去问，各管各的
        sig = classify.signature(q)
        dom = domain.domain_of(q)
        for t in self.tb.candidates(sig, domain=dom):
            self.organ_calls += 1
            out = self.tb.invoke(t, q)
            if not out.get("ok"):
                continue
            if not t.exact:
                return "organ"
            if self.gate.check(out).ok:
                self.gate.verified_card(self.facts, q, sig, out)
                return "organ+card"
            return "organ-nocard"
        self.unknown += 1
        return "abstain"


# ═══════════════════ 剧本：四组问题 ═══════════════════

# A 组：领域正例（表里有）—— 应成卡，应复用
A = []
for sec in ("1.5", "2.5", "4", "6", "10"):
    for form in ("平方的铜线能带多少安", "平方铜线载流量是多少",
                 "平方的线能带多大电流"):
        A.append(f"{sec} {form}")
for q in ("3 kW 换算成 W 是多少", "5 A 换算成 mA 是多少",
          "2 kV 换算成 V 是多少", "8 kW 换算成 W 是多少"):
    A.append(q)
for p, v in ((3000, 220), (2000, 220), (1500, 220), (5000, 380), (700, 220)):
    A.append(f"{v}V 下 {p}W 的电流是多少")

# B 组：陷阱题 —— 含领域词，但语义**不是**电工
# ⚠️ 这是本次规模测试的主角。§26 F3 之前它们是 8 题错 7 题（被吸进用电桶），
#    现在是这条修复的回归用例：**形状**不该被带歪，**题材**不该被误标。
B = ["3 的平方是多少", "12 的平方怎么算", "9 的平方根是什么",
     "回路和死循环的区别", "这个插座拔不下来怎么办",
     "说点接地气的话", "什么叫短路思维", "漏电一样的比喻"]

# C 组：领域内、但表里没有 —— 应诚实弃答，绝不入卡
# ⚠️ 第一版把「铝线 6 平方」也归到这里，是**剧本自己的错**：
#    6 mm² 在表里（铝按 0.78 折减），器官本来就该答得出来。
#    改编剧的时候顺手核了一遍表，这类错不该由读数来发现。
C = ["16 平方的铜线载流量", "25 平方的铜线能带多少安", "0.5 平方的线载流量",
     "70 平方的线载流量", "100 平方的线能带多大电流"]

# D 组：对照 —— 与电工无关的日常问题
D = ["鲸鱼有多大", "今天天气怎么样", "猫喜欢吃什么", "光合作用是什么"]

print(SEP)
print("专业生态位 · 规模测试")
print(SEP)
bucket = trade.register_domain()
e = Expert()
print(f"领域「{bucket}」：锚词 {len(trade.DOMAIN_ANCHOR)} 个 + 弱词 "
      f"{len(trade.DOMAIN_WEAK)} 个　（登记在**独立标注层**，不是分类桶）")

# ---- ① 两维各查各的：看领域词会不会"贪心抢问题" ----
print()
print("① 两维各查各的 —— 形状（§23）不被领域污染，题材（§26）只认真电工题")
print(SEP)
for name, group, want in (("A 领域正例", A, "该标"), ("B 陷阱题", B, "不该标"),
                          ("C 表外题", C, "该标"), ("D 对照题", D, "不该标")):
    tagged = [q for q in group if domain.domain_of(q) == bucket]
    bad = [q for q in tagged if want == "不该标"]
    ok = (len(tagged) > 0) if want == "该标" else (not tagged)
    print(f"  {'✅' if ok else '⚠️'} {name:<9} 题材标注 {len(tagged)}/{len(group)}"
          f"（{want}）")
    if bad:
        print(f"      误标：{bad}")
shape_leak = [q for g in (A, B, C, D) for q in g
              if classify.signature(q) == bucket]
print(f"  {'✅' if not shape_leak else '❌'} 形状层落进领域名的题数：{len(shape_leak)}"
      f"　← 恒 0（领域不再是分类桶）")

# ---- 跑全部问题 ----
print()
print("② 全量跑一遍")
print(SEP)
stat = {}
for name, group in (("A 领域正例", A), ("B 陷阱题", B),
                    ("C 表外题", C), ("D 对照题", D)):
    c = {}
    for q in group:
        via = e.ask(q)
        c[via] = c.get(via, 0) + 1
    stat[name] = c
    print(f"  {name:<9} 共 {len(group):>2} 问 → " +
          "  ".join(f"{k}×{v}" for k, v in sorted(c.items())))

# ---- 第二轮：正例再问一遍（复用率）----
print()
print("③ 第二轮：A 组再问一遍（看复用率）")
print(SEP)
before = e.organ_calls
second = {}
for q in A:
    via = e.ask(q)
    second[via] = second.get(via, 0) + 1
print(f"  A 组 {len(A)} 问 → " + "  ".join(f"{k}×{v}" for k, v in sorted(second.items())))
print(f"  这一轮器官调用 {e.organ_calls - before} 次")

print()
print(SEP)
print("总账")
print(SEP)
print(f"  卡 {len(e.facts.cards)} 张 ／ 器官调用 {e.organ_calls} 次 ／ "
      f"免器官回答 {e.facts.uses} 次")
print(f"  外呼省下比例：{e.facts.uses / max(1, e.facts.uses + e.organ_calls):.0%}")
print(f"  复算 通过 {e.gate.verified} ／ 不一致 {e.gate.conflicts} ／ "
      f"十进制判错 {e.gate.dim_fails} ／ 核不了 {e.gate.uncheckable}")
print(f"  诚实弃答 {e.unknown} 次")
print(f"  闸门漏网（绕闸门的假卡）：{e.gate.audit(e.facts)} 张　← 恒 0")
print(f"  分类偷看结果：{classify.peeks()}　← 恒 0")
print(f"  领域标注偷看结果：{domain.peeks()}　← 恒 0")
print(f"  两个维度各归各：领域 {domain.stats()['domain_registered']} 个 / "
      f"{domain.stats()['domain_terms']} 个词；分类自长桶 "
      f"{classify.stats()['cls_grown']} 个（领域不在其中）")
print()
print("  卡片串号回归（小数点 bug）：")
from mind.facts import normalize as _nz
pairs = [("2.5 平方的铜线能带多少安", "25 平方的铜线能带多少安"),
         ("1.5 平方铜线载流量", "15 平方铜线载流量")]
for a, b in pairs:
    same = _nz(a) == _nz(b)
    print(f"    「{a}」vs「{b}」→ {'★仍是同一个键（bug）' if same else '不同键 ✓'}")
print()
print("  C 组（表外）的下场 —— 该弃答的有没有被硬答：")
for q in C:
    sig = classify.signature(q)
    dom = domain.domain_of(q) or "（无）"
    print(f"    「{q}」形状={sig}　题材={dom}　"
          f"卡={'★有（不该有）' if e.facts.hit(q) else '没有 ✓'}")
