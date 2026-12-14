# -*- coding: utf-8 -*-
"""从 ConceptNet 建真实世界词表，支持规模档位。

子类（13 个，人能看懂）-> 父类（6 个，决定后果）。
个体只看到字面，看不到子类，也看不到父类。

用法：
  python build.py --cap 60  --out data/rw_s.json
  python build.py --cap 120 --out data/rw_m.json
  python build.py --cap 240 --out data/rw_l.json
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

CJK = re.compile(r"^[\u4e00-\u9fff]{2,3}$")

# 子类 -> (父类, 可用父类名)
GROUPS = {
    "水果": ("食", {"水果"}),
    "蔬菜": ("食", {"蔬菜"}),
    "面食": ("食", {"麵"}),
    "饮料": ("食", {"飲料"}),
    "甜点": ("食", {"甜點"}),
    "主菜": ("食", {"主菜", "中國菜", "美式料理", "快炒料理", "泰式料理", "夜市小吃"}),
    "动物": ("兽", {"動物", "生物", "寵物"}),
    "植物": ("植", {"植物"}),
    "花": ("植", {"花"}),
    "工具": ("具", {"工具", "用具", "器具"}),
    "电器": ("具", {"電器", "機器"}),
    "武器": ("兵", {"武器"}),
    "地标": ("地", {"地標"}),
    "病": ("病", {"病"}),
}

BAD_PARENTS = {"人", "人類", "情緒", "感覺", "行為", "職業", "心情", "性格",
               "關係", "狀態", "抽象", "角色", "反應"}
DROP = {"主人", "先生", "女士", "型男", "帥哥", "美人", "壞人", "好人", "可憐蟲",
        "大叔", "大嬸", "女朋友", "男朋友", "女生", "男生", "男人", "女人", "客人",
        "宅男", "宅宅", "喬巴", "嗶波", "米尼", "布魯克", "創意", "害羞", "吵雜",
        "武功", "享受", "奢華", "好色", "人性", "傻子", "公主", "王子", "失戀",
        "孤單", "寂寞", "困擾", "守財奴", "休學", "交朋友", "嘴巴", "拳頭", "水球",
        "桌仔", "折凳", "折鄧", "斬魄刀", "殺豬刀", "人類", "女性", "男性",
        "寶貝", "幸運", "淚水", "美貌", "沙花", "果菜"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=r"H:\测试2\digital-life\data\conceptnet_zh.csv")
    ap.add_argument("--cap", type=int, default=120, help="每个子类最多收多少词")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    par2 = {}
    for sub, (top, ps) in GROUPS.items():
        for p in ps:
            par2[p] = (sub, top)

    best: dict[str, dict] = {}
    parents: dict[str, set] = collections.defaultdict(set)
    n = 0
    with open(args.src, encoding="utf-8", errors="replace") as f:
        for line in f:
            n += 1
            if line.count("\t") < 4:
                continue
            p = line.split("\t", 5)
            if p[1] != "/r/IsA":
                continue
            if not (p[2].startswith("/c/zh/") and p[3].startswith("/c/zh/")):
                continue
            w = p[2].rsplit("/", 1)[-1]
            par = p[3].rsplit("/", 1)[-1]
            hit = par2.get(par)
            if not hit or w == par or not CJK.match(w):
                continue
            sub, top = hit
            parents[w].add(par)
            prev = best.get(w)
            if prev is None:
                best[w] = {"cls": sub, "top": top, "parent": par}

    dirty = [w for w in best if w in DROP or (parents[w] & BAD_PARENTS)]
    for w in dirty:
        best.pop(w, None)

    kept: dict[str, dict] = {}
    cnt: collections.Counter = collections.Counter()
    for w in sorted(best):
        v = best[w]
        if cnt[v["cls"]] >= args.cap:
            continue
        cnt[v["cls"]] += 1
        kept[w] = v

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(kept, ensure_ascii=False, indent=0), encoding="utf-8")

    print(f"行 {n:,}  清洗 {len(dirty)}  收录 {len(kept)}  写出 {out}")
    print("  子类:", dict(cnt))
    print("  父类:", dict(collections.Counter(v["top"] for v in kept.values())))
    first: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for w, v in kept.items():
        first[w[0]][v["top"]] += 1
    pure = sum(1 for c in first.values() if len(c) == 1)
    print(f"  首字 {len(first)} 个，纯 {pure}（{pure/len(first)*100:.1f}%）")
    return 0


if __name__ == "__main__":
    sys.exit(main())