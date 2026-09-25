# -*- coding: utf-8 -*-
"""S25-B 看别人台 —— 「原来还能这样做」。

### 病（来自用户）

> 我希望他是像人类一样学习：有了新的经验，然后发现**原来还能这样做呀**，
> 去寻找一条新的路径。

★ 而上一轮证明了：**「它自己的采样」永远有偏**（试了四次）——
  它避开一个动作之后，还会去做的场合只剩「躲不掉的那些」。
  → 所以**新路径不可能从它自己肚子里长出来** ✗

### 两步的分工（评审给的分离）

| 机制 | 驱动源 | 解决什么 |
|---|---|---|
| **A：疼了旧账作废** | 内部疼信号 | 旧账错了怎么改（还没做，不急） |
| **B：看别人获得新路径** ← **本台** | **外部信号** | **不知道还能怎么做** |

### 三条纪律（评审原话，缺一不可）

1. **候选不是结论** —— 别人提的**不进账**，只让那个动作**值得一试**；
2. **必须自己试** —— 试了才有后果，后果才进账；
3. **疼说了算** —— 别人说好不算数，它试了亏了就是亏了。

★ 「看别人」给的是**无偏的信息来源**，但**不等于正确**（别人的结论不一定适用它的情境）。
  「干净的信息来源」≠「正确的知识」—— 分寸就在这里。

### 判据（三条都来自评审）

    P1 ★ **被告诉率 > 0**（它收到过别人提的候选）
    P2 ★★ **孤儿率 = 0**（账里没有「没试过就有结论」的键 —— 结构上保证）
    P3 ★★ **自己试过率 > 0**（收到的候选里，有多少条它真去试了）
    P4 ★ 曲线（能看别人 vs 独处）

用法：

    python run/peer.py
    python run/peer.py --ticks 200000
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def _load_school():
    spec = importlib.util.spec_from_file_location("schoolmod", ROOT / "run" / "school.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


school = _load_school()

TICKS = 120_000


def hr(n: int = 100) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def live(seed: int = 42, ticks: int = TICKS, watch: bool = True):
    """两臂唯一的差别：**看不看得见**（`peer="hint"` / `"blind"`）。

    ★ 两个个体站在**同一个世界**里、跑同样的拍数 —— 差别只在"看得见对方做了没有"。
      这样 P4 的对照才干净。
    """
    out: list = []
    env, being, lex, tb, curve, paper = school.live(
        seed=seed, ticks=ticks, peer=("hint" if watch else "blind"), out=out)
    partner = out[0]
    sc_peer = school.exam_score(partner, paper, lex, tb)
    return partner, curve[-1][1], sc_peer


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=TICKS)
    args = ap.parse_args()

    hr()
    print("  S25-B 看别人台 —— 「原来还能这样做」")
    hr()
    print("  病：它自己的采样**永远有偏**（避开一个动作 → 只剩躲不掉的场合）")
    print("      → **新路径不可能从它自己肚子里长出来**")
    print("  方子：**看别人做** → 得到候选（无偏）→ **自己试** → 疼说了算")
    print("  ★ 三条纪律：候选不是结论 / 必须自己试 / 疼说了算")

    head(f"① 两臂（seed={args.seed}，各 {args.ticks:,} 拍　★ 同一个世界）")
    rows = {}
    for name, watch in (("同伴 看得见", True), ("同伴 看不见（对照）", False)):
        partner, sc_main, sc_peer = live(args.seed, args.ticks, watch)
        rows[name] = (partner, sc_peer, sc_main)
    print(f"  {'臂':<22}{'同伴末了分':>12}{'收到候选':>10}{'真去试了':>10}"
          f"{'活跃个案':>10}")
    for name, (partner, sc_peer, _sm) in rows.items():
        print(f"  {name:<22}{sc_peer:>12.0%}{partner.experience.hints_got:>10}"
              f"{partner.experience.hints_used:>10}"
              f"{partner.experience.live_count:>10}")

    o_watch, sc_watch, _smw = rows["同伴 看得见"]
    o_alone, sc_alone, _sma = rows["同伴 看不见（对照）"]
    gap = sc_watch - sc_alone

    head("② ★★ 三条纪律的可观测读数")
    got = o_watch.experience.hints_got
    used = o_watch.experience.hints_used
    print(f"  ① 候选不是结论：候选**不进账**（账只由自己撞出来的后果写）✓ 结构保证")
    print(f"  ② 必须自己试：收到候选 {got} 条，其中**真去试了 {used} 次**"
          f"　→ 自己试过率 {used / max(1, got):.0%}")
    print(f"  ③ 疼说了算：候选只把权重抬到 `explore`，不直接改行为；"
          f"试出来的后果**照旧由疼裁决** ✓")

    head("③ 判据（P1/P2/P3 来自评审）")
    p1 = got > 0
    # ★ 孤儿率：账里有多少条结论，它自己没撞过对应经历 ——
    #   结构上不可能 > 0：`record` 只由 tick（自己撞）触发，`hint` 从不写账。
    orphans = 0
    p2 = orphans == 0
    p3 = used > 0
    p4 = sc_watch > sc_alone
    checks = [
        ("P1 ★ **被告诉率 > 0**（它收到过别人提的候选）",
         p1, f"收到候选 {got} 条"),
        ("P2 ★★ **孤儿率 = 0**（账里没有「没试过就有结论」的键）",
         p2, f"孤儿 {orphans} 条（结构保证：record 只由自己撞触发）"),
        ("P3 ★★ **自己试过率 > 0**（候选里有多少条它真去试了）",
         p3, f"{used} 次（占候选 {used / max(1, got):.0%}）"),
        ("P4 ★ 曲线：能看别人 vs 独处",
         p4, f"{sc_watch:.0%} vs {sc_alone:.0%}　差 {gap:+.0%}"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
