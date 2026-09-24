# -*- coding: utf-8 -*-
"""疼验收台 —— 直接验证那条前提：**「改了就不疼，不改就一直疼」**。

为什么单独开一台：这条不是"整体统计上成立"就够了，
它必须**在机制层面**成立 —— 否则会出现最糟的那种错：

    饿的时候疼、吃饱就不疼 → **它吃饱了就没有动力改**（止疼药式的机制错误）。

所以这里分两层验：

    单元层  精确控制"改没改"，看疼的两块（结果疼 base / 过程疼 grudge）各自怎么动
    活体层  一具真身体：甲永不改（learn=False）、乙会改，看两条疼曲线的差别

最锋利的一条是 **Y3：不饿也疼** ——
当 `drive.deficit == 0`（根本不饿）时，甲的疼仍然 > 0，且全部来自过程疼。
这就是"疼在评价过程、不是评价结果"的直接证据。

用法：

    python run/pain.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from being import Being                      # noqa: E402
from being.pain import Pain                  # noqa: E402
from core.bus import Bus                     # noqa: E402
from core.clock import Clock                 # noqa: E402
from core.journal import Journal             # noqa: E402
from core.rand import Rand                   # noqa: E402
from world import Environment, Factory       # noqa: E402

TICKS = 900
LEAN_AT = 300


class FakeDrive:
    """一个可控的驱力：只为了在单元层把"饿不饿"钉死。"""

    def __init__(self, level: float, lo: float = 30.0) -> None:
        self.level = level
        self.lo = lo

    @property
    def deficit(self) -> float:
        return max(0.0, self.lo - self.level)


def unit_layer() -> dict:
    """单元层：把"改没改"拿在手里。"""
    out = {}
    p = Pain()
    drive_full = FakeDrive(60.0)          # 根本不饿（deficit = 0）

    # 1) 不改：每一步都栽同一个坑
    line = [p.sense(drive_full, in_pit=True, switched=False).level for _ in range(10)]
    out["no_change_levels"] = line
    out["no_change_monotone"] = all(b >= a for a, b in zip(line, line[1:]))
    out["no_change_climbs"] = line[-1] > line[0]
    out["not_hungry_but_hurts"] = line[0] > 0.0 and drive_full.deficit == 0.0

    # 2) 改了：换路
    p2 = Pain()
    for _ in range(6):
        p2.sense(drive_full, in_pit=True, switched=False)
    before = p2.grudge
    seq = [p2.sense(drive_full, in_pit=False, switched=True).grudge for _ in range(6)]
    out["relief_seq"] = seq
    out["relief_works"] = before > 0 and seq[-1] < before and seq[-1] <= before * 0.1

    # 3) 改了之后不再疼
    out["after_relief_level"] = p2.sense(drive_full, in_pit=False, switched=False).level

    # 4) 上有顶
    p3 = Pain()
    for _ in range(200):
        p3.sense(drive_full, in_pit=True, switched=False)
    out["capped"] = p3.grudge <= p3.grudge_cap + 1e-9

    # 5) 急疼：突然下坠
    p4 = Pain()
    p4.sense(FakeDrive(60.0))
    out["acute_fires"] = p4.sense(FakeDrive(20.0)).acute
    out["acute_silent_when_steady"] = not p4.sense(FakeDrive(20.0)).acute
    return out


def live_pair(seed: int = 42, ticks: int = TICKS):
    """活体层：甲永不改、乙会改，同一个世界。"""
    out = {}
    for name, learn in (("不改", False), ("改了", True)):
        rng = Rand(seed)
        env = Environment(phase="abundant", rng=rng.child("env"))
        factory = Factory(rng=rng.child("factory"), ambient_every=25)
        journal = Journal()
        bus = Bus(journal)
        being = Being(name, env=env, rng=rng.child("being"), journal=journal, learn=learn)
        clock = Clock(slow_every=10)
        inbox: list = []
        bus.subscribe("world.event", lambda _t, m: inbox.append(m))

        curve, prev = [], None
        for _ in range(ticks):
            tk = clock.tick()
            t = tk.t
            if t == LEAN_AT:
                env.shift_to("barren")          # 枯竭：grab 变成坑
            inbox.clear()
            events, prev = factory.poll(env, t, prev)
            for ev in events:
                bus.publish("world.event", ev)
            env.step()
            being.tick(inbox, t, slow=tk.slow)
            if t % 100 == 0:
                curve.append((t, round(being.pain.grudge, 2), round(being.pain.total, 1)))
        out[name] = {
            "being": being, "curve": curve,
            "total": round(being.pain.total, 1),
            "grudge_end": round(being.pain.grudge, 2),
            "actions_after": None,
        }
    return out


def hr(n: int = 88) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    u = unit_layer()
    live = live_pair(seed=args.seed)

    hr()
    print("  疼验收台 —— 「改了就不疼，不改就一直疼」")
    hr()
    print("  疼分两块：结果疼 base（环境给的：饿不饿）+ 过程疼 grudge（你自己攒的：改没改）")

    head("单元层：把「改没改」拿在手里（此时 drive.deficit = 0，它根本不饿）")
    print(f"  不改：level 序列 {u['no_change_levels']}")
    print(f"        单调递增 {u['no_change_monotone']}　"
          f"**不饿也疼** {u['not_hungry_but_hurts']}（这 10 拍全是纯过程疼）")
    print(f"  改了：grudge 消退序列 {u['relief_seq']}")
    print(f"        消退生效 {u['relief_works']}　之后 level = {u['after_relief_level']}")
    print(f"  上有顶 {u['capped']}　急疼触发 {u['acute_fires']}　"
          f"平稳时不误报 {u['acute_silent_when_steady']}")

    head("活体层：甲永不改（learn=False）／乙会改（learn=True），同一个世界")
    print(f"  {'t':>6}{'甲 grudge':>12}{'乙 grudge':>12}{'甲累计疼':>12}{'乙累计疼':>12}")
    for (t, ga, pa), (_, gb, pb) in zip(live["不改"]["curve"], live["改了"]["curve"]):
        print(f"  {t:>6}{ga:>12}{gb:>12}{pa:>12}{pb:>12}")
    print()
    print(f"  甲（不改）：总疼 {live['不改']['total']:.1f}　末了还欠着 grudge "
          f"{live['不改']['grudge_end']}")
    print(f"  乙（改了）：总疼 {live['改了']['total']:.1f}　末了 grudge "
          f"{live['改了']['grudge_end']}")
    print(f"  疼的差：甲是乙的 {live['不改']['total'] / max(1e-9, live['改了']['total']):.0f} 倍")

    head(f"验收判据（seed={args.seed}）")
    y1 = u["no_change_monotone"] and u["no_change_climbs"] and all(v > 0 for v in u["no_change_levels"])
    y2 = u["relief_works"] and u["after_relief_level"] == 0.0
    y3 = u["not_hungry_but_hurts"]
    y4 = u["capped"] and max(u["no_change_levels"]) <= 30.0
    y5 = u["acute_fires"] and u["acute_silent_when_steady"]
    y6 = live["不改"]["total"] > live["改了"]["total"] * 3
    y7 = live["不改"]["grudge_end"] > live["改了"]["grudge_end"]
    checks = [
        ("Y1 **不改就一直疼**（每步都不减、确实在爬，且从不回到 0）",
         y1, f"level 序列 {u['no_change_levels'][:6]}… 爬升 {u['no_change_climbs']}"),
        ("Y2 **改了就不疼**（换路后 grudge 乘性消退到 0）",
         y2, f"消退序列 {u['relief_seq']} → 之后 level = {u['after_relief_level']}"),
        ("Y3 ★★ **不饿也疼**（deficit=0 时疼仍 > 0，全部来自过程疼）",
         y3, f"deficit={0.0}，level={u['no_change_levels'][0]}"),
        ("Y4 上有顶下有底（grudge ≤ 顶，level ≤ ceiling）",
         y4, f"capped={u['capped']}，最大 level={max(u['no_change_levels'])}"),
        ("Y5 急疼看下坠（突然掉得厉害才报急，平稳时不误报）",
         y5, f"下坠触发 {u['acute_fires']}，平稳 {u['acute_silent_when_steady']}"),
        ("Y6 活体对照：不改的个体总疼远高于会改的",
         y6, f"甲 {live['不改']['total']:.1f} vs 乙 {live['改了']['total']:.1f}"),
        ("Y7 活体对照：不改的个体末了还欠着过程疼",
         y7, f"甲 grudge {live['不改']['grudge_end']} vs 乙 {live['改了']['grudge_end']}"),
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
