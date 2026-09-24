# -*- coding: utf-8 -*-
"""S2 对照台 —— 同一具身体，唯一变量写在行首。

验的是《认知总纲》§5.1.1：**经验 → 被打脸 → 元经验**。
四臂 2×2 + 归并开关：

    甲 环境不翻转        —— 没打脸会怎样
    乙 有条件的经验+归并 —— 被打脸 → 质变
    丙 有条件但不归并    —— 行为或许一样，但结构上有没有质变？
    丁 无条件的经验      —— 打脸没被钉上条件会怎样

用法：

    python run/control.py             # 四臂对照（seed=42）
    python run/control.py --seed 7
    python run/control.py --seeds     # 多 seed 复现表
"""

from __future__ import annotations

import argparse
import hashlib
import json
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
from core.bus import Bus                     # noqa: E402
from core.clock import Clock                 # noqa: E402
from core.journal import Journal             # noqa: E402
from core.rand import Rand                   # noqa: E402
from world import Environment, Factory       # noqa: E402
from world.actions import net_of             # noqa: E402

TICKS = 1200
FLIP_AT = 300
BACK_AT = 900
SEGMENTS = (("富足", 0, 300), ("枯竭", 300, 900), ("只有存量", 900, 1200))

ARMS = (
    ("甲 环境恒定",      dict(flip=False)),
    ("乙 环境翻转",      dict(flip=True)),
    ("丙 翻转·拔归并",   dict(flip=True, merge_on=False)),
    ("丁 翻转·拔条件化", dict(flip=True, condition_blind=True)),
)


# ---------------------------------------------------------------------------
def live(seed: int = 42, ticks: int = TICKS, flip: bool = True,
         merge_on: bool = True, condition_blind: bool = False, learn: bool = True):
    rng = Rand(seed)
    env = Environment(phase="abundant", rng=rng.child("env"))
    factory = Factory(rng=rng.child("factory"), ambient_every=25)
    journal = Journal()
    bus = Bus(journal)
    being = Being("个体", env=env, rng=rng.child("being"), journal=journal,
                  learn=learn, merge_on=merge_on, condition_blind=condition_blind)
    clock = Clock(slow_every=10)

    inbox: list = []
    bus.subscribe("world.event", lambda _topic, msg: inbox.append(msg))

    rows = []
    prev = None
    for _ in range(ticks):
        tk = clock.tick()
        t = tk.t
        if flip:
            if t == FLIP_AT:
                env.shift_to("barren")
            elif t == BACK_AT:
                env.shift_to("stock_only")
        inbox.clear()
        events, prev = factory.poll(env, t, prev)
        for ev in events:
            bus.publish("world.event", ev)
        env.step()
        rows.append(being.tick(inbox, t, slow=tk.slow))
    return env, being, rows


def stats(being: Being, rows: list) -> dict:
    def seg(lo, hi):
        return [r for r in rows if lo <= r["t"] < hi]

    def share(rs, a):
        return sum(1 for r in rs if r["action"] == a) / len(rs) if rs else 0.0

    def pain(lo, hi):
        return sum(r["pain"] for r in seg(lo, hi))

    def hits(lo, hi):
        return sum(1 for r in seg(lo, hi) if r["punched"])

    return {
        "punches": being.punches,
        "punches_lean": hits(300, 900),
        "meta": being.meta.count,
        "subsumed": being.meta.subsumed,
        "meta_used": being.meta_used,
        "revisions": being.meta.revisions,
        "retired_always": sum(c["retired_always"] for c in being.meta.snapshot().values()),
        "live_cases": being.experience.live_count,
        "archived": being.experience.archived_count,
        "pain_total": round(being.pain.total, 1),
        "pain_lean": round(pain(300, 900), 1),
        "pain_rich2": round(pain(900, 1200), 1),
        "grudge_end": round(being.pain.grudge, 2),      # 末了还欠着多少“过程疼”
        "chronic": being.pain.snapshot()["chronic"],      # “赖在坑里不走”的次数（慢疼）
        "acute": being.pain.snapshot()["acute"],
        "grab_abund": round(share(seg(0, 300), "grab"), 3),
        "grab_lean": round(share(seg(300, 900), "grab"), 3),
        "seek_lean": round(share(seg(300, 900), "seek"), 3),
        "grab_rich2": round(share(seg(900, 1200), "grab"), 3),
        "energy_end": round(being.drive.level, 1),
        "lo": being.drive.lo,
    }


def run_arm(seed: int, kw: dict) -> tuple[dict, Being, list]:
    _env, being, rows = live(seed=seed, **kw)
    return stats(being, rows), being, rows


def digest(seed: int, kw: dict) -> str:
    _env, being, rows = live(seed=seed, **kw)
    payload = json.dumps({
        "rows": [(r["t"], r["state"], r["action"], round(r["net"], 4), round(r["pain"], 4))
                 for r in rows],
        "exp": being.experience.snapshot(),
        "meta": being.meta.snapshot(),
    }, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
def verdicts(res: dict) -> list[tuple[str, bool]]:
    A, B, C, D = (res[n] for n, _ in ARMS)
    return [
        ("P1 环境恒定：没打脸 → 长不出元经验",
         A["punches"] == 0 and A["meta"] == 0),
        ("P2 环境翻转：被打脸 → 质变（元经验≥1 且 1 替 N 且真被决策用上）",
         B["punches"] >= 1 and B["meta"] >= 1 and B["subsumed"] >= 2 and B["meta_used"] >= 1),
        ("P3 环境翻转：枯竭段换路（grab≤5% 且 seek≥90%）",
         B["grab_lean"] <= 0.05 and B["seek_lean"] >= 0.90),
        ("P4 环境翻转：枯竭段疼 ≪ 拔掉条件化（改了→疼消退）",
         B["pain_lean"] * 2 < D["pain_lean"]),
        ("P5 回到只有存量：带条件的经验走回 grab（≥50%）",
         B["grab_rich2"] >= 0.50),
        ("P6 拔掉条件化：枯竭段打脸上百次仍在该避的地方继续踩",
         D["punches"] >= 100 and D["grab_lean"] >= 0.30 and D["meta"] == 0),
        ("P7 拔掉条件化：回到只有存量拿不出笃定结论（摇摆）→ 一直挨饿",
         D["grab_rich2"] <= 0.75 and B["grab_rich2"] >= 0.85
         and D["pain_rich2"] > 1000
         and D["chronic"] > B["chronic"] * 3 + 10),
         # ★ 末了一条用**慢疼次数**（chronic = 连续赖在同一个坑里 8 拍以上）：
         #   这正是“不改就一直疼”的度量。用疼总量不行 —— 会改的个体也会疼
         #   （它在学新东西），两种疼性质不同；用末了的过程疼也不行 ——
         #   它会摇摆着换路，grudge 被消退抹掉。
        ("P8 拔掉归并：行为仍对但无元经验（质变是可单独指认的结构事件）",
         C["meta"] == 0 and C["grab_lean"] <= 0.05 and C["grab_rich2"] >= 0.50),
        ("P9 环境恒定：以 grab 为主且终局没饿死",
         A["grab_abund"] >= 0.50 and A["energy_end"] >= A["lo"]),
    ]


# ---------------------------------------------------------------------------
def hr(n: int = 78) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def report(res: dict, being_b: Being) -> None:
    hr()
    print("  S2 对照台 —— 经验 → 被打脸 → 元经验（纯规则 / 零模型 / 零器官）")
    hr()
    print("  时间线：富足(0-300) → 枯竭(300-900) → 只有存量(900-1200)")
    print("  同一具身体、同一批事件、同一节奏；唯一变量写在行首")

    head("四臂读数（seed=42，1200 拍）")
    cols = ("punches", "punches_lean", "meta", "subsumed", "meta_used", "archived",
            "live_cases", "pain_lean", "pain_rich2", "grab_lean", "seek_lean", "grab_rich2")
    print(f"{'臂':<20}" + "".join(f"{c:>13}" for c in cols))
    for name, _ in ARMS:
        r = res[name]
        print(f"{name:<20}" + "".join(f"{r[c]:>13}" for c in cols))

    head("关键对照（唯一变量在行首）")
    A, B, C, D = (res[n] for n, _ in ARMS)
    rows = [
        ("甲 环境不翻转",
         f"打脸 {A['punches']} 次 → 元经验 {A['meta']} 条：**没打脸，就长不出元经验**"),
        ("乙 有条件的经验+归并",
         f"枯竭段只被打脸 {B['punches_lean']} 次就换路 → 枯竭段疼 {B['pain_lean']:.0f}"
         f" → 回只有存量笃定抢 grab {B['grab_rich2'] * 100:.1f}%"),
        ("丙 有条件但不归并",
         f"行为与乙（枯竭段打脸 {C['punches_lean']} = {B['punches_lean']} 次，"
         f"grab 占比 {C['grab_lean']:.3f} = {B['grab_lean']:.3f}）→ 但元经验 {C['meta']} 条："
         f"**质变是可单独指认的结构事件**"),
        ("丁 无条件的经验",
         f"枯竭段被打脸 {D['punches_lean']} 次仍 {D['grab_lean'] * 100:.1f}% 在坑里"
         f" → 枯竭段疼 {D['pain_lean']:.0f}（乙：{B['pain_lean']:.0f}）"
         f" → 回只有存量只有 {D['grab_rich2'] * 100:.1f}% 地摇摆"),
    ]
    for who, what in rows:
        print(f"  {who:<20}{what}")

    head("乙臂长出来的元经验（可读的结论）")
    if not being_b.meta.count:
        print("  （没有）")
    for action, c in being_b.meta.snapshot().items():
        per = "  ".join(f"{k}={v:+.2f}" for k, v in sorted(c["per_state"].items()))
        print(f"  {action}：{per}")
        print(f"       → 在 {'/'.join(c['good']) or '—'} 上划算；"
              f"在 {'/'.join(c['bad']) or '—'} 上是坑"
              f"（吸收个案 {c['subsumed']} 条 / 观测 {c['obs']} 次"
              f" / 修订 {c['revisions']} 次 / 无条件结论退役 {c['retired_always']} 条）")


def seed_table(all_res: dict, seeds: list[int]) -> bool:
    head("多 seed 复现（每个 seed 都要满足 P1–P9）")
    print(f"{'seed':>6}   " + "".join(f"{n.split()[0]:>8}" for n, _ in ARMS) + f"{'判据':>10}")
    ok_all = True
    for s in seeds:
        res = all_res[s]
        ok = all(v for _t, v in verdicts(res))
        ok_all = ok_all and ok
        marks = "".join(f"{res[n]['meta']}/{res[n]['punches']:>4}" for n, _ in ARMS)
        print(f"{s:>6}   {marks:<32}{'PASS' if ok else 'FAIL':>10}")
    print()
    print("  格内 = 元经验条数 / 打脸次数")
    return ok_all


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--seeds", action="store_true", help="跑多 seed 复现表")
    args = ap.parse_args()

    seeds = [1, 7, 42, 99, 123]
    res, being_b = {}, None
    for name, kw in ARMS:
        r, being, _rows = run_arm(args.seed, kw)
        res[name] = r
        if name.startswith("乙"):
            being_b = being

    report(res, being_b)

    head(f"验收判据（seed={args.seed}）")
    vs = verdicts(res)
    for text, ok in vs:
        print(f"  {'✓' if ok else '✗'}  {text}")

    # P10 复现 / P11 多 seed
    kw_b = dict(ARMS[1][1])
    p10 = digest(args.seed, kw_b) == digest(args.seed, kw_b)

    ok_all = True
    if args.seeds:
        all_res = {s: {n: run_arm(s, kw)[0] for n, kw in ARMS} for s in seeds}
        ok_all = seed_table(all_res, seeds)

    head("汇总")
    print(f"  {'✓' if p10 else '✗'}  P10 同 seed 两次运行逐字一致")
    if args.seeds:
        print(f"  {'✓' if ok_all else '✗'}  P11 {len(seeds)} 个 seed 全部满足 P1–P9")
    passed = sum(1 for _t, ok in vs if ok) + int(p10) + (int(ok_all) if args.seeds else 0)
    total = len(vs) + 1 + (1 if args.seeds else 0)
    print()
    print(f"  判据合计：{passed} / {total} ✓")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
