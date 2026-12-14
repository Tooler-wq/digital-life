# -*- coding: utf-8 -*-
"""从 ConceptNet 中文（62 万条真实众包常识）里挖出一份**真实世界**。

★ 为什么用它而不是自己编词表：
    之前的世界法则是 hash 出来的（第 k 位是危是安，人造）。
    这里每个词的"属性"都是**人写下来的**（/r/IsA 的父类），
    对错不由我定，由 62 万条众包断言定。

★ 产出：data/real_world.json
    { "词": {"cls": "食", "parent": "食物", "rel": "/r/IsA"}, ... }
"""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "conceptnet_zh.csv"
OUT = ROOT / "data" / "real_world.json"

# 父类 → 我们的属性标签。只收**决策后果不同**的类，避免"知识很多但没用"。
GROUPS = {
    "食": {"食物", "水果", "蔬菜", "飲料", "甜點", "主菜", "食材", "小菜", "麵",
           "夜市小吃", "海鮮", "肉", "點心", "零食", "湯", "飯", "麵包"},
    "兽": {"動物", "生物", "寵物", "鳥", "魚", "昆蟲", "哺乳動物"},
    "植": {"植物", "花", "樹", "草", "蔬菜"},
    "具": {"工具", "家具", "用品", "器具", "電器", "文具"},
    "兵": {"武器", "刀", "槍"},
    "病": {"病", "疾病", "症狀"},
    "地": {"地標", "地點", "場所", "建築"},
}

CJK = re.compile(r"^[\u4e00-\u9fff]{2,3}$")


def main() -> int:
    rows = [l.rstrip("\n").split("\t") for l in SRC.open(encoding="utf-8", errors="replace")
            if l.count("\t") >= 4]
    parent2cls: dict[str, str] = {}
    for cls, ps in GROUPS.items():
        for p in ps:
            parent2cls[p] = cls

    best: dict[str, dict] = {}
    hits: dict[str, int] = collections.Counter()

    for r in rows:
        if r[1] != "/r/IsA":
            continue
        if not (r[2].startswith("/c/zh/") and r[3].startswith("/c/zh/")):
            continue
        w = r[2].split("/")[-1]
        p = r[3].split("/")[-1]
        cls = parent2cls.get(p)
        if not cls or not CJK.match(w):
            continue
        if w == p:
            continue
        hits[cls] += 1
        # 一个词可能 belong 多类（蔬菜 既是食也是植），先到先得，食优先
        prev = best.get(w)
        if prev is None or (prev["cls"] != "食" and cls == "食"):
            best[w] = {"cls": cls, "parent": p, "rel": r[1]}

    by_cls = collections.Counter(v["cls"] for v in best.values())
    print("命中（原始断言数）：", dict(hits))
    print("去重后词数：", len(best), dict(by_cls))

    # 每类截断，保证类别均衡，别让"食"一家独大
    cap = 120
    kept: dict[str, dict] = {}
    cnt = collections.Counter()
    for w, v in sorted(best.items()):
        if cnt[v["cls"]] >= cap:
            continue
        cnt[v["cls"]] += 1
        kept[w] = v
    print("截断后：", len(kept), dict(cnt))

    # ★ 首字通道是否还有效：统计"同首字、同属性"的比例（真实世界版）
    first: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for w, v in kept.items():
        first[w[0]][v["cls"]] += 1
    pure = sum(1 for c in first.values() if len(c) == 1)
    multi = [k for k, c in first.items() if len(c) > 1]
    print(f"首字 {len(first)} 个，其中 {pure} 个纯（{pure/len(first)*100:.1f}%）；"
          f"混合的 {len(multi)} 个：{''.join(multi[:20])}")

    OUT.write_text(json.dumps(kept, ensure_ascii=False, indent=0), encoding="utf-8")
    print("写出", OUT, OUT.stat().st_size // 1024, "KB")

    for cls in GROUPS:
        sample = [w for w, v in kept.items() if v["cls"] == cls][:18]
        print(f"  {cls}:", "、".join(sample))
    return 0


if __name__ == "__main__":
    sys.exit(main())