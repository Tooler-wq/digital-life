# -*- coding: utf-8 -*-
"""S8 消化验收台 —— 把账本压回去，而**一个结论、一个行为都不许变**。

总纲 §7.1：**个体是消化器，不是存储罐。**
长跑早就把对象量出来了：归档个案一条条涨（S7 跑完 841 条）。

这一台要证的是一条硬边界：

    消化**只丢「已经被结论取代的原件」**，所以它**结构上不可能改变行为**。

怎么验才硬？不是"看着差不多"，而是**逐字比**：

    同一个 seed、同一批事件，跑两遍 —— 一遍开消化、一遍关消化，
    逐拍的读数**一个字符都不许差**。

用法：

    python run/digest.py
    python run/digest.py --ticks 300000
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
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
from ledger import Digest                                # noqa: E402
from world import Environment, Factory                   # noqa: E402
from world.lexicon import BASE_CHARS, Lexicon            # noqa: E402

PHASE_CYCLE = ("abundant", "barren", "stock_only")
WEATHER_CYCLE = ("calm", "danger", "bounty", "stranger")
DEFAULT_TICKS = 200_000
PHASE_LEN = 1500
WEATHER_LEN = 400
WORD_LEN = 400
SPAWN_EVERY = 2000
NEW_WORD_RATE = 0.35
SAMPLE_EVERY = 20_000


def live(seed: int = 42, ticks: int = DEFAULT_TICKS, digest_on: bool = True):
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

    rows, samples = [], []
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
        if t > 0 and t % SPAWN_EVERY == 0:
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
        rec = being.tick(inbox, t, slow=tk.slow)
        rows.append(rec)

        if (i + 1) % SAMPLE_EVERY == 0:
            now = time.perf_counter()
            samples.append({
                "t": t + 1,
                "archived": being.experience.archived_count,
                "digested": being.experience.digested + being.meta.digested,
                "live": being.experience.live_count,
                "meta": being.meta.count,
                "us_per_tick": (now - seg_start) / SAMPLE_EVERY * 1e6,
            })
            seg_start = now
    return env, being, lex, rows, samples


def digest_of(rows) -> str:
    payload = json.dumps(
        [(r["t"], r["state"], r["action"], round(r["net"], 6), round(r["pain"], 6),
          r.get("say"), round(r.get("net_say", 0.0), 6)) for r in rows],
        ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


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
    args = ap.parse_args()

    hr()
    print(f"  S8 消化 —— {args.ticks:,} 拍，开/关消化各跑一遍（同 seed、同事件）")
    hr()

    t0 = time.perf_counter()
    _e1, on, _l1, rows_on, s_on = live(seed=args.seed, ticks=args.ticks, digest_on=True)
    t_on = time.perf_counter() - t0
    t0 = time.perf_counter()
    _e2, off, _l2, rows_off, s_off = live(seed=args.seed, ticks=args.ticks, digest_on=False)
    t_off = time.perf_counter() - t0

    cols = ("t", "archived", "digested", "live", "meta", "us_per_tick")
    print(f"  【开消化】{'':<4}" + "".join(f"{c:>13}" for c in cols))
    for s in s_on:
        print("  " + " " * 8 + "".join(f"{s[c]:>13}" if c != "us_per_tick"
                                       else f"{s[c]:>13.2f}" for c in cols))
    print()
    print(f"  【关消化】{'':<4}" + "".join(f"{c:>13}" for c in cols))
    for s in s_off:
        print("  " + " " * 8 + "".join(f"{s[c]:>13}" if c != "us_per_tick"
                                       else f"{s[c]:>13.2f}" for c in cols))

    head("★ 消化前后，结论是否一个字符都没变")
    meta_on = json.dumps(on.meta.snapshot(), ensure_ascii=False, sort_keys=True)
    meta_off = json.dumps(off.meta.snapshot(), ensure_ascii=False, sort_keys=True)
    print(f"  元经验：开 {on.meta.count} 条 / 关 {off.meta.count} 条　"
          f"结论逐字一致 {meta_on == meta_off}")
    for action, c in on.meta.snapshot().items():
        per = "  ".join(f"{k}={v:+.1f}" for k, v in sorted(c["per_state"].items())[:6])
        print(f"    {action}：{per}{'  …' if len(c['per_state']) > 6 else ''}")

    head("★ 逐拍对照（这才是硬证据）")
    h_on, h_off = digest_of(rows_on), digest_of(rows_off)
    print(f"  开消化 {h_on[:32]}")
    print(f"  关消化 {h_off[:32]}")
    print(f"  逐字一致：**{h_on == h_off}**（{len(rows_on):,} 拍）")

    head("尺度")
    print(f"  归档个案：开 **{on.experience.archived_count}** / 关 {off.experience.archived_count}")
    print(f"  消化掉：{on.experience.digested + on.meta.digested} 条"
          f"（消化器跑了 {on.digest.runs} 次）")
    print(f"  活跃个案：开 {on.experience.live_count} / 关 {off.experience.live_count}"
          f"　元经验：开 {on.meta.count} / 关 {off.meta.count}")
    print(f"  耗时：开 {t_on:.2f}s / 关 {t_off:.2f}s")

    head(f"验收判据（seed={args.seed}）")
    d1 = on.experience.digested + on.meta.digested > 0 and on.digest.runs > 0
    d2 = on.experience.archived_count <= on.digest.trigger_at
    d3 = meta_on == meta_off
    d4 = h_on == h_off
    # ★ 先把这两个数固定下来：后面 D7 的收敛循环会改 on 的状态，
    #   不固定的话 note 显示的是“之后”的值，跟判定对不上。
    arch_on = on.experience.archived_count
    arch_off = off.experience.archived_count
    # “开消化压在阈值内、关消化冲出去了” —— 比“差 3 倍”稳健（短跑也成立）
    d5 = arch_off > on.digest.trigger_at and arch_on <= on.digest.trigger_at
    d6 = on.experience.live_count == off.experience.live_count
    # 收敛（不是幂等）：保留“还没被结论接管”的原件会让长度略超 keep_recent，
    # 所以得再跑一两轮才停。幂等是错的期望，**收敛**才是真的。
    before = on.experience.archived_count + len(on.meta.retired)
    rounds = 0
    while rounds < 10:
        r = Digest().run(on.experience, on.meta)
        rounds += 1
        if r["dropped"] == 0:
            break
    after = on.experience.archived_count + len(on.meta.retired)
    d7 = rounds < 10 and after <= before
    checks = [
        ("D1 消化真的发生了",
         d1, f"消化掉 {on.experience.digested + on.meta.digested} 条，跑了 {on.digest.runs} 次"),
        ("D2 归档被压回可控范围（≤ trigger_at）",
         d2, f"{on.experience.archived_count} ≤ {on.digest.trigger_at}"),
        ("D3 ★ 结论一个没变（元经验逐字一致）",
         d3, f"开 {on.meta.count} 条 / 关 {off.meta.count} 条"),
        ("D4 ★★ **逐拍逐字一致**（消化不改行为 —— 结构上就不可能改）",
         d4, f"{len(rows_on):,} 拍全部相同"),
        ("D5 不减就真会涨（开消化压在阈值内，关消化冲出去）",
         d5, f"开 {arch_on} ≤ {on.digest.trigger_at} ／ 关 {arch_off} > {on.digest.trigger_at}"),
        ("D6 活跃个案（决策在读的）一条没动",
         d6, f"{on.experience.live_count} = {off.experience.live_count}"),
        ("D7 消化会**收敛**（不是幂等：保留未接管原件会让它多跑一两轮）",
         d7, f"{rounds} 轮停下，{before} → {after}"),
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
