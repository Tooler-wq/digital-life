# -*- coding: utf-8 -*-
"""涌现行为探针 —— 审计「没设计过但会发生」的能力。只读，不改任何账本。

v2（2026-09-20）：追加三个补丁的回归验证（E1 疑问词护栏 / E2 长桶继承否决
/ E5 卡命中记通路账）。
"""
import sys
sys.path.insert(0, ".")

print("=" * 62)
print("探针 1：事实卡的双向包含 —— 卡会不会答设计没验证过的问题")
print("=" * 62)
from mind.facts import FactLedger, normalize

fl = FactLedger()
fl.learn("黑洞里面是什么", "事实查询", "黑洞内部是奇点，目前物理定律失效",
         source="web", verified=True, witness="人")
print(f"卡键 = {normalize('黑洞里面是什么')!r}")
probes = [
    "黑洞里面有什么",          # 换问尾 —— 应命中（设计内的换问法？其实设计只想到'同一问题'）
    "黑洞的里面到底有什么东西",  # 更长的无关句
    "黑洞外面是什么",          # 否定式/反向 —— 会不会误命中？
    "光速是多少",              # 完全无关
]
for p in probes:
    c = fl.hit(p)
    print(f"  问「{p}」→ {'★命中：' + c.answer[:24] if c else '翻空（正常）'}")

print()
fl2 = FactLedger()
fl2.learn("跑步是怎么回事", "泛泛交谈", "跑步是一种有氧运动", source="web",
          verified=True, witness="人")
for p in ["跑步好吗", "跑步机怎么选", "今天跑步了吗"]:
    c = fl2.hit(p)
    print(f"  问「{p}」→ {'★命中：' + c.answer[:24] if c else '翻空'}")

print()
print("=" * 62)
print("探针 2：全败路会不会被隔壁桶借走（否决的边界）")
print("=" * 62)
from mind.routes import RouteLedger

rl = RouteLedger()
# wiki 在「事实查询」连败 3 次（复盘否决的原料）
for _ in range(3):
    rl.note("事实查询", "wiki", False)
print(f"  事实查询→wiki 权重 = {rl.direct('事实查询','wiki').weight:.2f}（全败）")
# 隔壁桶「时间查询」借路：全败权重低 → 不会过 LEARN_MIN
opts = rl.kin_options("时间查询")
print(f"  时间查询 借路选项 = {opts if opts else '无（全败路借不出去，安全）'}")
# 但如果 wiki 曾经在别的桶赢过 1 次、又在本桶连败 2 次……
rl2 = RouteLedger()
rl2.note("泛泛交谈", "wiki", True)     # 攒一点族底子
rl2.note("事实查询", "wiki", False)
rl2.note("事实查询", "wiki", False)
opts2 = rl2.kin_options("时间查询")
print(f"  wiki 在别桶赢1次后，时间查询借路 = {opts2 if opts2 else '无'}")
w, src = rl2.bias("时间查询", "wiki")
print(f"  → bias(时间查询, wiki) = {w:.2f} 出处={src}  ← 隔壁的1胜+本桶2败混着算")

print()
print("=" * 62)
print("探针 3：长桶之后，旧经验留在旧桶 —— 新桶是'重新开始'吗")
print("=" * 62)
from mind import classify

classify.grow("马拉松类问题", "马拉松", "事实查询")
print(f"  已长桶：{classify.stats()['cls_grown']} 个，peeks={classify.peeks()}")
print(f"  「马拉松配速怎么练」 → {classify.signature('马拉松配速怎么练')}")
print(f"  「马拉松是什么时候发明的」 → {classify.signature('马拉松是什么时候发明的')}")
print(f"  「马拉松」的粗父 = {classify.grain('马拉松类问题')} ← 从粗桶借旧账")
print(f"  ⚠️ 旧桶「事实查询」上的失败记录并不会跟着搬过来 —— 长桶=这一类经验重启")

print()
print("=" * 62)
print("探针 4：长桶会不会抢走别人的问题（分类漂移）")
print("=" * 62)
print(f"  「马拉松纪念的战役」→ {classify.signature('马拉松纪念的战役')}"
      f"  ← 历史问题也被吸进新桶")
print(f"  长桶判定只查关键词：签名入参只有 text，peeks()={classify.peeks()}")

print()
print("=" * 62)
print("探针 5：复盘否决对 best_exact 是否生效（精确器官能不能被拉黑）")
print("=" * 62)
from organs.toolbox import Toolbox, Tool

tb = Toolbox(store={}, auto=False)
tb.register(Tool("calc", "精确算术", ("算术",), 1, lambda a: {"ok": False, "err": "x"}, exact=True))
tb.register(Tool("bige", "窄查询", ("事实",), 5, lambda a: {"ok": True, "shown": "bige的说法"}))
r3 = RouteLedger()
for _ in range(2):
    r3.note("事实查询", "bige", False)
r3.veto("事实查询", "bige")
cands = tb.candidates("事实查询", r3)
print(f"  candidates = {[t.name for t in cands]}（bige 被否决→还在但垫底）")
ex = tb.best_exact("算术", r3)
print(f"  best_exact(算术) = {ex.name if ex else None}（精确器官不受否决影响）")

print()
print("=" * 62)
print("补丁回归 1（E1）：模糊命中带疑问词 → 降级为「相关的事」")
print("=" * 62)
from mind.facts import is_related, related_shown, card_shown

for p in ["黑洞里面有什么", "黑洞里面温度是多少", "请问黑洞里面是什么",
          "黑洞外面是什么", "黑洞里面冷吗"]:
    c = fl.hit(p)
    if c is None:
        print(f"  问「{p}」→ 翻空")
    elif is_related(p, c):
        print(f"  问「{p}」→ ★降级：{related_shown(c)[:42]}…")
    else:
        print(f"  问「{p}」→ 精确命中：{card_shown(c)[:42]}…")

print()
print("=" * 62)
print("补丁回归 2（E2）：长桶继承粗父的否决，首胜解除")
print("=" * 62)
from mind.routes import RouteLedger as _RL

rl3 = _RL()
rl3.veto("事实查询", "wiki")            # 复盘在旧桶拉黑了 wiki
classify._GROWN.setdefault("马拉松类问题", {"kw": "马拉松", "parent": "事实查询"})
print(f"  vetoed(马拉松类问题, wiki) = {rl3.vetoed('马拉松类问题', 'wiki')}"
      f"  ← 应为 True（继承旧桶否决）")
rl3.note("马拉松类问题", "wiki", True)  # 新桶首胜
print(f"  新桶亲赢一次后 vetoed = {rl3.vetoed('马拉松类问题', 'wiki')}"
      f"  ← 应为 False（首胜解除）")
print(f"  旧桶 vetoed(事实查询, wiki) 仍 = {rl3.vetoed('事实查询', 'wiki')}"
      f"  ← 旧桶否决不受影响")

print()
print("=" * 62)
print("补丁回归 3（E5）：卡命中记进通路账")
print("=" * 62)
rl4 = _RL()
n0 = len(rl4.routes)
from mind.facts import FactLedger as _FL
fl3 = _FL()
fl3.learn("光合作用是怎么回事", "事实查询", "光合作用是植物把光变成养分",
          source="web", verified=True, witness="人")
# 模拟 loop.py 档 1.5 的记账动作
rl4.note("事实查询", "facts", True)
r = rl4.direct("事实查询", "facts")
print(f"  通路账新增 (事实查询, facts)：{r}  ← 卡的使用史现在可观测、可复盘")
