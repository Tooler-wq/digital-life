# -*- coding: utf-8 -*-
"""长跑 —— 环境反复翻转 + 天气不断更换，量出「账本的尺度」「每拍的代价」
以及一件更要紧的事：**它到底学没学到东西**。

总纲 §7.1：**个体是消化器，不是存储罐。**
总纲 §5：**不能空活** —— 进化的单位是「真实经历的后果」。

上一次侦察（S3 之后，只有 rich/lean 两种情境）暴露了问题：
    10 万拍里它只「想过」32 次 —— 1500 拍就学完了，剩下 98.5% 的命是空转。
所以这一次把**天气**接进来：世界自己涌现新的刺激（`world/weather.py`），
每种天气**明码改收益**，于是情境空间从 2 种变成 2×4 种，它这才有事可学。

用法：

    python run/longrun.py                     # 10 万拍
    python run/longrun.py --ticks 300000
    python run/longrun.py --weather-len 0     # 关掉天气（回到 2 情境，做对照）
    python run/longrun.py --no-reflex
"""

from __future__ import annotations

import argparse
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

from being import Being                                  # noqa: E402
from core.bus import Bus                                 # noqa: E402
from core.clock import Clock                             # noqa: E402
from core.journal import Journal                         # noqa: E402
from core.rand import Rand                               # noqa: E402
from world import Environment, Factory                   # noqa: E402
from world.actions import ACTIONS                        # noqa: E402
from world.weather import WEATHERS, best_actions         # noqa: E402

PHASE_CYCLE = ("abundant", "barren", "stock_only")
WEATHER_CYCLE = ("calm", "danger", "bounty", "stranger")
DEFAULT_TICKS = 100_000
DEFAULT_PHASE_LEN = 1500
DEFAULT_WEATHER_LEN = 400


def live(seed: int = 42, ticks: int = DEFAULT_TICKS, phase_len: int = DEFAULT_PHASE_LEN,
         weather_len: int = DEFAULT_WEATHER_LEN, sample_every: int = 5_000,
         reflex_on: bool = True):
    rng = Rand(seed)
    env = Environment(phase=PHASE_CYCLE[0], rng=rng.child("env"))
    factory = Factory(rng=rng.child("factory"), ambient_every=25)
    journal = Journal()
    bus = Bus(journal)
    being = Being("个体", env=env, rng=rng.child("being"), journal=journal,
                  reflex_on=reflex_on)
    clock = Clock(slow_every=10)

    inbox: list = []
    bus.subscribe("world.event", lambda _topic, msg: inbox.append(msg))

    samples, per_state = [], {}
    kinds = Counter()
    prev = None
    seg_start = time.perf_counter()
    for i in range(ticks):
        tk = clock.tick()
        t = tk.t
        want_p = PHASE_CYCLE[(t // phase_len) % len(PHASE_CYCLE)]
        if want_p != env.phase:
            env.shift_to(want_p)
        if weather_len > 0:
            want_w = WEATHER_CYCLE[(t // weather_len) % len(WEATHER_CYCLE)]
            if want_w != env.weather:
                env.shift_weather(want_w)

        inbox.clear()
        events, prev = factory.poll(env, t, prev)
        for ev in events:
            kinds[ev.kind] += 1
            bus.publish("world.event", ev)
        env.step()
        rec = being.tick(inbox, t, slow=tk.slow)

        if t >= ticks // 2:                     # 只看后半程：它最终选对了没
            per_state.setdefault(rec["state"], Counter())[rec["action"]] += 1

        if (i + 1) % sample_every == 0:
            now = time.perf_counter()
            samples.append({
                "t": t + 1, "journal": len(journal),
                "exp_live": being.experience.live_count,
                "exp_arch": being.experience.archived_count,
                "meta": being.meta.count, "meta_retired": len(being.meta.retired),
                "reflex": being.reflex.count, "built": being.reflex.built,
                "ext": being.reflex.extinguished, "thought": being.soft_decisions,
                "punches": being.punches,
                "us_per_tick": (now - seg_start) / sample_every * 1e6,
            })
            seg_start = now
    return env, being, journal, samples, per_state, kinds


def payload_bytes(obj) -> int:
    return len(json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"))


def hr(n: int = 100) -> None:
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
    ap.add_argument("--phase-len", type=int, default=DEFAULT_PHASE_LEN)
    ap.add_argument("--weather-len", type=int, default=DEFAULT_WEATHER_LEN)
    ap.add_argument("--sample-every", type=int, default=5_000)
    ap.add_argument("--no-reflex", action="store_true")
    args = ap.parse_args()

    t0 = time.perf_counter()
    env, being, journal, samples, per_state, kinds = live(
        seed=args.seed, ticks=args.ticks, phase_len=args.phase_len,
        weather_len=args.weather_len, sample_every=args.sample_every,
        reflex_on=not args.no_reflex)
    wall = time.perf_counter() - t0

    hr()
    print(f"  长跑 —— {args.ticks:,} 拍　　相位周期 {args.phase_len}　天气周期 "
          f"{args.weather_len or '关'}　　反射{'开' if not args.no_reflex else '关'}")
    print(f"  实际耗时 {wall:.2f}s（平均 {wall / args.ticks * 1e6:.1f} µs/拍）")
    print(f"  世界自己涌现的事件：{dict(kinds)}")
    print(f"  相位迁移 {env.shifts} 次　天气变化 {env.weather_shifts} 次")
    hr()

    cols = ("t", "journal", "exp_live", "exp_arch", "meta", "meta_retired",
            "reflex", "built", "ext", "thought", "punches", "us_per_tick")
    print("  " + "".join(f"{c:>12}" for c in cols))
    for s in samples:
        print("  " + "".join(f"{s[c]:>12}" if c != "us_per_tick" else f"{s[c]:>12.2f}"
                             for c in cols))

    head("★ 每种情境它选对了吗（后半程的选择分布 vs 法则真最优）")
    print(f"  {'情境':<18}{'法则最优':>12}{'它选的':>10}{'选择分布':>34}{'对否':>6}")
    hit = 0
    for st in sorted(per_state):
        env_state, weather = st.split("+", 1)
        best = best_actions(weather, env_state)
        counts = per_state[st]
        total = sum(counts.values())
        top = counts.most_common(1)[0][0]
        dist = "  ".join(f"{a}={n / total:.2f}" for a, n in counts.most_common())
        ok = top in best
        hit += int(ok)
        print(f"  {st:<18}{'/'.join(sorted(best)):>12}{top:>10}{dist:>34}{'✓' if ok else '✗':>6}")
    print(f"\n  命中 {hit} / {len(per_state)} 个情境（并列最优算命中）")

    head("长出来的东西（可读的结论）")
    for action, c in being.meta.snapshot().items():
        per = "  ".join(f"{k}={v:+.1f}" for k, v in sorted(c["per_state"].items()))
        print(f"  {action}：{per}")
        print(f"       → 在 {'/'.join(c['good']) or '—'} 上划算；在 {'/'.join(c['bad']) or '—'} 上是坑")
    if not being.meta.count:
        print("  （没有元经验）")

    head("尺度与代价")
    half = samples[len(samples) // 2:]
    print(f"  {'容器':<16}{'增长/千拍':>12}{'判读':>10}   说明")
    growth = {}
    for key, note in (("journal", "观测者的底片（不属于个体）"),
                      ("exp_live", "活跃个案"), ("exp_arch", "归档个案"),
                      ("meta", "元经验"), ("reflex", "反射"),
                      ("thought", "「想过」次数")):
        if len(half) < 2:
            continue
        first, last = half[0], half[-1]
        span = max(1, last["t"] - first["t"])
        per_k = (last[key] - first[key]) / span * 1000
        growth[key] = per_k
        print(f"  {key:<16}{per_k:>12.3f}{'有界' if abs(per_k) < 0.05 else '在涨':>10}   {note}")
    print()
    print(f"  experience 快照 {payload_bytes(being.experience.snapshot()):>9,} B　"
          f"meta 快照 {payload_bytes(being.meta.snapshot()):>8,} B　"
          f"journal {len(journal):>8,} 行 / {payload_bytes(journal.dump()):>12,} B")
    print(f"  快慢路径：直出 {being.fast_hits:,} 拍 / 想过 {being.soft_decisions:,} 拍")
    print(f"  终局：驱力 {being.drive.snapshot()}　疼 {being.pain.snapshot()}")

    # ---------------- 验收 ----------------
    head(f"验收判据（seed={args.seed}）")
    first_seg = samples[0]["us_per_tick"] if samples else 0.0
    last_seg = samples[-1]["us_per_tick"] if samples else 0.0
    w1 = env.weather_shifts > 0 and kinds.get("weather", 0) > 0
    w2 = len(per_state) >= 6
    w3 = being.meta.count >= 2
    ceiling = len(WEATHERS) * 2 * len(ACTIONS) + 4      # 情境数×动作数（+余量：无条件键）
    w4 = being.experience.live_count <= ceiling
    w5 = last_seg < max(1.0, first_seg) * 2.0
    w6 = hit == len(per_state) and len(per_state) >= 6
    checks = [
        ("W1 天气接进来了（世界自己涌现新刺激）",
         w1, f"天气变化 {env.weather_shifts} 次，weather 事件 {kinds.get('weather', 0)} 条"),
        ("W2 情境空间真的变多了（它见过的情境 ≥ 6 种）",
         w2, f"见过 {len(per_state)} 种情境（S3 只有 2 种）"),
        ("W3 它学出了多条元经验（≥ 2 条）",
         w3, f"{being.meta.count} 条"),
        ("W4 账本仍在结构上界之内（活跃个案 ≤ 情境×动作+余量）",
         w4, f"{being.experience.live_count} 键 ≤ 上界 {ceiling}"+
             (f"（后半程 {growth.get('exp_live', 0):.3f} 键/千拍）" if "exp_live" in growth else "")),
        ("W5 吞吐不退化", w5, f"{first_seg:.1f} → {last_seg:.1f} µs/拍"),
        ("W6 ★ 多种情境下都选对（后半程每个情境的主选动作 = 法则真最优）",
         w6, f"命中 {hit} / {len(per_state)}"),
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
