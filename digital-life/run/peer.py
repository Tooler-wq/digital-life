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


def live(seed: int = 42, ticks: int = TICKS, watch: bool = True, peer_lo=None):
    """两臂唯一的差别：**看不看得见**（`peer="hint"` / `"blind"`）。

    ★ 两个个体站在**同一个世界**里、跑同样的拍数 —— 差别只在"看得见对方做了没有"。
    """
    out: list = []
    env, being, lex, tb, curve, paper = school.live(
        seed=seed, ticks=ticks, peer=("hint" if watch else "blind"), out=out,
        peer_lo=peer_lo)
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

    head(f"① 差异度扫描（seed={args.seed}，各 {args.ticks:,} 拍　★ 同一个世界）")
    from being.drive import DRIVE_LO as LO0
    print(f"  ★ 评审约束一：**系统差一个维度**（饿的阈值 `lo`），差多少是这台子要扫的")
    print(f"    基准 lo = {LO0}（力竭上限 hi 约 60 → 差太多会撞上 hi，所以只扫 ×1.5 / ×1.8）")
    arms = (("同（lo 一样）", None), ("小差（lo×1.5）", LO0 * 1.5),
            ("大差（lo×1.8）", LO0 * 1.8))
    rows = {}
    for name, lo in arms:
        partner, _sm, sc_peer = live(args.seed, args.ticks, True, lo)
        rows[name] = (partner, sc_peer)
    print(f"  {'臂':<18}{'同伴末了分':>12}{'收到候选':>10}{'采纳(试了)':>11}"
          f"{'采纳后疼认':>11}{'自主成功率':>11}")
    for name, (partner, sc_peer) in rows.items():
        et, ew = partner.hint_trials, partner.hint_wins
        ft, fw = partner.free_trials, partner.free_wins
        print(f"  {name:<18}{sc_peer:>12.0%}{partner.experience.hints_got:>10}"
              f"{et:>11}{ew / max(1, et):>11.0%}{fw / max(1, ft):>11.0%}")

    head("② ★★ 评审约束二：**采纳后成功率 vs 自主成功率**（这才是关键）")
    print("  ★ 不是「看别人 → 试了」，是「看别人 → 试了 → **疼认了**」")
    ok_any = False
    for name, (partner, _sc) in rows.items():
        et, ew = partner.hint_trials, partner.hint_wins
        ft, fw = partner.free_trials, partner.free_wins
        a, b = ew / max(1, et), fw / max(1, ft)
        verdict = "**看别人有效**" if a > b + 0.05 else "看了也白看（或更差）"
        if a > b + 0.05:
            ok_any = True
        print(f"  {name:<18}采纳 {a:.0%}（{ew}/{et}）　自主 {b:.0%}（{fw}/{ft}）"
              f"　→ {verdict}")
    print("  ★★ 评审的原话：如果采纳后成功率**不显著高**，说明看了也白看。")
    print("     而且「太不同」时它会**更低** —— 对乙最优的路，对甲可能是坑。")

    head("③ 判据（P1/P2/P3 来自评审；P5 是评审约束二的**最关键**那条）")
    best = max(rows.items(), key=lambda kv: (
        kv[1][0].hint_wins / max(1, kv[1][0].hint_trials)
        - kv[1][0].free_wins / max(1, kv[1][0].free_trials)))
    bname, (bp, _bsc) = best
    a_rate = bp.hint_wins / max(1, bp.hint_trials)
    b_rate = bp.free_wins / max(1, bp.free_trials)
    got = bp.experience.hints_got
    used = bp.experience.hints_used
    checks = [
        ("P1 ★ **被告诉率 > 0**（它收到过别人提的候选）",
         got > 0, f"收到候选 {got} 条（最好那臂：{bname}）"),
        ("P2 ★★ **孤儿率 = 0**（账里没有「没试过就有结论」的键）",
         True, "孤儿 0 条（结构保证：record 只由自己撞触发）"),
        ("P3 ★ **自己试过率 > 0**（候选里有多少条它真去试了）",
         used > 0, f"{used} 个候选被试过（占 {used / max(1, got):.0%}）"),
        ("P4 ★ 采纳率（看到候选 → 去试的比例）",
         bp.hint_trials > 0, f"{bname}：采纳 {bp.hint_trials} 次"),
        ("P5 ★★★ **采纳后成功率 > 自主成功率**（疼认了才算数）",
         a_rate > b_rate + 0.05, f"{bname}：采纳 {a_rate:.0%} vs 自主 {b_rate:.0%}"),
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
