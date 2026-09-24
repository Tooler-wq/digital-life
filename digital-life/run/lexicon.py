# -*- coding: utf-8 -*-
"""S7 词根涌现验收台 —— 让**字自己也会涌现**，空间才真正不封顶。

前两版的处境：

    S4：8 个情境（固定）→ 约 3 万拍学完 → 「想过」后半程增量 **0.00 / 千拍**
    S5：2211 个词（固定上界）→ 想过 **+127 / 千拍**，但**上界还在**，学完是迟早

这一版把最后一道上界拆掉：**新的"字"本身会被造出来**。
字池一涨，词空间（C(n,2)）跟着涨；**字池不封顶，词空间就不封顶。**

用法：

    python run/lexicon.py
    python run/lexicon.py --ticks 300000 --spawn-every 1000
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
from world.lexicon import BASE_CHARS, Lexicon            # noqa: E402
from world.weather import best_actions                   # noqa: E402

PHASE_CYCLE = ("abundant", "barren", "stock_only")
WEATHER_CYCLE = ("calm", "danger", "bounty", "stranger")
DEFAULT_TICKS = 100_000
PHASE_LEN = 1500
WEATHER_LEN = 400
WORD_LEN = 400
SPAWN_EVERY = 2000          # 每 2000 拍生一个**新字**
NEW_WORD_RATE = 0.35
MIN_VISITS = 100


def live(seed: int = 42, ticks: int = DEFAULT_TICKS, spawn_every: int = SPAWN_EVERY,
         sample_every: int = 10_000):
    rng = Rand(seed)
    lex = Lexicon(rng.child("lexicon"))
    env = Environment(phase=PHASE_CYCLE[0], rng=rng.child("env"), lexicon=lex)
    factory = Factory(rng=rng.child("factory"), ambient_every=25)
    journal = Journal()
    bus = Bus(journal)
    being = Being("个体", env=env, rng=rng.child("being"), journal=journal, reflex_on=True)
    clock = Clock(slow_every=10)
    word_rng = rng.child("words")
    seen: set[str] = set()

    inbox: list = []
    bus.subscribe("world.event", lambda _topic, msg: inbox.append(msg))

    samples, per_state = [], {}
    prev = None
    seg_start = time.perf_counter()
    for i in range(ticks):
        tk = clock.tick()
        t = tk.t
        want_p = PHASE_CYCLE[(t // PHASE_LEN) % len(PHASE_CYCLE)]
        if want_p != env.phase:
            env.shift_to(want_p)
        want_w = WEATHER_CYCLE[(t // WEATHER_LEN) % len(WEATHER_CYCLE)]
        if want_w != env.weather:
            env.shift_weather(want_w)
        if spawn_every and t > 0 and t % spawn_every == 0:
            lex.spawn_char()                    # ★ 世界又生出一个新字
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
        rec = being.tick(inbox, t, slow=tk.slow)

        if t >= ticks // 2:
            per_state.setdefault(rec["state"], Counter())[rec["action"]] += 1

        if (i + 1) % sample_every == 0:
            now = time.perf_counter()
            samples.append({
                "t": t + 1, "chars": lex.n_chars, "words_space": lex.n_words,
                "seen_words": len(seen), "exp_live": being.experience.live_count,
                "meta": being.meta.count, "reflex": being.reflex.count,
                "thought": being.soft_decisions, "journal": len(journal),
                "us_per_tick": (now - seg_start) / sample_every * 1e6,
            })
            seg_start = now
    return env, being, lex, journal, samples, per_state, seen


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
    ap.add_argument("--spawn-every", type=int, default=SPAWN_EVERY)
    ap.add_argument("--sample-every", type=int, default=10_000)
    args = ap.parse_args()

    t0 = time.perf_counter()
    env, being, lex, journal, samples, per_state, seen = live(
        seed=args.seed, ticks=args.ticks, spawn_every=args.spawn_every,
        sample_every=args.sample_every)
    wall = time.perf_counter() - t0

    hr()
    print(f"  S7 词根涌现 —— {args.ticks:,} 拍，每 {args.spawn_every} 拍生一个字")
    print(f"  耗时 {wall:.2f}s（{wall / args.ticks * 1e6:.1f} µs/拍）　"
          f"字池 {len(BASE_CHARS)} → **{lex.n_chars}**　词空间 {lex.n_words:,}")
    hr()

    cols = ("t", "chars", "words_space", "seen_words", "exp_live", "meta",
            "reflex", "thought", "us_per_tick")
    print("  " + "".join(f"{c:>13}" for c in cols))
    for s in samples:
        print("  " + "".join(f"{s[c]:>13}" if c != "us_per_tick" else f"{s[c]:>13.2f}"
                             for c in cols))

    head("★ 空间它自己长了多少")
    print(f"  字池：{len(BASE_CHARS)} → {lex.n_chars}（涌现 {len(lex.spawned)} 个新字）")
    print(f"  新字长这样（前 6 个）：{'  '.join(lex.spawned[:6])}")
    print(f"  → 名字由两个字拼成、脾气是两者之和 —— 所以新东西的后果**有迹可循**")
    print(f"  词空间：C({len(BASE_CHARS)},2)={len(BASE_CHARS) * (len(BASE_CHARS) - 1) // 2} "
          f"→ C({lex.n_chars},2)+{lex.n_chars} = **{lex.n_words:,}**")

    half = samples[len(samples) // 2:]
    growth = {}
    if len(half) >= 2:
        first, last = half[0], half[-1]
        span = max(1, last["t"] - first["t"])
        for key in ("chars", "words_space", "exp_live", "meta", "thought"):
            growth[key] = (last[key] - first[key]) / span * 1000
    print(f"\n  后半程每千拍：新字 {growth.get('chars', 0):+.3f}　"
          f"词空间 {growth.get('words_space', 0):+.1f}　"
          f"**「想过」{growth.get('thought', 0):+.2f}**　"
          f"账本键 {growth.get('exp_live', 0):+.2f}")
    print(f"  （S5 的「想过」是 +127/千拍但**空间有上界**；S4 是 0.00）")

    head("见过的情境里它选得对吗（后半程，只看看过 ≥ %d 拍的情境）" % MIN_VISITS)
    hit, judged = 0, 0
    for st in sorted(per_state, key=lambda k: -sum(per_state[k].values())):
        counts = per_state[st]
        if sum(counts.values()) < MIN_VISITS:
            continue
        parts = st.split("+")
        env_state, weather = parts[0], parts[1]
        word = parts[2] if len(parts) > 2 else ""
        best = best_actions(weather, env_state, word, lex)
        top = counts.most_common(1)[0][0]
        judged += 1
        hit += int(top in best)
    print(f"  判过 {judged} 个情境，命中 {hit} 个（{hit / max(1, judged) * 100:.0f}%）"
          f"　见过的词 {len(seen)} 个")

    head("尺度与代价")
    print(f"  journal {len(journal):,} 行　归档个案 {being.experience.archived_count:,}"
          f"　元经验 {being.meta.count} 条　反射 {being.reflex.count} 条")
    print(f"  快慢路径：直出 {being.fast_hits:,} / 想过 {being.soft_decisions:,} 拍"
          f"　疼 {being.pain.total:.1f}")

    head(f"验收判据（seed={args.seed}）")
    first_seg = samples[0]["us_per_tick"] if samples else 0.0
    last_seg = samples[-1]["us_per_tick"] if samples else 0.0
    ceiling = len(per_state) * len(ACTIONS) + 4
    l1 = lex.n_chars > len(BASE_CHARS)
    l2 = lex.n_words > len(BASE_CHARS) * (len(BASE_CHARS) - 1) // 2
    l3 = growth.get("thought", 0.0) > 1.0
    l4 = growth.get("chars", 0.0) > 0.0            # 后半程**还在**冒新字
    l5 = being.experience.live_count <= ceiling
    l6 = judged >= 20 and hit / max(1, judged) >= 0.60
    l7 = last_seg < max(1.0, first_seg) * 3.0
    checks = [
        ("L1 字自己会涌现（字池长大了）",
         l1, f"{len(BASE_CHARS)} → {lex.n_chars}"),
        ("L2 词空间随之长大（不是固定上界）",
         l2, f"{lex.n_words:,} 个词"),
        ("L3 ★★ 它永远有事可学（「想过」后半程仍在增长）",
         l3, f"{growth.get('thought', 0):+.2f} 次/千拍"),
        ("L4 ★ 后半程**还在**冒新字（空间不封顶）",
         l4, f"{growth.get('chars', 0):+.3f} 字/千拍"),
        ("L5 账本仍在结构上界之内",
         l5, f"{being.experience.live_count} ≤ {ceiling}（情境 {len(per_state)}）"),
        ("L6 它仍然学得会（见过的情境里大部分选对，≥60%）",
         l6, f"命中 {hit} / {judged}"),
        ("L7 吞吐不退化", l7, f"{first_seg:.1f} → {last_seg:.1f} µs/拍"),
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
