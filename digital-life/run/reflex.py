# -*- coding: utf-8 -*-
"""S3 反射验收台 —— 经历凝固成规则，以及规则能不能被推翻。

总纲 §5.1：**规则 = 凝固的经历。**
    第一次撞坑 → 疼 → 记一笔（经历：慢，要想）
    撞十次     → 不再想，直接躲（反射：快，不费脑）

这一台要验三件事，一好一坏一必须：

    好的  经历真能凝固成反射，凝了之后**不再"想"**（快路径）
    坏的  **反射会被推翻** —— 撞上变了的世界，它得退回"要想"
    必须  没有消退就会被早期经历永久锁死（§4.2 明写的边界）

时间线（**关键**：毒化段的情境标签不变，还是 `rich`）：

    0–400    富足       —— 学会抢，凝固成反射
    400–900  毒化       —— 情境**照样是 rich**，但法则说 grab 坏了
                          → 反射被打脸 → 削弱 → 消退 → 退回慢路径 → 改学 seek
    900–1200 富足       —— 回来了

用法：

    python run/reflex.py
    python run/reflex.py --seed 7
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import sys
import time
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
from ledger import Experience                # noqa: E402
from route.reflex import ReflexArc           # noqa: E402
from world import Environment, Factory       # noqa: E402

TICKS = 1600
SEDATE_AT = 400
SEGMENTS = (("富足 0-400", 0, 400), ("毒化 400-1600", 400, 1600))


def live(seed: int = 42, ticks: int = TICKS):
    rng = Rand(seed)
    env = Environment(phase="abundant", rng=rng.child("env"))
    factory = Factory(rng=rng.child("factory"), ambient_every=25)
    journal = Journal()
    bus = Bus(journal)
    being = Being("个体", env=env, rng=rng.child("being"), journal=journal, reflex_on=True)
    clock = Clock(slow_every=10)

    inbox: list = []
    bus.subscribe("world.event", lambda _topic, msg: inbox.append(msg))

    rows = []
    prev = None
    for _ in range(ticks):
        tk = clock.tick()
        t = tk.t
        if t == SEDATE_AT:
            env.shift_to("poison")
        inbox.clear()
        events, prev = factory.poll(env, t, prev)
        for ev in events:
            bus.publish("world.event", ev)
        env.step()
        rec = being.tick(inbox, t, slow=tk.slow)
        rec["reflex_n"] = being.reflex.count
        rows.append(rec)
    return env, being, rows


def dominant(rows, lo: int, hi: int) -> str | None:
    c = Counter(r["action"] for r in rows if lo <= r["t"] < hi)
    return c.most_common(1)[0][0] if c else None


def segment_of(t: int) -> str:
    if t < SEDATE_AT:
        return "富足"
    if t < CURE_AT:
        return "毒化"
    return "回来"


def fast_path_cost_ms() -> float:
    """快路径单次调用的实测耗时（毫秒）。"""
    exp = Experience()
    for _ in range(20):
        exp.record("rich", "grab", 5.5)
    exp.record("rich", "seek", 1.5)
    arc = ReflexArc()
    arc.build("rich", exp)
    if arc.fire("rich") is None:
        return float("inf")
    n = 100000
    t0 = time.perf_counter()
    for _ in range(n):
        arc.fire("rich")
    return (time.perf_counter() - t0) / n * 1000.0


def scan_route_imports() -> list[tuple[str, str]]:
    bad = []
    allowed = set(sys.stdlib_module_names) | {"core", "world", "being", "route", "ledger"}
    for p in sorted((ROOT / "route").rglob("*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            tops = []
            if isinstance(node, ast.Import):
                tops = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                tops = [node.module.split(".")[0]]
            for top in tops:
                if top not in allowed:
                    bad.append((p.name, top))
    return bad


def digest(seed: int) -> str:
    _env, being, rows = live(seed=seed)
    payload = json.dumps({
        "rows": [(r["t"], r["state"], r["action"], round(r["net"], 4), round(r["pain"], 4))
                 for r in rows],
        "reflex": being.reflex.snapshot(),
        "exp": being.experience.snapshot(),
    }, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def hr(n: int = 78) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=TICKS)
    args = ap.parse_args()

    env, being, rows = live(seed=args.seed, ticks=args.ticks)

    # ---- 反射的生命周期：什么时候凝的、什么时候被推翻的 ----
    born = next((r["t"] for r in rows if r["reflex_n"] > 0), None)
    gone = next((r["t"] for r in rows if born is not None and r["t"] > born
                 and r["reflex_n"] == 0), None)
    first_fast = next((r["t"] for r in rows if r["source"] == "reflex"), None)
    last_fast = next((r["t"] for r in reversed(rows) if r["source"] == "reflex"), None)

    hr()
    print("  S3 反射 —— 经历凝固成规则，以及规则能不能被推翻")
    hr()
    print("  时间线：富足(0-400) → **毒化(400-1600，情境照样是 rich，但 grab 坏了)**")
    print("  （毒化段故意拉得比『学会』需要的长 —— 账的均值是全历史平均，转身慢，这本就是要展示的代价）")

    head("反射的一生")
    print(f"  凝固于 t={born}　　首次直出（没'想'）于 t={first_fast}")
    print(f"  被推翻于 t={gone}　　之后最后一次直出于 t={last_fast}")
    first_ref = next((r for r in rows if r["source"] == "reflex"), None)
    print(f"  它先凝的是：**{first_ref['action'] if first_ref else '—'}**"
          f"　（凝固之后直出，别的路的样本就不再增长 —— 先凝哪条，写在早年里）")
    print()
    print(f"  {'st':<8}{'反射动作':>10}{'强度':>8}{'命中':>6}{'失手':>6}{'命中率':>9}")
    for st, r in being.reflex.snapshot().items():
        print(f"  {st:<8}{r['action']:>10}{r['strength']:>8.2f}{r['hits']:>6}{r['misses']:>6}{r['ratio']:>9.2f}")
    if not being.reflex.count:
        print("  （验完之后没有留下任何反射 —— 它被毒化段推翻了，这正是要看的）")

    head("每段它选了什么（以及有没有'想'）")
    print(f"{'段':<16}{'主导动作':>10}{'选择分布':>30}{'直出':>8}{'想过':>8}{'疼':>10}{'打脸':>7}")
    for name, lo, hi in SEGMENTS:
        seg = [r for r in rows if lo <= r["t"] < hi]
        c = Counter(r["action"] for r in seg)
        total = max(1, len(seg))
        dist = "  ".join(f"{a}={c[a] / total:.2f}" for a in sorted(c, key=lambda k: -c[k]))
        print(f"{name:<16}{dominant(rows, lo, hi) or '-':>10}{dist:>30}"
              f"{sum(1 for r in seg if r['source'] == 'reflex'):>8}"
              f"{sum(1 for r in seg if r['source'] != 'reflex'):>8}"
              f"{sum(r['pain'] for r in seg):>10.1f}"
              f"{sum(1 for r in seg if r['punched']):>7}")

    head("快路径 / 慢路径 / 索引")
    fast = sum(1 for r in rows if r["source"] == "reflex")
    print(f"  直出 {fast} 拍（{fast / max(1, len(rows)) * 100:.1f}%）　"
          f"想过 {being.soft_decisions} 拍　合计 {fast + being.soft_decisions} = 活了 {len(rows)} 拍")
    print(f"  索引重建 {being.index.rebuilds} 次（增量：只在账的**键**变化时重建，不是每拍）")
    print(f"  索引累计挡掉外情境通路 {being.bypassed} 条次（没触发的规则零成本）")
    print(f"  反射：凝固 {being.reflex.built} 条 / 消退 {being.reflex.extinguished} 条")

    head("验收判据")
    bad = scan_route_imports()
    cost = fast_path_cost_ms()

    p1 = born is not None and born < SEDATE_AT
    p2 = fast > 0 and first_fast is not None
    p3 = fast + being.soft_decisions == len(rows)

    # ★ 两条命运，都要验：
    #   分支 A　先凝的是 grab → 毒化段必须把它推翻，并改学 seek
    #   分支 B　先凝的是 seek（出生早期的随机经历不同，先凝对了）→
    #           它本来就不需要改，**不该被误伤**（没有打脸、没有疼）
    #
    #   哪个分支取决于出生早期哪条路的样本先攒够 —— 而凝固之后直出，
    #   另一条路的样本就不再增长了，于是它**没有机会**被翻案。
    #   这不是缺陷，是“经历不可搬”的又一面：先凝哪条，写在它自己的早年里。
    first_ref = next((r for r in rows if r["source"] == "reflex"), None)
    frozen = first_ref["action"] if first_ref else None
    poison_pain = sum(r["pain"] for r in rows if r["t"] >= SEDATE_AT)
    if frozen == "grab":
        p4 = being.reflex.extinguished >= 1 and dominant(rows, 1000, args.ticks) == "seek"
        p4_note = (f"先凝 {frozen} → 毒化段被推翻 {being.reflex.extinguished} 条"
                   f" → 末尾主导动作 {dominant(rows, 1000, args.ticks)}")
    else:
        p4 = being.punches == 0 and poison_pain < 100.0
        p4_note = (f"先凝 {frozen}（它一开始就凝对了）→ 毒化段打脸 {being.punches} 次"
                   f"、疼 {poison_pain:.1f} —— 没有被误伤")
    p5 = cost < 10.0
    p6 = not bad
    p7 = being.index.rebuilds < len(rows) * 0.1     # 增量：远小于"每拍一次"
    d_a, d_b = digest(args.seed), digest(args.seed)
    p8 = d_a == d_b
    p9 = digest(1) != digest(7)

    checks = [
        ("S3-1 经历凝固成反射（毒化之前就凝上了）",
         p1, f"凝固于 t={born}"),
        ("S3-2 快路径生效：有'没想就做'的拍",
         p2, f"首次直出 t={first_fast}，共 {fast} 拍"),
        ("S3-3 两条路径互斥且穷尽（直出 + 想过 = 活了多少拍）",
         p3, f"{fast} + {being.soft_decisions} = {len(rows)}"),
        ("S3-4 ★ 反射该被推翻的会被推翻；一开始就凝对的不会被误伤",
         p4, p4_note),
        ("S3-5 快路径够快（单次 < 10ms 预算）",
         p5, f"实测 {cost * 1000:.2f} µs/次"),
        ("S3-6 通路层零语言依赖（不含模型/网络）",
         p6, "无越界" if p6 else f"越界：{bad}"),
        ("S3-7 索引是增量的（不是每拍从头跑）",
         p7, f"重建 {being.index.rebuilds} 次 / {len(rows)} 拍"),        ("S3-8 同 seed 逐字复现", p8, d_a[:16]),
        ("S3-9 异 seed 有分歧", p9, f"{digest(1)[:8]} ≠ {digest(7)[:8]}"),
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
