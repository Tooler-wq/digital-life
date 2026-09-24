# -*- coding: utf-8 -*-
"""Judge 平局择一（决策层真熵）验收。

① 非平局：key 分得出高下 → 仍取确定极值（不引入随机，不破坏既有判定）
② 平局：key 完全相同 → 同 seed 复现、异 seed 分歧（临场择一）
③ 默认真随机：平局两次不同
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mind.judge import Judge, Claim

out = []

def make_claims():
    # 两个"可靠度相同、都非精确、calls 相同"的 claim —— 排序键完全相同（平局）
    a = Claim(source="A", text="说法一", exact=False, reliability=0.9, calls=6)
    b = Claim(source="B", text="说法二", exact=False, reliability=0.9, calls=6)
    return a, b

# ① 非平局：一个精确、一个不精确 → 精确的必然赢，不管 seed
j1 = Judge(seed=1)
j2 = Judge(seed=2)
c_exact = Claim(source="calc", text="42", exact=True, reliability=0.9, calls=100)
c_weak = Claim(source="B", text="别的", exact=False, reliability=0.5, calls=1)
v1 = j1._judge("算术", [c_exact, c_weak])
v2 = j2._judge("算术", [c_exact, c_weak])
out.append(f"① 非平局确定极值: chosen相同={'PASS' if v1.chosen == v2.chosen else 'FAIL'} "
           f"(chosen={v1.chosen!r})")

# ② 平局：同 seed 复现、异 seed 分歧
a, b = make_claims()
res_same = []
for _ in range(20):
    j = Judge(seed=42)
    res_same.append(j._judge("泛泛交谈", [a, b]).chosen)
out.append(f"② 平局同 seed 复现: {'PASS' if len(set(res_same)) == 1 else 'FAIL'} "
           f"(={set(res_same)})")

res_diff = []
for s in range(20):
    j = Judge(seed=s)
    res_diff.append(j._judge("泛泛交谈", [a, b]).chosen)
out.append(f"② 平局异 seed 分歧: "
           f"{'PASS' if len(set(res_diff)) > 1 else 'FAIL'} "
           f"(覆盖 {len(set(res_diff))} 种)")

# ③ 默认真随机：平局两次不同
r1 = [Judge(seed=None)._judge("泛泛交谈", [a, b]).chosen for _ in range(20)]
r2 = [Judge(seed=None)._judge("泛泛交谈", [a, b]).chosen for _ in range(20)]
out.append(f"③ 默认真随机平局两次分布: A={r1.count('说法一')}/20 B={r2.count('说法二')}/20")

with open(os.path.join("store", "_entropy_judge.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
