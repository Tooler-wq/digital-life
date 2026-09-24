# -*- coding: utf-8 -*-
"""长跑 —— 环境反复翻转 + 天气更换 + **世界不断生出新词**。

三件事一起量：

    尺度     账本多大、日志多大
    代价     每拍多少微秒、有没有退化
    学没学到 每个情境它选对了没；以及**它还有没有东西可学**

前两次长跑量出来的结论（都写进了这里）：
    S3 之后：10 万拍只「想过」32 次 —— 1500 拍学完，98.5% 空转（情境只有 2 种）
    S4 之后：想过 718 次，但**后半程增长 0.000/千拍** —— 学完又静下来了
             （8 种情境 × 3 动作 = 24 个知识点，有限空间必然被学完）

所以这一次把**词**接进来（`world/lexicon.py`）：词由词根**组合**而生，
组合数比词根数大一整个量级 —— 新格子是规则自己拼出来的，不是我们列出来的。

用法：

    python run/longrun.py                      # 10 万拍
    python run/longrun.py --word-len 0         # 关掉词
    python run/longrun.py --weather-len 0      # 关掉天气
    python run/longrun.py --ticks 300000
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
from world.lexicon import WORDS_TOTAL, new_word          # noqa: E402
from world.weather import WEATHERS, best_actions, net_at    # noqa: E402

PHASE_CYCLE = ("abundant", "barren", "stock_only")
WEATHER_CYCLE = ("calm", "danger", "bounty", "stranger")
DEFAULT_TICKS = 100_000
DEFAULT_PHASE_LEN = 1500
DEFAULT_WEATHER_LEN = 400
DEFAULT_WORD_LEN = 400
NEW_WORD_RATE = 0.35
MIN_VISITS = 100          # 一个情境要被看过这么多拍，才拿它算"选对没"


def live(seed: int = 42, ticks: int = DEFAULT_TICKS, phase_len: int = DEFAULT_PHASE_LEN,
         weather_len: int = DEFAULT_WEATHER_LEN, word_len: int = DEFAULT_WORD_LEN,
         sample_every: int = 5_000, reflex_on: bool = True):
    rng = Rand(seed)
    env = Environment(phase=PHASE_CYCLE[0], rng=rng.child("env"))
    factory = Factory(rng=rng.child("factory"), ambient_every=25)
    journal = Journal()
    bus = Bus(journal)
    being = Being("个体", env=env, rng=rng.child("being"), journal=journal,
                  reflex_on=reflex_on)
    clock = Clock(slow_every=10)
    word_rng = rng.child("words")
    seen: set[str] = set()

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
        if word_len > 0 and t % word_len == 0:
            # 新词是"新经历"的唯一来源：已经见过的词它早学过了
            if word_rng.random() < NEW_WORD_RATE or not seen:
                w = new_word(word_rng, seen)
                seen.add(w)
            else:
                w = word_rng.choice(sorted(seen))
            env.shift_word(w)

        inbox.clear()
        events, prev = factory.poll(env, t, prev)
        for ev in events:
            kinds[ev.kind] += 1
            bus.publish("world.event", ev)
        env.step()
        rec = being.tick(inbox, t, slow=tk.slow)

        if t >= ticks // 2:
            per_state.setdefault(rec["state"], Counter())[rec["action"]] += 1

        if (i + 1) % sample_every == 0:
            now = time.perf_counter()
            samples.append({
                "t": t + 1, "journal": len(journal),
                "words": len(seen), "exp_live": being.experience.live_count,
                "exp_arch": being.experience.archived_count,
                "meta": being.meta.count, "reflex": being.reflex.count,
                "thought": being.soft_decisions, "punches": being.punches,
                "us_per_tick": (now - seg_start) / sample_every * 1e6,
            })
            seg_start = now
    return env, being, journal, samples, per_state, kinds, seen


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
    ap.add_argument("--word-len", type=int, default=DEFAULT_WORD_LEN)
    ap.add_argument("--sample-every", type=int, default=10_000)
    ap.add_argument("--no-reflex", action="store_true")
    args = ap.parse_args()

    t0 = time.perf_counter()
    env, being, journal, samples, per_state, kinds, seen = live(
        seed=args.seed, ticks=args.ticks, phase_len=args.phase_len,
        weather_len=args.weather_len, word_len=args.word_len,
        sample_every=args.sample_every, reflex_on=not args.no_reflex)
    wall = time.perf_counter() - t0

    hr()
    print(f"  长跑 —— {args.ticks:,} 拍　　相位 {args.phase_len}　天气 {args.weather_len or '关'}"
          f"　换词 {args.word_len or '关'}　　反射{'开' if not args.no_reflex else '关'}")
    print(f"  实际耗时 {wall:.2f}s（平均 {wall / args.ticks * 1e6:.1f} µs/拍）"
          f"　词表总量上界 {WORDS_TOTAL:,}（1~2 个词根的组合）")
    print(f"  世界自己涌现：{dict(kinds)}")
    print(f"  相位 {env.shifts} 次　天气 {env.weather_shifts} 次　换词 {env.word_shifts} 次"
          f"　**见过 {len(seen)} 个不同的词**")
    hr()

    cols = ("t", "journal", "words", "exp_live", "exp_arch", "meta", "reflex",
            "thought", "punches", "us_per_tick")
    print("  " + "".join(f"{c:>12}" for c in cols))
    for s in samples:
        print("  " + "".join(f"{s[c]:>12}" if c != "us_per_tick" else f"{s[c]:>12.2f}"
                             for c in cols))

    head("★ 它还有没有东西可学？（后半程的增速）")
    half = samples[len(samples) // 2:]
    growth = {}
    if len(half) >= 2:
        first, last = half[0], half[-1]
        span = max(1, last["t"] - first["t"])
        for key in ("words", "exp_live", "meta", "thought", "reflex", "journal"):
            growth[key] = (last[key] - first[key]) / span * 1000
    print(f"  后半程每千拍：　新词 {growth.get('words', 0):+.2f}　"
          f"账本键 {growth.get('exp_live', 0):+.2f}　元经验 {growth.get('meta', 0):+.2f}　"
          f"**「想过」{growth.get('thought', 0):+.2f}**　反射 {growth.get('reflex', 0):+.2f}　"
          f"日志 {growth.get('journal', 0):+.0f}")
    print(f"  （S4 的同一读数：「想过」后半程增长是 **0.00** —— 学完就静下来了）")

    head("★ 见过的情境里，它选对了吗（后半程；只看看过 ≥ %d 拍的情境）" % MIN_VISITS)
    hit, judged, miss_but_ok = 0, 0, 0
    for st in sorted(per_state, key=lambda k: -sum(per_state[k].values())):
        counts = per_state[st]
        total = sum(counts.values())
        if total < MIN_VISITS:
            continue
        parts = st.split("+")
        env_state, weather = parts[0], parts[1]
        word = parts[2] if len(parts) > 2 else ""
        best = best_actions(weather, env_state, word)
        top = counts.most_common(1)[0][0]
        ok = top in best
        hit += int(ok)
        judged += 1
        if not ok and net_at(weather, env_state, word, top) > 0:
            miss_but_ok += 1          # 选得不是最优，但也不疼
        if judged <= 12 or not ok:
            dist = "  ".join(f"{a}={n / total:.2f}" for a, n in counts.most_common())
            print(f"  {'✓' if ok else '✗'} {st:<24}{'/'.join(sorted(best)):>10}{top:>6}"
                  f"{dist:>30}")
    print(f"\n  判过的情境 {judged} 个（总共见过 {len(per_state)} 个），命中 {hit} 个"
          f"（{hit / max(1, judged) * 100:.0f}%）")
    print(f"  ★ 失手 {judged - hit} 个，其中 **{miss_but_ok} 个它选的动作也是正收益**"
          f" —— 不疼，所以没有动力换。")
    print("    这不是失败：它是**避疼驱动**的，不是求最优驱动的（总纲：不追求聪明，追求像生命）。")
    print("    只有当选错会疼（净收益为负、被一票否决）时，它才会真的换路。")

    head("尺度与代价")
    print(f"  experience 快照 {payload_bytes(being.experience.snapshot()):>9,} B　"
          f"meta 快照 {payload_bytes(being.meta.snapshot()):>8,} B　"
          f"journal {len(journal):>8,} 行 / {payload_bytes(journal.dump()):>12,} B")
    print(f"  元经验 {being.meta.count} 条　反射 {being.reflex.count} 条"
          f"（凝固 {being.reflex.built} / 销账 {being.reflex.extinguished}）")
    print(f"  快慢路径：直出 {being.fast_hits:,} 拍 / 想过 {being.soft_decisions:,} 拍")
    print(f"  终局：驱力 {being.drive.snapshot()}　疼 {being.pain.snapshot()}")

    # ---------------- 验收 ----------------
    head(f"验收判据（seed={args.seed}）")
    first_seg = samples[0]["us_per_tick"] if samples else 0.0
    last_seg = samples[-1]["us_per_tick"] if samples else 0.0
    x1 = len(seen) >= 60
    x2 = growth.get("thought", 0.0) > 1.0
    ceiling = len(per_state) * len(ACTIONS) + 4
    x3 = being.experience.live_count <= ceiling
    x4 = judged >= 20 and hit / max(1, judged) >= 0.70
    x5 = last_seg < max(1.0, first_seg) * 2.0
    checks = [
        ("X1 世界真的在生新东西（见过的词 ≥ 60 个）",
         x1, f"见过 {len(seen)} 个词（词表上界 {WORDS_TOTAL:,}）"),
        ("X2 ★ 它还有东西可学（「想过」后半程仍在增长 > 1 次/千拍）",
         x2, f"{growth.get('thought', 0):+.2f} 次/千拍（S4 是 0.00）"),
        ("X3 账本仍在结构上界之内（活跃个案 ≤ 情境数×动作数+余量）",
         x3, f"{being.experience.live_count} ≤ {ceiling}（情境 {len(per_state)} 个）"),
        ("X4 ★ 见过的情境里大部分选得对（≥ 70%）",
         x4, f"命中 {hit} / {judged}（{hit / max(1, judged) * 100:.0f}%）；"
             f"失手里 {miss_but_ok} 个是“不疼但不最优”"),
        ("X5 吞吐不退化", x5, f"{first_seg:.1f} → {last_seg:.1f} µs/拍"),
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
