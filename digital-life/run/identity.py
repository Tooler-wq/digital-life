# -*- coding: utf-8 -*-
"""S9 个体指纹 / 孤儿理由 —— 它和别的个体差在哪，差得站不站得住。

总纲：**个体性只能生长**（不是训练出来的，是活出来的）。
那它就得**可测**。这一台验三件事：

    ① 指纹是**只由经历决定**的（不是"活得久"刷出来的）
    ② 同一颗种子放进**不同的世界** → 长出**不同的个体**   ← 这一条最要紧
    ③ 长大之后，它的结论**还追不追溯得到经历**（孤儿理由）

★★ 判据 ② 是"经历不可搬"的**正向**证据。
   旧架构只证明了反面（复制账本会变孤儿）；这一台证明正面：
   **天性相同、经历不同 → 个体不同。**

用法：

    python run/identity.py
    python run/identity.py --ticks 80000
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

from being import Being                                  # noqa: E402
from core.bus import Bus                                 # noqa: E402
from core.clock import Clock                             # noqa: E402
from core.journal import Journal                         # noqa: E402
from core.rand import Rand                               # noqa: E402
from observe.identity import GRID, distance, fingerprint, orphan_reasons   # noqa: E402
from world import Environment, Factory                   # noqa: E402
from world.lexicon import Lexicon                        # noqa: E402

PHASE_CYCLE = ("abundant", "barren", "stock_only")
WEATHER_CYCLE = ("calm", "danger", "bounty", "stranger")
DEFAULT_TICKS = 40_000
WORD_LEN = 400
NEW_WORD_RATE = 0.35


def live(seed: int = 42, ticks: int = DEFAULT_TICKS, phase_len: int = 1500,
         weather_len: int = 400, spawn_every: int = 2000, digest_on: bool = True):
    rng = Rand(seed)
    lex = Lexicon(rng.child("lexicon"))
    env = Environment(phase=PHASE_CYCLE[0], rng=rng.child("env"), lexicon=lex)
    factory = Factory(rng=rng.child("factory"), ambient_every=25)
    journal = Journal()
    bus = Bus(journal)
    being = Being("个体", env=env, rng=rng.child("being"), journal=journal,
                  reflex_on=True, digest_on=digest_on)
    clock = Clock(slow_every=10)
    word_rng = rng.child("words")
    seen: set[str] = set()

    inbox: list = []
    bus.subscribe("world.event", lambda _topic, msg: inbox.append(msg))

    prev = None
    for _ in range(ticks):
        tk = clock.tick()
        t = tk.t
        want_p = PHASE_CYCLE[(t // phase_len) % len(PHASE_CYCLE)]
        if want_p != env.phase:
            env.shift_to(want_p)
        want_w = WEATHER_CYCLE[(t // weather_len) % len(WEATHER_CYCLE)]
        if want_w != env.weather:
            env.shift_weather(want_w)
        if spawn_every and t > 0 and t % spawn_every == 0:
            lex.spawn_char()
        if t % WORD_LEN == 0:
            if word_rng.random() < NEW_WORD_RATE or not seen:
                w = lex.new_word(seen)
                seen.add(w)
            else:
                w = word_rng.choice(sorted(seen))
            env.shift_word(w)

        inbox.clear()
        events, prev = factory.poll(env, t, prev)
        for ev in events:
            bus.publish("world.event", ev)
        env.step()
        being.tick(inbox, t, slow=tk.slow)
    return being


def hr(n: int = 96) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=DEFAULT_TICKS)
    args = ap.parse_args()

    hr()
    print(f"  S9 个体指纹 / 孤儿理由 —— 每个个体活 {args.ticks:,} 拍")
    hr()

    # 四具身体：两具"天性、经历全同"，一具"天性不同"，一具"天性同、经历不同"
    cases = {
        "甲 天性同·经历同": dict(seed=args.seed, phase_len=1500),
        "乙 天性同·经历同": dict(seed=args.seed, phase_len=1500),
        "丙 天性不同":      dict(seed=args.seed + 1, phase_len=1500),
        "丁 ★天性同·经历不同": dict(seed=args.seed, phase_len=700),
    }
    ings = {name: live(ticks=args.ticks, **kw) for name, kw in cases.items()}

    fps = {name: fingerprint(b) for name, b in ings.items()}

    head("七格指纹（每一格都只由经历决定）")
    print(f"  {'个体':<22}" + "".join(f"{g:>10}" for g in GRID))
    for name, fp in fps.items():
        print(f"  {name:<22}" + "".join(f"{len(fp[g]):>10}" for g in GRID))

    head("★ 两两距离（0 = 一样，1 = 毫不相干）")
    names = list(cases)
    print(f"  {'':<24}" + "".join(f"{n.split()[0]:>14}" for n in names))
    mat = {}
    for a in names:
        row = []
        for b in names:
            mat[(a, b)] = distance(fps[a], fps[b])
            row.append(f"{mat[(a, b)]:>14.4f}")
        print(f"  {a:<24}" + "".join(row))

    head("★ 它长出来的结论，还追不追溯得到经历（孤儿理由）")
    for name, b in ings.items():
        orp = orphan_reasons(b)
        print(f"  {name:<22} 见过的事 {orp['ever_seen']:>5}"
              f"　（活跃 {orp['live']} / 归档 {orp['archived']} / 消化掉 {orp['dug']}）"
              f"　**溶解的孤儿 {len(orp['dissolved'])}**　无据的孤儿 {len(orp['unfounded'])}")

    head(f"验收判据（seed={args.seed}）")
    d_same = distance(fps["甲 天性同·经历同"], fps["乙 天性同·经历同"])
    d_seed = distance(fps["甲 天性同·经历同"], fps["丙 天性不同"])
    d_world = distance(fps["甲 天性同·经历同"], fps["丁 ★天性同·经历不同"])

    # 空对空不计：两具身体各有**不同**的一格有内容 → 应当毫不相干（=1），
    # 若"空对空"被算成"完全像"，距离会小得多。
    aa = {g: set() for g in GRID}
    bb = {g: set() for g in GRID}
    aa["rules"] = {"x"}
    bb["words"] = {"y"}
    d_blank = distance(aa, bb)

    orp_a = orphan_reasons(ings["甲 天性同·经历同"])
    orp_all = [orphan_reasons(b) for b in ings.values()]

    i1 = all(sum(len(fp[g]) for g in GRID) > 0 for fp in fps.values())
    i2 = d_same == 0.0
    i3 = d_seed > 0.05
    i4 = d_world > 0.05
    i5 = all(0.0 <= v <= 1.0 for v in mat.values()) and \
        all(abs(mat[(a, b)] - mat[(b, a)]) < 1e-12 for a in names for b in names)
    i6 = all(o["unfounded"] == [] for o in orp_all)
    i7 = abs(d_blank - 1.0) < 1e-12
    checks = [
        ("I1 指纹算得出来（七格里确实有内容）",
         i1, f"{[sum(len(fps[n][g]) for g in GRID) for n in names]}"),
        ("I2 天性同、经历同 → 距离 **0.0**（可复现，不是随机数）",
         i2, f"{d_same:.6f}"),
        ("I3 天性不同 → 距离 > 0.05（熵源真的在起作用）",
         i3, f"{d_seed:.4f}"),
        ("I4 ★★ 天性**相同**、**经历不同** → 距离 > 0.05（经历塑造个体）",
         i4, f"{d_world:.4f}　← 只是把世界的周期从 1500 改成 700"),
        ("I5 距离是对称的、落在 [0,1]",
         i5, "对称 ✓"),
        ("I6 ★ 孤儿理由：**没有无据的孤儿**（架构不允许「没经历过的结论」）；"
         "溶解的孤儿是合法的（消化造成的）",
         i6, f"无据 {sum(len(o['unfounded']) for o in orp_all)} / "
             f"溶解 {sum(len(o['dissolved']) for o in orp_all)}"
             f"（跑得短、消化还没触发时溶解为 0，也算对）"),
        ("I7 空对空不计（各有一格不同的两具身体 → 距离 1.0）",
         i7, f"{d_blank:.4f}"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    print()
    print(f"  甲身上溶解的孤儿（前 6 条，'理由还在、原件被消化了'）：")
    for state, action in orp_a["dissolved"][:6]:
        print(f"     [state={state[:40]}…] action={action}")

    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
