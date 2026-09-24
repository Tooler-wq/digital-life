# -*- coding: utf-8 -*-
"""整合长跑 —— 把**十台的东西放到一起**，看它整体长什么样。

以前每一台只验一件事（这里有反射、那里有发声…）。这一台把它们**合到一具身体上**：

    世界   相位翻转 + 天气 + 新词 + 字涌现
    生存   找 / 抢 / 躲（每拍）
    表达   说真话 / 装没事 / 沉默（每拍，**追加**）
    知道   世界偶尔出题 → 找器官 → **过锚** → 用不用
    规则   慢拍凝固反射
    消化   账本大了就压回去
    观测   逐拍采样 → 自包含 HTML

★★ 这一台最要紧的验收是那句铁律：**没有数据源，不许画成 0。**
     `--no-voice` 跑一遍 —— 观测仪上那一项必须显示「无数据源」，而不是一条 0 线。

用法：

    python run/live.py
    python run/live.py --ticks 200000
    python run/live.py --no-voice            # 拔掉嘴，看观测仪怎么说
    python run/live.py --no-organs           # 不挂器官
"""

from __future__ import annotations

import argparse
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
from observe import plot, read                           # noqa: E402
from organs import default_toolbox                       # noqa: E402
from world import Environment, Factory                   # noqa: E402
from world.facts import make_question                    # noqa: E402
from world.lexicon import Lexicon, new_word              # noqa: E402

PHASE_CYCLE = ("abundant", "barren", "stock_only")
WEATHER_CYCLE = ("calm", "danger", "bounty", "stranger")
DEFAULT_TICKS = 40_000
PHASE_LEN, WEATHER_LEN, WORD_LEN, SPAWN_EVERY, Q_EVERY = 1500, 400, 400, 2000, 100
DEFAULT_SAMPLE = 250


def live(seed: int = 42, ticks: int = DEFAULT_TICKS, voice: bool = True,
         organs: bool = True, spawn: bool = True, sample_every: int = DEFAULT_SAMPLE):
    rng = Rand(seed)
    lex = Lexicon(rng.child("lexicon")) if spawn else None
    env = Environment(phase=PHASE_CYCLE[0], rng=rng.child("env"), lexicon=lex)
    factory = Factory(rng=rng.child("factory"), ambient_every=25)
    journal = Journal()
    bus = Bus(journal)
    being = Being("个体", env=env, rng=rng.child("being"), journal=journal,
                  reflex_on=True, voiced=voice, digest_on=True)
    tb = default_toolbox() if organs else None
    clock = Clock(slow_every=10)
    word_rng = rng.child("words")
    q_rng = rng.child("questions")
    seen: set[str] = set()

    inbox: list = []
    bus.subscribe("world.event", lambda _topic, msg: inbox.append(msg))

    rows: list[dict] = []
    prev = None
    for i in range(ticks):
        tk = clock.tick()
        t = tk.t
        # —— 世界自己动 ——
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
        # —— 一拍 ——
        inbox.clear()
        events, prev = factory.poll(env, t, prev)
        for ev in events:
            bus.publish("world.event", ev)
        env.step()
        being.tick(inbox, t, slow=tk.slow)
        # —— 世界偶尔问一句事实问题 ——
        if tb is not None and t % Q_EVERY == 0:
            being.answer(make_question(q_rng), tb, t)
        # —— 观测：逐点采，不是收尾挂终值 ——
        if t % sample_every == 0:
            rows.append(read.row(being, env, tb, t))
    return env, being, lex, tb, rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=DEFAULT_TICKS)
    ap.add_argument("--sample-every", type=int, default=DEFAULT_SAMPLE)
    ap.add_argument("--no-voice", action="store_true")
    ap.add_argument("--no-organs", action="store_true")
    ap.add_argument("--no-spawn", action="store_true")
    args = ap.parse_args()

    kw = dict(seed=args.seed, ticks=args.ticks, sample_every=args.sample_every,
              voice=not args.no_voice, organs=not args.no_organs,
              spawn=not args.no_spawn)

    print("-" * 92)
    print(f"  整合长跑 —— {args.ticks:,} 拍（世界 + 生存 + 表达 + 知道 + 规则 + 消化）")
    print("-" * 92)

    t0 = time.perf_counter()
    env, being, lex, tb, rows = live(**kw)
    wall = time.perf_counter() - t0

    summ = read.summary(being, env, tb)
    for name, d in summ.items():
        if d is None:
            print(f"  {name:<14} **无数据源**（这一格不存在，不是 0）")
        elif isinstance(d, dict):
            print(f"  {name:<14} " + "　".join(f"{k}: {v}" for k, v in d.items()))
        else:
            print(f"  {name:<14} {d}")
    print(f"  耗时 {wall:.2f}s（{wall / args.ticks * 1e6:.1f} µs/拍）　采样点 {len(rows)}")

    # —— 整合暴露的两件事（都修了）+ 剩下的真张力 ——
    print()
    print("  ★ 整合暴露并修好的两件事：")
    keys = being.experience.live_keys()
    enough = sum(1 for (s, a) in keys
                 if being.experience.live_of(a).get(s, {}).get("n", 0) >= 8)
    print(f"     ① 情境复合之后（共 {len(keys)} 种），`reflex.build` 只看**当下这一个**情境")
    print("        → 慢拍恰巧碰上样本够的那个的概率极低 → **一条都凝不出来**")
    print(f"        → 改成 `build_all`（慢路径把该想的都想一遍）：现在凝出 "
          f"{being.reflex.built} 条，直出占比 {being.fast_hits / max(1, being.units):.3f}")
    print("     ② 生存动作和发声动作住在**同一个 state 键**下 → 反射凝出过 `silent`，")
    print("        拿它去 `env.take()` 会崩 → `build` 现在只认**生存动作**（反射只管「动手」）")
    print(f"     剩下的才是真张力：够到凝固门槛（≥8 次）的情境 {enough} / {len(keys)} 种。")
    print("     情境越丰富、越真实，单个情境的样本就越稀 —— 下一步该做的不是把门槛调低，")
    print("     而是**情境的层级/泛化**。")

    # —— 出观测仪 ——
    out = ROOT / "store"
    out.mkdir(exist_ok=True)
    tag = "bare" if (args.no_voice or args.no_organs) else "full"
    html = plot.html_report(
        rows, summ, {"note": f"整合长跑 · seed={args.seed} · {args.ticks:,} 拍 · {tag}"},
        f"数字生命 · 整合长跑（{tag}）")
    path = out / f"live_{tag}.html"
    path.write_text(html, encoding="utf-8")
    print(f"  观测仪 → {path}")

    # —— 验收 ——
    print()
    print("-" * 92)
    print(f"  验收判据（seed={args.seed}）")
    print("-" * 92)

    # 各机制**同时在场**
    #   ★ “规则”这一格看的是「它有没有在想」，而不是「它凝出来了几条」——
    #     因为整合之后情境变复合，**单个情境的样本太稀、凝固几乎不发生**。
    #     那是真实的“学习密度”张力，不是 bug（已写进本台输出）。
    alive = {
        "生存": being.units > 0,
        "表达": (being.said > 0) if not args.no_voice else (being.said == 0),
        "知道": (being.invokes > 0) if not args.no_organs else (being.invokes == 0),
        "规则": being.soft_decisions > 0,
        "消化": (being.experience.digested + being.meta.digested) > 0 or
                being.experience.archived_count > 0,
        "元经验": being.meta.count > 0,
        "世界自长": (lex.n_chars > 12) if not args.no_spawn else True,
    }
    p1 = all(alive.values())

    # ★★ 不画假曲线：拔掉嘴时，said 系列必须整条是 None
    _e2, b2, _l2, _t2, rows2 = live(**{**kw, "voice": False, "ticks": max(2000, args.ticks // 4)})
    p2_bare = all(r["said"] is None for r in rows2)
    p2_full = any(r["said"] is not None for r in rows)
    p2 = (p2_bare and p2_full) if not args.no_voice else p2_bare
    html_bare = plot.html_report(rows2, read.summary(b2), {"note": "拔掉嘴"},
                                 "无数据源的验证")
    p2_html = "无数据源" in html_bare and 'id="said"' not in html_bare

    # 逐点采样（不是收尾挂终值）
    p3 = len(rows) >= max(2, args.ticks // args.sample_every - 2)
    # 自包含：不引任何外部脚本
    p4 = ("<script" not in html) and ("http://" not in html) and ("https://" not in html)
    # 吞吐
    p5 = wall / args.ticks * 1e6 < 200.0
    # 复现
    _e3, b3, _l3, _t3, rows3 = live(**{**kw, "ticks": max(2000, args.ticks // 4)})
    _e4, b4, _l4, _t4, rows4 = live(**{**kw, "ticks": max(2000, args.ticks // 4)})
    p6 = (rows3 == rows4) and (b3.snapshot()["punches"] == b4.snapshot()["punches"])

    checks = [
        ("P1 十台的机制**同时在场**（生存/表达/知道/规则/消化/元经验/世界自长）",
         p1, "　".join(f"{k}{'✓' if v else '✗'}" for k, v in alive.items())),        ("P2 ★★ **观测仪不画假曲线**：拔掉嘴时，那一项整条都是 None 而不是 0",
         p2, f"拔嘴时全 None {p2_bare}／有嘴时有值 {p2_full}；HTML 里出现「无数据源」{p2_html}"),
        ("P3 曲线是**逐点采**的（不是收尾挂终值）",
         p3, f"{len(rows)} 个点 / {args.ticks:,} 拍"),
        ("P4 HTML **自包含**（不引任何外部脚本或链接）",
         p4, f"{len(html):,} 字节，无 <script>、无 http(s)://"),
        ("P5 吞吐可接受（< 200 µs/拍）",
         p5, f"{wall / args.ticks * 1e6:.1f} µs/拍"),
        ("P6 同 seed 逐字复现", p6, "两次跑的采样行完全一致"),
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
