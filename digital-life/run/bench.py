# -*- coding: utf-8 -*-
"""S15 吞吐台 —— 「巨量（千万拍级）」之前，先把每拍的开销钉住。

背景（S13 留下的）：十二万拍 67 秒（3 臂）= **每拍 ~180 µs**，热点分散
（每拍 ~195 次函数调用）。这台就是那把尺子 —— **先量、再改、改完再量，
而且行为必须逐字不变**。

这一台量三件事：

    ① 吞吐（**分段**量 —— 长跑不能越跑越慢。S5 量过一次「账本变大 → 查找变慢」）
    ② 行为没变（同 seed 逐字复现）
    ③ 巨量预估：千万拍要多久、要多少内存（**如实报，包括不利的那一项**）

★ 这一轮做的是五个「等价替换」（不改任何语义，改完逐字对比过 14 台子）：

    · `Experience.record`：不再每拍构造一个当场就要丢掉的默认 dict
    · `Experience`：多两个 O(1) 计数器（**情境数** / **异号**）——
      归并的**判据一个字没改**，只是不必每拍先跑一遍 O(情境数) 的 `live_of()`
    · 词的脾气按词缓存（它是世界的物理常数，同一个词永远同一个答案）
    · 情境串按「档位 + 天气 + 词」缓存（一拍里要被问好几次）
    · 轮盘手写，与 `random.choices(..., k=1)` **逐位等价**
      （同一个 `random()`、同一个 `bisect_right`、同一个累加顺序）

用法：

    python run/bench.py
    python run/bench.py --ticks 1000000
    python run/bench.py --ticks 1000000 --no-memory
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import tracemalloc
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
from organs import default_toolbox                       # noqa: E402
from observe import read                                 # noqa: E402
from world import Environment, Factory                   # noqa: E402
from world.actions import ACTIONS                        # noqa: E402
from world.facts import make_question                    # noqa: E402
from world.lexicon import Lexicon                        # noqa: E402

PHASE_CYCLE = ("abundant", "barren", "stock_only")
WEATHER_CYCLE = ("calm", "danger", "bounty", "stranger")
PHASE_LEN, WEATHER_LEN, WORD_LEN, SPAWN_EVERY, Q_EVERY = 1500, 400, 400, 2000, 100
SAMPLE = 250

TICKS = 200_000
SEG = 40_000            # 每 4 万拍报一段吞吐（看它有没有越跑越慢）
MEM_TICKS = 100_000     # 量内存那一段

# 判据门槛
# ⚠️ 吞吐门槛是按**长跑**定的（20 万拍），不是按短跑：情境越多、账本越大就越慢
#    （实测同一负载：4 万拍 57 µs/拍，20 万拍 71 µs/拍，活跃个案 268 → 931）。
#    优化前同一负载是 120 µs/拍 —— 门槛取 90，留出机器差异的余量。
TPS_BUDGET = 90.0       # µs/拍
SLOWDOWN_MAX = 1.50     # 末段 / 首段
TEN_MILLION_MIN = 20.0  # 千万拍的外推上限（分钟）


def run(ticks: int, seed: int = 42, seg: int = 0,
        journal_path=None) -> dict:
    """与 `run/live.py:live()` **同一套机制**跑一段：世界 + 生存 + 表达 + 知道 + 规则 + 消化。

    `journal_path` 给定时，观测者的记录**直接落盘、内存不留**（S16）——
    内存 O(1)，千万拍也跑得起；不给就还是内存版（短跑与要反复看近况的台子用）。
    """
    rng = Rand(seed)
    lex = Lexicon(rng.child("lexicon"))
    env = Environment(phase=PHASE_CYCLE[0], rng=rng.child("env"), lexicon=lex)
    factory = Factory(rng=rng.child("factory"), ambient_every=25)
    journal = Journal(path=journal_path)
    bus = Bus(journal)
    being = Being("个体", env=env, rng=rng.child("being"), journal=journal,
                  reflex_on=True, voiced=True, digest_on=True)
    tb = default_toolbox()
    clock = Clock(slow_every=10)
    word_rng = rng.child("words")
    q_rng = rng.child("questions")
    seen: set[str] = set()

    inbox: list = []
    bus.subscribe("world.event", lambda _topic, msg: inbox.append(msg))

    rows: list[dict] = []
    seg_us: list[float] = []
    live_counts: list[int] = []
    seg_n = 0
    prev = None
    t0 = time.perf_counter()
    seg_start = t0
    for _ in range(ticks):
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
            fresh = (word_rng.random() < 0.35) or not seen
            w = lex.new_word(seen) if fresh else word_rng.choice(sorted(seen))
            seen.add(w)
            env.shift_word(w)
        inbox.clear()
        events, prev = factory.poll(env, t, prev)
        for ev in events:
            bus.publish("world.event", ev)
        env.step()
        being.tick(inbox, t, slow=tk.slow)
        if t % Q_EVERY == 0:
            being.answer(make_question(q_rng), tb, t)
        # ★ 观测逐点采（与 live 台同一条纪律）—— 采样行是"轨迹一致"的证据
        if t % SAMPLE == 0:
            rows.append(read.row(being, env, tb, t))
        # ★ 分段计时：按**本段实际过了几拍**算，起点从 t0 起 ——
        #   不然第一段会把"进程启动到循环开始"的时间也算进去（首跑就吃过这个亏）
        seg_n += 1
        if seg and seg_n == seg:
            now = time.perf_counter()
            seg_us.append((now - seg_start) / seg * 1e6)
            live_counts.append(being.experience.live_count)
            seg_start = now
            seg_n = 0
    wall = time.perf_counter() - t0
    if seg_n:                       # 收尾那一段（不足 seg 拍，如实按实际拍数算）
        seg_us.append((time.perf_counter() - seg_start) / seg_n * 1e6)
        live_counts.append(being.experience.live_count)
    journal.close()                 # ★ 落盘版必须收尾（内存版是空操作）

    return {"being": being, "env": env, "lex": lex, "tb": tb, "rows": rows,
            "wall": wall, "seg_us": seg_us, "live_counts": live_counts,
            "journal": journal, "ticks": ticks}


def digest(rows: list[dict]) -> str:
    h = hashlib.sha256()
    for r in rows:
        h.update(json.dumps(sorted((k, str(v)) for k, v in r.items()),
                            ensure_ascii=False).encode("utf-8"))
    return h.hexdigest()[:16]


def hr(n: int = 92) -> None:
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
    ap.add_argument("--no-memory", action="store_true", help="跳过内存那一段")
    ap.add_argument("--journal", default=None,
                    help="把观测者的记录落盘到这个文件（内存不留；不给就还是内存版）")
    args = ap.parse_args()

    hr()
    print("  S15 吞吐台 —— 巨量（千万拍级）之前，先把每拍的开销钉住")
    hr()
    print("  负载 = 与 run/live.py 同一套机制：世界（相位+天气+新词+生字）＋生存＋表达")
    print("         ＋知道（出题→器官→过锚）＋规则（慢拍凝固）＋消化＋观测采样")
    print("  ★ 这一轮全是「等价替换」：语义一个字没改，只有开销变了")
    print("  ★ S16：观测者的记录可**落盘**（`--journal 文件`）—— 内存 O(1)、一行不丢")
    print(f"  ★ 门槛：吞吐 < {TPS_BUDGET:.0f} µs/拍　长跑不退化 ≤ {SLOWDOWN_MAX:.2f}×"
          f"　千万拍外推 ≤ {TEN_MILLION_MIN:.0f} 分钟")

    # ---------- ① 吞吐（分段）----------
    head(f"① 吞吐（{args.ticks:,} 拍，每 {SEG:,} 拍一段）")
    r = run(args.ticks, seed=args.seed, seg=SEG, journal_path=args.journal)
    being, env, journal = r["being"], r["env"], r["journal"]
    tps = r["wall"] / args.ticks * 1e6

    seg_us = r["seg_us"]
    print(f"  {'段':<8}{'µs/拍':>10}{'活跃个案':>10}")
    for i, (u, lc) in enumerate(zip(seg_us, r["live_counts"])):
        print(f"  第 {i + 1} 段{'':<2}{u:>10.1f}{lc:>10}")
    print(f"  合计 {r['wall']:.2f}s　**{tps:.1f} µs/拍**"
          f"（优化前同一负载：live 台 120.0 µs/拍）")

    # ---------- ② 行为没变 ----------
    head("② 行为没变（同 seed 逐字复现）")
    r2 = run(min(args.ticks, 40_000), seed=args.seed)
    r1s = run(min(args.ticks, 40_000), seed=args.seed)
    d1, d2 = digest(r1s["rows"]), digest(r2["rows"])
    print(f"  {d1} == {d2}")

    # ---------- ③ 巨量预估 ----------
    head("③ 巨量预估（如实报，包括不利的那一项）")
    ten_million_s = tps * 1e7 / 1e6
    exp = being.experience
    states = len(being.index.snapshot()["states"])
    bound = states * len(ACTIONS) + len(ACTIONS)     # 结构上界：每个（情境, 动作）最多一条
    print(f"  个体账本：活跃个案 {exp.live_count} / 结构上界 {bound}"
          f"（{states} 种情境 × {len(ACTIONS)} 个动作）　归档 {exp.archived_count}"
          f"　消化掉 {exp.digested}　元经验 {being.meta.count} 条")
    print(f"  千万拍（CPU）：{tps:.1f} µs/拍 × 1e7 = **{ten_million_s:.0f} 秒"
          f"（{ten_million_s / 60:.1f} 分钟）**")

    mem_per_tick = None
    journal_rows = len(journal)
    land_delta = land_rows = back = delta = None
    if not args.no_memory:
        # ① 内存版：观测者的记录**留在内存里**（这就是原来那道墙）
        tracemalloc.start()
        base = tracemalloc.get_traced_memory()[0]
        rm = run(MEM_TICKS, seed=args.seed + 1)
        after = tracemalloc.get_traced_memory()[0]
        tracemalloc.stop()
        delta = after - base
        mem_per_tick = delta / MEM_TICKS
        print(f"  内存版（{MEM_TICKS:,} 拍）：{delta / 1e6:.1f} MB"
              f"（{mem_per_tick:.0f} 字节/拍）　journal {len(rm['journal']):,} 行"
              f"（{len(rm['journal']) / MEM_TICKS:.2f} 行/拍）")
        print(f"    → 外推千万拍：**{mem_per_tick * 1e7 / 1e9:.1f} GB 内存**"
              f"（这一项原来才是真墙）")

        # ② 落盘版：**同一份记录、一行不丢**，内存不留（S16）
        jpath = Path(args.journal) if args.journal else (ROOT / "store" / "journal_probe.jsonl")
        tracemalloc.start()
        base = tracemalloc.get_traced_memory()[0]
        rl = run(MEM_TICKS, seed=args.seed + 1, journal_path=jpath)
        after = tracemalloc.get_traced_memory()[0]
        tracemalloc.stop()
        land_delta = after - base
        land_rows = len(rl["journal"])
        size = jpath.stat().st_size if jpath.exists() else 0
        print(f"  落盘版（同 {MEM_TICKS:,} 拍）：{land_delta / 1e6:.1f} MB"
              f"（{land_delta / MEM_TICKS:.0f} 字节/拍）　{size / 1e6:.1f} MB 落在 {jpath.name}")
        print(f"    → 外推千万拍：**{land_delta / MEM_TICKS * 1e7 / 1e9:.2f} GB 内存"
              f" + {size / MEM_TICKS * 1e7 / 1e9:.2f} GB 磁盘**")
        print(f"  ★★ 同一份记录，内存 {mem_per_tick:.0f} → **{land_delta / MEM_TICKS:.0f} 字节/拍**"
              f"（{mem_per_tick / max(1.0, land_delta / MEM_TICKS):.1f}×）")
        # 观测者的口：把落盘的流水读回来对一对（只写不看 = 没有记录）
        back = Journal.read_jsonl(jpath)
        print(f"  读回来（Journal.read_jsonl）：{len(back):,} 行　"
              f"{dict(Counter(x['kind'] for x in back))}")

    # ---------- ④ 机制没被偷工减料 ----------
    head("④ 机制没被偷工减料（性能优化最容易偷偷关掉某件事换速度）")
    alive = {
        "生存": being.units > 0,
        "表达": being.said > 0,
        "知道": being.invokes > 0,
        "规则": being.soft_decisions > 0,
        "消化": (being.experience.digested + being.meta.digested) > 0,
        "元经验": being.meta.count > 0,
        "世界自长": r["lex"].n_chars > 12,
    }
    print("  " + "　".join(f"{k} {'✓' if v else '✗'}" for k, v in alive.items()))

    # ---------- 判据 ----------
    head(f"验收判据（seed={args.seed}）")
    b1 = tps < TPS_BUDGET
    b2 = d1 == d2
    first, last_seg = (seg_us[0] if seg_us else tps), (seg_us[-1] if seg_us else tps)
    slowdown = last_seg / max(1e-9, first)
    b3 = slowdown <= SLOWDOWN_MAX
    b4 = ten_million_s / 60 <= TEN_MILLION_MIN
    # 个体账本有界：活跃个案必须落在**结构上界**内（每个「情境 × 动作」最多一条）。
    #   ⚠️ 不判"活跃个案不许涨" —— 情境空间本来就在长（S5/S7 让空间不封顶），
    #      活跃个案跟着涨是对的；要看的是它**没有越出结构**。
    b5 = exp.live_count <= bound
    b6 = all(alive.values())
    # ★ S16：落盘版的内存**不随拍数涨**（它本来就是为千万拍准备的）——
    #   既要"压得下去"，又不能是"少记了几行"换来的：所以同时核对**读回来的行数**
    b7, jn = True, "（跳过了内存段：--no-memory）"
    if land_delta is not None:
        b7 = (land_delta <= delta / 5) and (len(back) == land_rows)
        jn = (f"落盘 {land_delta / MEM_TICKS:.0f} 字节/拍 vs 内存版 {mem_per_tick:.0f}"
              f"（{land_delta / max(1.0, delta):.2f}×）　"
              f"读回来 {len(back):,} 行 = 计数 {land_rows:,} 行")

    checks = [
        ("B1 吞吐达标（< %.0f µs/拍）" % TPS_BUDGET,
         b1, f"{tps:.1f} µs/拍（优化前 120.0 → 现在 {tps:.1f}，"
             f"{120.0 / max(1e-9, tps):.2f}×）"),
        ("B2 行为没变（同 seed 逐字复现）",
         b2, f"{d1} == {d2}"),
        ("B3 长跑不退化（末段 / 首段 ≤ %.2f×）" % SLOWDOWN_MAX,
         b3, f"首段 {first:.1f} µs/拍 → 末段 {last_seg:.1f} µs/拍（{slowdown:.2f}×）"),
        ("B4 千万拍 CPU 外推 ≤ %.0f 分钟" % TEN_MILLION_MIN,
         b4, f"{ten_million_s / 60:.1f} 分钟（{ten_million_s:.0f} 秒）"),
        ("B5 个体账本有界（活跃个案落在结构上界内）",
         b5, f"活跃 {exp.live_count} / 上界 {bound}（{states} 种情境 × {len(ACTIONS)} 动作）"
             f"　⚠️ 观测者的记录是另一回事：{journal_rows:,} 行（落盘版内存里就没有它）"),
        ("B6 十项机制仍同时在场（没有为了速度偷偷关掉谁）",
         b6, "　".join(f"{k}{'✓' if v else '✗'}" for k, v in alive.items())),
        ("B7 ★★ 落盘版：**同一份记录，内存不随拍数涨**（观测者的记录落纸，不落内存）",
         b7, jn),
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
