# -*- coding: utf-8 -*-
"""统计 /r/IsA 的父类，看每一类能提出多少可用词（2-3 字纯中文、去重）。"""
import collections
import re
import sys
from pathlib import Path

SRC = Path(r"H:\测试2\digital-life\data\conceptnet_zh.csv")
CJK = re.compile(r"^[\u4e00-\u9fff]{2,3}$")

parents = collections.defaultdict(set)
n = 0
with SRC.open(encoding="utf-8", errors="replace") as f:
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
        if w != par and CJK.match(w):
            parents[par].add(w)

print(f"行 {n:,}  父类 {len(parents):,}")
rows = sorted(((len(v), k) for k, v in parents.items()), reverse=True)
for cnt, par in rows[:70]:
    print(f"{cnt:5d}  {par}")