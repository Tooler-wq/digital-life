# -*- coding: utf-8 -*-
"""S1 婴儿期 —— 最小可跑的生命，以及七条验收判据。

总纲第 0 阶段：**有「疼/不疼」反应、有驱力、会记账本 → 有了「想活、想避疼」的内在状态。**

这台子里没有任何器官、没有模型、没有"任务"这个词。
只有一个个体、一个会翻脸的世界、和一件它必须学会的事。

    世界的时间线：富足 → 枯竭 → 只有存量
    个体要学会的：（富足）靠抢  →（枯竭）改找 →（只有存量）又得抢回来

验收（程序化，退出码 0 = 全过）：

    P1 内核零模型依赖          P2 世界的收支自检通过
    P3 情境翻转 → 行为跟着变    P4 打脸数 > 0
    P5 同 seed 逐字复现         P6 异 seed 有分歧
    P7 拔掉学习 → 疼显著更高   （疼驱动学习的因果证据）

用法：

    python run/infant.py            # 跑验收台
    python run/infant.py --seed 7   # 换一颗种子
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import sys
from collections import Counter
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

# ---------------------------------------------------------------------------
# 时间线：环境法则的宏观档位（外部推进，不可逆）
# ---------------------------------------------------------------------------
TIMELINE = ((0, "abundant"), (300, "barren"), (900, "stock_only"))
TICKS = 1200
SEGMENTS = (
    ("富足 abundant", 0, 300),
    ("枯竭 barren", 300, 900),
    ("只有存量 stock_only", 900, 1200),
)
KERNEL_DIRS = ("core", "world", "being", "route", "ledger")
PROJECT_PKGS = {"core", "world", "being", "route", "ledger", "organs", "voice", "observe", "run"}


# ---------------------------------------------------------------------------
# 跑一世
# ---------------------------------------------------------------------------
def live(seed: int | None = 42, ticks: int = TICKS, learn: bool = True):
    rng = Rand(seed)
    env = Environment(phase="abundant", rng=rng.child("env"))
    factory = Factory(rng=rng.child("factory"), ambient_every=25)
    journal = Journal()
    bus = Bus(journal)
    being = Being("个体", env=env, rng=rng.child("being"), journal=journal, learn=learn)
    clock = Clock(slow_every=10)

    inbox: list = []
    bus.subscribe("world.event", lambda _topic, msg: inbox.append(msg))

    rows = []
    prev = None
    for _ in range(ticks):
        tk = clock.tick()
        t = tk.t
        for at, phase in TIMELINE:
            if t == at:
                env.shift_to(phase)
        inbox.clear()
        events, prev = factory.poll(env, t, prev)
        for ev in events:
            bus.publish("world.event", ev)      # 一切经总线：个体不知道工厂存在
        env.step()
        rows.append(being.tick(inbox, t, slow=tk.slow))
    return env, being, bus, journal, rows


def dominant(rows, lo: int, hi: int) -> str | None:
    c = Counter(r["action"] for r in rows if lo <= r["t"] < hi)
    return c.most_common(1)[0][0] if c else None


def digest(seed: int, learn: bool = True) -> str:
    _env, being, _bus, _j, rows = live(seed=seed, learn=learn, ticks=TICKS)
    payload = json.dumps({
        "rows": [(r["t"], r["state"], r["action"], round(r["net"], 4), round(r["pain"], 4))
                 for r in rows],
        "nerves": being.nerves.snapshot(),
        "pain": being.pain.snapshot(),
    }, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# P1：零模型依赖的静态检查
# ---------------------------------------------------------------------------
def scan_imports() -> list[tuple[str, str]]:
    bad: list[tuple[str, str]] = []
    for d in KERNEL_DIRS:
        for p in sorted((ROOT / d).rglob("*.py")):
            tree = ast.parse(p.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                tops = []
                if isinstance(node, ast.Import):
                    tops = [a.name.split(".")[0] for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    tops = [node.module.split(".")[0]]
                for top in tops:
                    if top not in sys.stdlib_module_names and top not in PROJECT_PKGS:
                        bad.append((f"{d}/{p.name}", top))
    return bad


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------
def hr(n: int = 78) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def report(env, being, bus, journal, rows) -> None:
    hr()
    print("  S1 婴儿期 —— 最小可跑的生命（纯规则 / 零模型 / 零器官）")
    hr()
    print("  世界法则（写死的，规则 A）：净收益 = 拿到 - 动作成本 - 基础代谢 1.5")
    for name, spec in (("abundant", "富足"), ("barren", "枯竭"), ("stock_only", "只有存量")):
        from world.environment import PHASES
        p = PHASES[name]
        print(f"    {name:<11}({spec}) 回补 {p['regrow']:>5.1f}  流量 {p['flow']:>4.1f}")
    print(f"  时间线：{TIMELINE[0][1]} → {TIMELINE[1][1]} → {TIMELINE[2][1]}     "
          f"（相位迁移 {env.shifts} 次，只增不回）")

    head("每段它选了什么")
    print(f"{'段':<24}{'主导动作':>10}{'选择分布':>34}{'疼合计':>10}{'打脸':>8}")
    for name, lo, hi in SEGMENTS:
        seg = [r for r in rows if lo <= r["t"] < hi]
        c = Counter(r["action"] for r in seg)
        total = max(1, len(seg))
        dist = "  ".join(f"{a}={c[a] / total:.2f}" for a in sorted(c, key=lambda k: -c[k]))
        print(f"{name:<24}{dominant(rows, lo, hi) or '-':>10}{dist:>34}"
              f"{sum(r['pain'] for r in seg):>10.1f}{sum(1 for r in seg if r['punched']):>8}")

    head("经验账（它自己长出来的东西）")
    for key, st in being.experience.snapshot().items():
        print(f"  {key:<20} n={st['n']:<5} 均益={st['mean']:+.2f}  {st['tag']}")

    head("元经验（个案归并成的结论 —— 1 替 N）")
    if not being.meta.count:
        print("  （还没有归并发生。单情境长不出元经验 —— 这是对的，不是缺陷）")
    for action, c in being.meta.snapshot().items():
        per = "  ".join(f"{k}={v:+.2f}" for k, v in sorted(c["per_state"].items()))
        print(f"  {action}：{per}")
        print(f"       → 在 {'/'.join(c['good']) or '—'} 上划算；"
              f"在 {'/'.join(c['bad']) or '—'} 上是坑"
              f"（吸收个案 {c['subsumed']} 条 / 观测 {c['obs']} 次"
              f" / 修订 {c['revisions']} 次 / 无条件结论退役 {c['retired_always']} 条）")

    head("打脸日志（经验说赚，实测亏了）")
    if not being.punch_log:
        print("  （一次都没被打脸 —— 如果世界翻过脸，这就不正常）")
    for row in being.punch_log[:12]:
        print(f"  t={row['t']:<5} 情境={row['state']:<5} 动作={row['action']:<5} "
              f"经验预期={row['expected']:+.2f}  实测={row['net']:+.2f}  依据={row['source']}")
    if len(being.punch_log) > 12:
        print(f"  …… 共 {len(being.punch_log)} 次")

    head("生命体征")
    print(f"  活了 {being.units} 拍　回头想过 {being.thoughts} 次　"
          f"总线投递 {bus.published} 次　日志 {len(journal)} 行（只追加）")
    print(f"  驱力 {being.drive.snapshot()}　疼 {being.pain.snapshot()}")


# ---------------------------------------------------------------------------
# 验收
# ---------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=TICKS)
    args = ap.parse_args()

    env, being, bus, journal, rows = live(seed=args.seed, ticks=args.ticks)
    report(env, being, bus, journal, rows)

    head("验收判据")

    # P1 零模型依赖
    bad = scan_imports()
    p1 = not bad

    # P2 世界的收支自检（构造每个相位都不许抛）
    from world.environment import PHASES
    try:
        for name in PHASES:
            Environment(phase=name)
        p2, p2_note = True, "全部相位通过收支自检"
    except Exception as exc:                      # pragma: no cover
        p2, p2_note = False, str(exc)

    # P3 情境翻转 → 行为跟着变
    doms = [dominant(rows, lo, hi) for _n, lo, hi in SEGMENTS]
    p3 = doms == ["grab", "seek", "grab"]

    # P4 打脸数 > 0
    p4 = being.punches > 0

    # P5 / P6 复现与分歧
    d_a, d_b = digest(args.seed), digest(args.seed)
    p5 = d_a == d_b
    p6 = digest(1) != digest(7)

    # P7 拔掉学习 → 疼显著更高
    _e2, being_c, _b2, _j2, _r2 = live(seed=args.seed, learn=False)
    p7 = being_c.pain.total > being.pain.total * 5

    checks = [
        ("P1 内核零模型依赖（core/world/being/route 只 import 标准库）",
         p1, "无越界" if p1 else f"越界：{bad}"),
        ("P2 世界的收支自检通过（回补 ≥ 单次抢食，情境不由行为决定）",
         p2, p2_note),
        ("P3 情境翻转 → 行为跟着变（三段主导动作 = grab / seek / grab）",
         p3, " / ".join(d or "-" for d in doms)),
        ("P4 打脸数 > 0（经验失效过，才有失效条件可记）",
         p4, f"{being.punches} 次"),
        ("P5 同 seed 逐字复现", p5, d_a[:16]),
        ("P6 异 seed 有分歧（熵源生效）", p6, f"{digest(1)[:8]} ≠ {digest(7)[:8]}"),
        ("P7 拔掉学习 → 疼显著更高（疼驱动学习的因果证据）",
         p7, f"学习 {being.pain.total:.1f} vs 不学 {being_c.pain.total:.1f}"),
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
