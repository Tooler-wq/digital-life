# -*- coding: utf-8 -*-
"""S57 第二层（重试）—— 验收换成**两条腿**：结构 + 泛化。

### 评审定的三条判据（S1/S2/S3）

| # | 判据 | 通过条件 | 排除什么 |
|---|---|---|---|
| **S1** | 第二层有**第一层没有的维度** | 是 | 排除「只是重复」|
| **S2** | 第二层节点在**留出集**上，对/错比**显著偏离根节点** | 是 | 排除「过拟合」|
| **S3** | 第二层节点数 > 第一层，**且不是「每条个案一个节点」** | 是 | 防「键太细」|

**三条全过 → 推进成立。** S1 过、S2 不过 → 过拟合，不是推进。S1 不过 → 没有新结构。

### ★ 与上一版的区别：**不"先选一个维度"**

维度选择器在现在的数据量下**全部输出「不选」**（门槛卡死：`margin` 随样本量降，
但「显著 > baseline」钉死在 5%）。→ **"先选一个"这条路走不通。**

**正解**：**把候选维度都当第二层的分裂项**，**由 S2 事后淘汰** ——
门槛的作用从「事前选」变成「事后淘汰」。

### ★ S2 怎么算

对**每个**第二层节点：`p_node`（对/错比）vs `p_root`（根的对错比），
`se_node = sqrt(0.25 / n_node)` → `|p_node − p_root| > se_node` 即**显著偏离**。
存在至少一个显著偏离的节点 → **S2 过**。

用法：`python run/layer2b.py --action hide --ticks 240000`
"""

from __future__ import annotations

import argparse
import importlib.util
import math
import sys
import zlib
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import ledger.extract as ex                                   # noqa: E402

DIM_POOL = ("天气", "词", "状态", "档位")


def _load_school():
    spec = importlib.util.spec_from_file_location("schoolmod", ROOT / "run" / "school.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


school = _load_school()


def hr(n: int = 100) -> None:
    print("-" * n)


def head(t: str) -> None:
    print()
    hr()
    print(f"  {t}")
    hr()


def part_of(key: str) -> str:
    h = zlib.crc32(key.encode("utf-8")) % 5
    if h == 0:
        return "TEST"
    if h in (1, 2):
        return "VALID"
    return "TRAIN"


def cases_of(exp, action: str) -> list:
    out = []
    for (state, act) in exp.live_keys():
        if act != action or state == "always" or state.endswith("*"):
            continue
        if state.startswith("问:") or state.startswith("答:"):
            continue
        st = exp.case(state, act)
        if st is not None:
            out.append((state, st.get("ok", 0), st.get("bad", 0)))
    return out


def key_with(node, state: str, coarse: str | None) -> str:
    lf = ex.match(node, state)
    used = {d for d, _v in lf.path}
    rest = [(d, v) for d, v in ex.parts_of(state) if d not in used]
    if coarse is not None:
        rest = [(d, v) for d, v in rest if d == coarse][:1]
    return "|".join([f"{d}={v}" for d, v in lf.path]
                    + [f"{d}={v}" for d, v in rest]) or "（根）"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=240_000)
    ap.add_argument("--action", type=str, default="hide")
    args = ap.parse_args()

    hr()
    print("  S57 第二层（重试）—— 验收 = **结构 + 泛化** 两条腿")
    hr()
    print("  ★ 不「先选一个维度」：把候选维度**都**当分裂项，由 S2 **事后淘汰**")

    _e, being, _l, _t, _c, _p = school.live(
        seed=args.seed, ticks=args.ticks, merge_on=False, extract_on=True)
    exp = being.experience
    node = being.meta._cond_root.get(args.action)
    rows = cases_of(exp, args.action)
    print(f"  个案 {len(rows)}（{args.action}）"
          f"　TRAIN {len([r for r in rows if part_of(r[0]) == 'TRAIN'])}"
          f" / VALID {len([r for r in rows if part_of(r[0]) == 'VALID'])}"
          f" / TEST {len([r for r in rows if part_of(r[0]) == 'TEST'])}")

    # 第一层：叶子数 + 它"用掉"的维度
    l1_leaves = ex.leaves(node)
    used1: set = set()
    for lf in l1_leaves:
        for d, _v in lf.path:
            used1.add(d)
    head("① 第一层（基准）")
    print(f"  叶子 {len(l1_leaves)} 个　用掉的维度 {sorted(used1) or '（无 —— 树没分裂）'}")

    # 根的对错比（在**留出集**上）
    va = [r for r in rows if part_of(r[0]) == "VALID"]
    ok_a = sum(r[1] for r in va)
    bad_a = sum(r[2] for r in va)
    p_root = ok_a / max(1, ok_a + bad_a)
    print(f"  留出集根的对/错比 **{p_root:.0%}**（{ok_a}/{bad_a}）")

    head("② 每个候选维度：建第二层 → 过 S1 / S2 / S3")
    print("  ★ S2 = 在**同一个第一层叶子内部**，第二层是否**还**分出显著不同的对错比")
    print(f"  {'维度':<6}{'S1 新维度':>10}{'节点数':>8}{'叶内显著偏离':>14}"
          f"{'S3 节点数合适':>14}{'判定':>12}")
    results = {}
    for d in DIM_POOL:
        # S1：这个维度**第一层没用过** → 是"新维度"
        s1 = d not in used1
        # 用**训练集**建节点（每个键取多数），在**留出集**上评估
        acc: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        maj: dict[str, bool] = {}
        for r in rows:
            if part_of(r[0]) != "TRAIN":
                continue
            k = key_with(node, r[0], d)
            acc[k][0] += r[1]
            acc[k][1] += r[2]
        for k, v in acc.items():
            maj[k] = v[0] >= v[1]
        n_nodes = len(acc)
        # S2：留出集上，**每个第二层节点 vs 它所属的第一层叶子**（不是 vs 根！）
        #   ★★ 修：和「根」比是错的 —— 任何第一层的分支都会"显著偏离根"，
        #      那测的是**第一层**，不是第二层。
        #      只有「同一个第一层叶子里，第二层是否还分出显著不同」才是**第二层多出来的东西**。
        node_acc: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        parent_acc: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for r in rows:
            if part_of(r[0]) != "VALID":
                continue
            k = key_with(node, r[0], d)
            if k not in maj:
                continue
            par = key_with(node, r[0], None)        # ★ 它所属的第一层叶子
            node_acc[k][0] += r[1]
            node_acc[k][1] += r[2]
            parent_acc[par][0] += r[1]
            parent_acc[par][1] += r[2]
        dev = 0
        for k, (o, b) in node_acc.items():
            n = o + b
            if n < 5:
                continue
            p = o / n
            # ★ 只对**真正的子节点**（键比父叶子长）比 —— 父叶子自己不算
            par = "|".join(k.split("|")[:len(k.split("|")) - 1])
            po, pb = parent_acc.get(par, (0, 0))
            if po + pb < 5:
                continue
            p_par = po / (po + pb)
            # 两组比例之差的标准误
            se = math.sqrt(0.25 / n + 0.25 / max(1, po + pb))
            if abs(p - p_par) > se:
                dev += 1
        s2 = dev > 0
        # S3：节点数 > 第一层叶子，且**不是每条个案一个节点**（< 个案数/10）
        s3 = (n_nodes > len(l1_leaves)) and (n_nodes <= len(rows) / 10)
        ok = s1 and s2 and s3
        results[d] = (s1, s2, s3, n_nodes, dev, ok)
        print(f"  {d:<6}{('✓' if s1 else '✗'):>10}{n_nodes:>8}{dev:>18}"
              f"{('✓' if s3 else '✗'):>14}{('★ 推进' if ok else '✗'):>12}")

    head("③ 判定（评审的三条）")
    winners = [d for d, r in results.items() if r[5]]
    s1_only = [d for d, r in results.items() if r[0] and not r[1]]
    print(f"  三条全过的维度：**{winners or '（无）'}**")
    if winners:
        print(f"  → ★★ **推进成立**（{winners} 上：有新维度 + 留出集显著偏离根 + 节点数合适）")
    elif s1_only:
        print(f"  → ✗ **S1 过、S2 不过 = 过拟合，不是推进**（{s1_only}）")
    else:
        print("  → ✗ **没有新结构**（S1 也不过）")

    head("④ 第二个关键数：**S2 那些显著偏离的节点，长什么样**")
    for d in DIM_POOL:
        best_k, best_dev = None, -1.0
        for r in rows:
            pass
        # 重新看这个维度下偏离最大的节点
        acc2: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for r in rows:
            if part_of(r[0]) != "VALID":
                continue
            k = key_with(node, r[0], d)
            if k not in (results and {} or {}):
                pass
            acc2[k][0] += r[1]
            acc2[k][1] += r[2]
        for k, (o, b) in acc2.items():
            n = o + b
            if n < 5:
                continue
            p = o / n
            dv = abs(p - p_root)
            if dv > best_dev:
                best_dev, best_k = dv, (k, p, n)
        if best_k:
            k, p, n = best_k
            se = math.sqrt(0.25 / n)
            flag = "★ 显著" if abs(p - p_root) > se else "（不显著）"
            print(f"  {d:<4} {k[:56]:<56} 对错比 {p:.0%}（n={n}）"
                  f" 偏离根 {abs(p - p_root):.0%} {flag}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
