# -*- coding: utf-8 -*-
"""S12 情境层级验收台 —— 让经验能「在见过的近亲里找路」。

S11 整合时暴露的真张力：

    情境一复合（档位 × 天气 × 词 × 它自己现在的样子），单个情境见过几拍？
    样本稀到**凝不出规则**：127 种情境里 106 种够到门槛，可凝固只有 45 条。

可它**不是没经验** —— 经验在更粗的那一层里躺着：

    rich+calm+兽果#full     ← 最细：这个情境本身
    rich+calm+兽果          ← 去掉「它自己现在的样子」
    rich+calm               ← 去掉词
    rich                    ← 去掉天气
    always                  ← 跨所有情境

★★ 三条边界（都是旧架构用血换的）：

    只许**细→粗**（反着走 = 拿粗证据冒充细证据）
    粗的要**打折**（混装证据，不能和实证一样硬）
    粗层**现算不存镜像**（`always` 层是 record 时同时写的，不额外维护）

用法：

    python run/hierarchy.py
    python run/hierarchy.py --ticks 40000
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
from ledger import ALWAYS, Experience                    # noqa: E402
from ledger.experience import ladder                     # noqa: E402
from world import Environment, Factory                   # noqa: E402
from world.actions import ACTIONS                        # noqa: E402
from world.lexicon import Lexicon, new_word              # noqa: E402

PHASE_CYCLE = ("abundant", "barren", "stock_only")
WEATHER_CYCLE = ("calm", "danger", "bounty", "stranger")
DEFAULT_TICKS = 6_000        # 台子内部要跑 10 次 live（甲乙 × 4 seed + 复现），所以短一点
PHASE_LEN, WEATHER_LEN, WORD_LEN, SPAWN_EVERY = 1500, 400, 400, 2000


def live(seed: int = 42, ticks: int = DEFAULT_TICKS,
         min_samples: int = 8, coarse_decay: float = 0.85,
         spawn: bool = True, voice: bool = True, organs: bool = False):
    rng = Rand(seed)
    lex = Lexicon(rng.child("lexicon")) if spawn else None
    env = Environment(phase=PHASE_CYCLE[0], rng=rng.child("env"), lexicon=lex)
    factory = Factory(rng=rng.child("factory"), ambient_every=25)
    journal = Journal()
    bus = Bus(journal)
    being = Being("个体", env=env, rng=rng.child("being"), journal=journal,
                  reflex_on=True, voiced=voice,
                  min_samples=min_samples, coarse_decay=coarse_decay)
    clock = Clock(slow_every=10)
    word_rng = rng.child("words")
    seen: set[str] = set()

    inbox: list = []
    bus.subscribe("world.event", lambda _topic, msg: inbox.append(msg))

    first_rule = None
    prev = None
    for i in range(ticks):
        tk = clock.tick()
        t = tk.t
        want_p = PHASE_CYCLE[(t // PHASE_LEN) % len(PHASE_CYCLE)]
        if want_p != env.phase:
            env.shift_to(want_p)
        want_w = WEATHER_CYCLE[(t // WEATHER_LEN) % len(WEATHER_CYCLE)]
        if want_w != env.weather:
            env.shift_weather(want_w)
        if lex is not None and t > 0 and t % SPAWN_EVERY == 0:
            lex.spawn_char()
        if t % WORD_LEN == 0:
            fresh = (word_rng.random() < 0.35) or not seen
            if lex is not None:
                w = lex.new_word(seen) if fresh else word_rng.choice(sorted(seen))
            else:
                w = new_word(word_rng, seen) if fresh else word_rng.choice(sorted(seen))
            seen.add(w)
            env.shift_word(w)

        inbox.clear()
        events, prev = factory.poll(env, t, prev)
        for ev in events:
            bus.publish("world.event", ev)
        env.step()
        being.tick(inbox, t, slow=tk.slow)
        if first_rule is None and being.reflex.count > 0:
            first_rule = t
    return env, being, first_rule


def hr(n: int = 96) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def thin_states(being) -> tuple[int, int]:
    """(全部情境数, 其中最细那一层样本不够的个数)"""
    keys = being.experience.live_keys()
    states = [s for (s, a) in keys if s != ALWAYS and a in ACTIONS]
    all_states = set(states)
    thin = 0
    for s in all_states:
        if any((being.experience._live.get((s, a), {}).get("n", 0) or 0) < 8 for a in ACTIONS):
            thin += 1
    return len(all_states), thin


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=DEFAULT_TICKS)
    args = ap.parse_args()

    hr()
    print(f"  S12 情境层级 —— 每个个体活 {args.ticks:,} 拍")
    hr()

    # 甲：有层级（细层要 8 次样本才直接用，不够就退到粗的）
    # 乙：**没有层级**（细层 1 次就用 —— 等于“不退”）
    arms = {
        "甲 有层级": dict(min_samples=8, coarse_decay=0.85),
        "乙 没有层级": dict(min_samples=1, coarse_decay=0.85),
    }
    res = {}
    for name, kw in arms.items():
        res[name] = live(seed=args.seed, ticks=args.ticks, **kw)

    head("阶梯长什么样（细 → 粗，最后一级是 always）")
    lad = ladder("rich+calm+兽果#full")
    for i, k in enumerate(lad):
        print(f"    {'  ' * i}{i}. {k}")
    print("  ★ 只许细→粗；每个细层要够 8 次样本才配“直接用”，不够就往下退")

    head("两臂读数")
    print(f"  {'臂':<14}{'见过情境':>10}{'细层样本不够的':>16}{'凝固过':>10}"
          f"{'直出占比':>12}{'首次凝固于':>12}{'想过':>10}{'疼':>10}")
    for name, (env, being, first) in res.items():
        total, thin = thin_states(being)
        print(f"  {name:<14}{total:>10}{thin:>16}{being.reflex.built:>10}"
              f"{being.fast_hits / max(1, being.units):>12.3f}"
              f"{(first if first is not None else -1):>12}"
              f"{being.soft_decisions:>10}{being.pain.total:>10.1f}")

    head("层级在干活的样子（借来的经验被打了折）")
    env_a, being_a, _f = res["甲 有层级"]
    demo = Experience(min_samples=8, coarse_decay=0.85)
    for _ in range(2):
        demo.record("rich+calm+兽果#full", "grab", 5.0)      # 细层只有 2 次
    for _ in range(20):
        demo.record("rich+calm", "grab", 5.0)                # 粗层样本够
    v = demo.view("rich+calm+兽果#full", "grab")
    raw = demo._live[("rich+calm", "grab")]
    raw_mean = raw["net"] / raw["n"]
    print(f"    细层（rich+calm+兽果#full）只有 2 次样本 → 不够直接用")
    print(f"    退到粗层（rich+calm）：原始均益 {raw_mean:+.3f} × 0.85 × 0.85 "
          f"（退了两级）→ 它看到的是 **{v[0]:+.3f}**")
    print(f"    ★ 打折让“混装证据”不能和“实证”一样硬")

    head(f"验收判据（seed={args.seed}）")
    env_a, being_a, first_a = res["甲 有层级"]
    env_b, being_b, first_b = res["乙 没有层级"]
    total_a, thin_a = thin_states(being_a)

    # H2：阶梯只许细→粗（四级明写，最后收在 always）
    h2 = (lad[0] == "rich+calm+兽果#full" and lad[1] == "rich+calm+兽果"
          and lad[2] == "rich+calm" and lad[3] == "rich" and lad[4] == ALWAYS)
    # H3：粗的要打折
    h3 = 0.0 < demo.coarse_decay < 1.0 and v is not None and abs(v[0]) < abs(raw_mean)
    h1 = thin_a > 0 and v is not None and v[2] != "rich+calm+兽果#full"
    # H4/H6：用**结果**比，不用 reflex.built ——
    #   那个数是“累计重建次数”（归并让证据反复变，同一情境反复重建 48 次），
    #   两臂都是 48，比不出东西。
    rate_a = being_a.fast_hits / max(1, being_a.units)
    rate_b = being_b.fast_hits / max(1, being_b.units)

    # ★ 单 seed 噪声大（凝固只能发生在慢拍上，粒度就是 10 拍），取**多数 seed**
    wins_rate = wins_think = wins_pain = 0
    samples = []
    for s in (args.seed, args.seed + 1, args.seed + 2, args.seed + 3):
        _ea, ba, _fa = live(seed=s, ticks=args.ticks, **arms["甲 有层级"])
        _eb, bb, _fb = live(seed=s, ticks=args.ticks, **arms["乙 没有层级"])
        ra = ba.fast_hits / max(1, ba.units)
        rb = bb.fast_hits / max(1, bb.units)
        wins_rate += int(ra > rb)
        wins_think += int(ba.soft_decisions < bb.soft_decisions)
        wins_pain += int(ba.pain.total > bb.pain.total)
        samples.append((s, ra, rb, ba.soft_decisions, bb.soft_decisions,
                        ba.pain.total, bb.pain.total))

    h4 = wins_rate >= 3
    h5 = wins_think >= 3
    # H6 同 seed 复现，单独算
    _e9, b9, _f9 = live(seed=args.seed, ticks=2000, **arms["甲 有层级"])
    _ea2, b10, _fa2 = live(seed=args.seed, ticks=2000, **arms["甲 有层级"])
    h6 = b9.pain.total == b10.pain.total

    checks = [
        ("H1 回退真的在发生（有情境的细层样本不够，只能借粗的）",
         h1, f"{thin_a} / {total_a} 种情境细层样本不够"),
        ("H2 阶梯**只许细→粗**（四级明写，以 always 收尾）",
         h2, " → ".join(lad)),
        ("H3 粗的要**打折**（借来的不能和实证一样硬）",
         h3, f"原始 {raw_mean:+.3f} → 借来 {v[0]:+.3f}"),
        ("H4 ★★ **快路径真的用上了**（4 个 seed 里多数胜）",
         h4, f"直出占比胜 {wins_rate}/4（本 seed：{rate_a:.3f} vs {rate_b:.3f}）"),
        ("H5 ★ **借到经验就不必瞎试**（4 个 seed 里多数胜）",
         h5, f"想过更少的 seed {wins_think}/4"
             f"（本 seed：{being_a.soft_decisions} vs {being_b.soft_decisions}）"),
        ("H6 同 seed 逐字复现", h6, "两次跑的累计疼一致"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")

    head("★ 成本也要如实记：更快凝固 = 更早停止探索")
    print(f"  {'seed':>6}{'甲直出':>9}{'乙直出':>9}{'甲想过':>10}{'乙想过':>10}"
          f"{'甲疼':>11}{'乙疼':>11}")
    for s, ra, rb, ta, tb, ppa, ppb in samples:
        print(f"  {s:>6}{ra:>9.3f}{rb:>9.3f}{ta:>10}{tb:>10}{ppa:>11.0f}{ppb:>11.0f}")
    print(f"\n  疼更高的 seed：{wins_pain}/4 —— **早凝的规则可能是错的，早锁死就要多疼**。")
    print("  这就是快路径的代价：**学得快 ≠ 学得对**。")

    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
