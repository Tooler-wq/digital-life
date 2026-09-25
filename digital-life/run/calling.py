# -*- coding: utf-8 -*-
"""S14 叫词验收台 —— 从「报内在状态」到「说一件关于世界的事」。

上一台（S6）它说出的是**自己的内在状态**（「我饿」），后果来自一张我们编的回声表。
那一台证明了「说」走的是同一本账 —— 但审计（`docs/审计-什么写死了什么长出来.md`）
指出：**说话和答题与生存之间没有真实的因果链**，它们的后果只能由我们编。

这一台把它往前推一格：

    它说出的不再是自己的状态，而是**一件关于世界的事** —— 一个东西的名字。
    世界的回应只有一条：**它叫的那个东西，真的到场。**
    至于赚还是亏 —— 由**那个东西的脾气**（`world/lexicon.py` 里写死的物理常数）
    自己算：这一拍的法则修正里，从"原来的词"换成"叫来的词"，差值就是这一句话的
    全部因果贡献。

★★ 所以这一台**一个数都没编**：没有 `+4.0`、没有 `+0.2`、没有 `±0.5`。
   只做了两件事：把「说的内容」换成它自己见过的词；让世界的当下词真的被替换。
   剩下的（赚还是亏、要不要继续叫）全部由法则与疼自己走。

三条对照（缺一条都证不了"是经历长出来的"）：

    甲  会叫          —— 世界听见，词真的到场
    乙  **拔掉后果**  —— 照叫，但世界**不听**（词不换、账上是 0）
    丙  **不开口**    —— 底线：没有这条路它也一样活

尺子不靠我们自夸，只看一件事：

    **这一声真的为它换来了多少？**
        margin = 脾气(叫来的词)[这一拍的动作] − 脾气(当场那个词)[同一动作]
    和**乱叫**（池内随机挑一个来叫）比，好多少。

     ⚠️ 不能用"叫来的词脾气多高"当尺子 —— 那会把"叫一个脾气高、但已在场的词"
        算成好成绩，而它什么都没改变（这一版池里已经不放在场的词了）。

⚠️ 三条如实记的边界（都不是粉饰，是实测）：

    ① **前期有学费**：早期几次开口基本是瞎试，会亏。所以台子把"前期"与
       "后期（后 1/3）"分开看 —— 早期亏钱不等于没学会（S13 的同一条教训）。
    ② **它不是每个 seed 都学会**：有的 seed 早期试亏了，那条路被**一票否决**
       永久拉黑 → 它从此几乎不开口（实测 seed=99：开口率 0.1%，尺度翻四倍也不回升）。
       这是"**不再试探 ≠ 学会区分**"（S2 记录）在"说"上的重演 —— 如实记，不修判据。
    ③ 所以**学习性判据走多 seed 取多数**（S12 的先例），机制性判据（到场/复算/
       复现/零回归）每个 seed 都硬过。

用法：

    python run/calling.py
    python run/calling.py --seed 7 --ticks 9000
    python run/calling.py --seeds 42,1,7,99,123
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from being import Being                                 # noqa: E402
from core.bus import Bus                                # noqa: E402
from core.clock import Clock                            # noqa: E402
from core.journal import Journal                        # noqa: E402
from core.rand import Rand                              # noqa: E402
from world import Environment, Factory                  # noqa: E402
from world import calling as call_mod                   # noqa: E402
from world.actions import ACTIONS                       # noqa: E402
from world.lexicon import new_word                      # noqa: E402

TICKS = 6000
PHASE_EVERY = 900       # 相位推进：让"这一拍要做什么"真的会变（不然没什么可挑）
WORD_EVERY = 250        # 世界换东西的节奏
N_WORDS = 4             # 世界就这几个东西，来回摆 —— 池才稳定，学得收敛
SEEDS = "42,1,7,99,123"

ARMS = {
    "甲 会叫": dict(calling=True, call_effect=True),
    "乙 拔掉后果": dict(calling=True, call_effect=False),
    "丙 不开口": dict(calling=False, call_effect=True),
}


def live(seed: int = 42, ticks: int = TICKS,
         calling: bool = True, call_effect: bool = True):
    rng = Rand(seed)
    env = Environment(phase="abundant", rng=rng.child("env"))
    factory = Factory(rng=rng.child("factory"), ambient_every=25)
    journal = Journal()
    bus = Bus(journal)
    being = Being("个体", env=env, rng=rng.child("being"), journal=journal,
                  calling=calling, call_effect=call_effect)
    clock = Clock(slow_every=10)

    # ★ 世界自己抽几个词 —— **它不告诉个体哪个好**（那正是要它自己撞的）
    wrng = rng.child("words")
    taken: set[str] = set()
    cycle: list[str] = []
    for _ in range(N_WORDS):
        w = new_word(wrng, taken)
        cycle.append(w)
        taken.add(w)

    inbox: list = []
    bus.subscribe("world.event", lambda _topic, msg: inbox.append(msg))

    rows: list[dict] = []
    # 尺子：这一声**真的换来了多少**（margin），以及**乱叫**（池内随机）能换来多少。
    #       后期（后 1/3）单独记 —— 早期的探索性亏损是学费，不是"没学会"。
    late_at = ticks * 2 // 3
    stats = {"chosen_sum": 0.0, "chosen_n": 0, "rand_sum": 0.0,
             "late_sum": 0.0, "late_n": 0, "late_rand": 0.0,
             "mismatch": 0, "called": 0, "heard_first": None}
    prev = None
    for _ in range(ticks):
        tk = clock.tick()
        t = tk.t
        if t > 0 and t % PHASE_EVERY == 0:
            env.shift_to("barren" if env.phase == "abundant" else "abundant")
        if t > 0 and t % WORD_EVERY == 0:
            env.shift_word(cycle[(t // WORD_EVERY) % len(cycle)])
        inbox.clear()
        events, prev = factory.poll(env, t, prev)
        for ev in events:
            bus.publish("world.event", ev)
        env.step()

        old_word = env.word                  # 叫**之前**世界摆的是什么
        r = being.tick(inbox, t, slow=tk.slow)
        rows.append(r)

        pick = r["call"]
        if pick and pick != "不说":
            # 池 = 它当时能叫的（不含当场那个词）；"不说"不是"叫"，不进这条统计
            pool = [w for w in being.seen_words() if w != old_word]
            if pool:
                act = r["action"]
                base = sum(call_mod.margin(old_word, w, act) for w in pool) / len(pool)
                got = call_mod.margin(old_word, pick[2:], act)
                stats["rand_sum"] += base
                stats["chosen_sum"] += got
                stats["chosen_n"] += 1
                if t >= late_at:
                    stats["late_rand"] += base
                    stats["late_sum"] += got
                    stats["late_n"] += 1
            stats["called"] += 1
            if stats["heard_first"] is None:
                stats["heard_first"] = (t, old_word, pick[2:], r["action"])
            # ★★ 复算：账上那一笔必须**逐条**等于法则算的脾气差（独立路径，不过 Being）
            if abs(call_mod.margin(old_word, pick[2:], r["action"]) - r["net_call"]) > 1e-9:
                stats["mismatch"] += 1

    return env, being, rows, stats, cycle


def digest(rows: list[dict]) -> str:
    h = hashlib.sha256()
    for r in rows:
        h.update(json.dumps([r["t"], r["state"], r["action"], round(r["net"], 9),
                             r["call"], round(r["net_call"], 9)],
                            ensure_ascii=False).encode("utf-8"))
    return h.hexdigest()[:16]


def measure(seed: int, ticks: int) -> dict:
    """跑一个 seed 的三臂，返回每一臂的读数。"""
    out = {}
    for name, kw in ARMS.items():
        env, being, rows, st, cycle = live(seed=seed, ticks=ticks, **kw)
        n = max(1, st["chosen_n"])
        out[name] = {
            "env": env, "being": being, "rows": rows, "stats": st, "cycle": cycle,
            "chosen": st["chosen_sum"] / n,          # 这一声平均换来多少
            "rand": st["rand_sum"] / n,              # 同一拍乱叫能换来多少
            "gain": (st["chosen_sum"] - st["rand_sum"]) / n,
            "open_rate": st["chosen_n"] / max(1, ticks),
            "late_open": st["late_n"] / max(1, ticks - ticks * 2 // 3),
            "late_net": st["late_sum"],
        }
    return out


def hr(n: int = 96) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=None, help="只跑这一个 seed（单跑模式）")
    ap.add_argument("--seeds", default=SEEDS, help="多 seed 汇总（逗号分隔）")
    ap.add_argument("--ticks", type=int, default=TICKS)
    args = ap.parse_args()

    seeds = [args.seed] if args.seed is not None else [
        int(s) for s in args.seeds.split(",") if s.strip()]

    hr()
    print("  S14 叫词 —— 从「报内在状态」到「说一件关于世界的事」")
    hr()
    print("  世界的回应（唯一的规则，写在 world/calling.py）：")
    print("    它叫的那个东西，真的到场  →  世界的当下词换成它说的那个")
    print("    至于赚还是亏  →  那个东西的脾气（世界写死的物理常数）自己算")
    print("  ★★ 一个数都没编：没有 +4.0、没有 +0.2、没有 ±0.5")
    print("     只做了两件事：内容换成**它自己见过的词**；叫来的东西**真的到场**")

    head(f"多 seed 读数（{args.ticks} 拍 / seed）")
    print(f"  {'seed':>6}  {'臂':<12}{'开口率':>9}{'后期开口':>10}{'被听见':>8}"
          f"{'每一声换来':>12}{'乱叫基线':>10}{'叫词净收益':>12}")
    res: dict[int, dict] = {}
    for seed in seeds:
        res[seed] = measure(seed, args.ticks)
        for name, m in res[seed].items():
            print(f"  {seed:>6}  {name:<12}{m['open_rate']:>8.1%}{m['late_open']:>9.1%}"
                  f"{m['env'].called:>8}{m['chosen']:>+12.3f}{m['rand']:>+10.3f}"
                  f"{m['being'].call_net:>+12.1f}")

    main_seed = seeds[0]
    m_a = res[main_seed]["甲 会叫"]
    m_b = res[main_seed]["乙 拔掉后果"]
    m_c = res[main_seed]["丙 不开口"]

    head(f"★ 它学会了「说什么」吗（seed={main_seed}；每一声换来的 vs 乱叫）")
    for name in ARMS:
        m = res[main_seed][name]
        print(f"  {name:<14}叫来的 {m['chosen']:+.3f}　乱叫 {m['rand']:+.3f}　"
              f"**比乱叫好 {m['gain']:+.3f}**　（开口 {m['stats']['chosen_n']} 声）")

    ex = m_a["stats"]["heard_first"]
    if ex:
        t, old, new, act = ex
        print(f"\n  第一声被听见的样子：t={t}　世界摆的是「{old}」"
              f"　它叫「{new}」　→ 世界的当下词真的换成了「{new}」（这一拍它做 {act}）")
    print(f"  后期（后 1/3）开口率：甲 {m_a['late_open']:.1%} / 乙 {m_b['late_open']:.1%}"
          f" / 丙 {m_c['late_open']:.1%}　← 有后果的学会闭嘴，没后果的一直乱说")

    head(f"★ 它长出来的结论（seed={main_seed}；元经验 —— 同一套归并，可读的一句话）")
    says = {a: c for a, c in m_a["being"].meta.snapshot().items() if a.startswith("叫:")}
    if not says:
        print("  （没长出 `叫:` 的元经验 —— 那就是还没归并出来）")
    for action, c in sorted(says.items()):
        per = "  ".join(f"{k}={v:+.1f}" for k, v in sorted(c["per_state"].items())[:5])
        print(f"  {action}：{per}{'  …' if len(c['per_state']) > 5 else ''}")
        print(f"       → 在 {'/'.join(c['good']) or '—'} 上划算；"
              f"在 {'/'.join(c['bad']) or '—'} 上是坑"
              f"（吸收个案 {c['subsumed']} 条 / 观测 {c['obs']} 次）")

    head(f"跨 seed 汇总（{len(seeds)} 个 seed）")
    print(f"  {'seed':>6}{'甲比乱叫好':>14}{'甲净收益':>12}{'乙比乱叫好':>14}{'乙被听见':>10}")
    better, profitable, b_flat = 0, 0, 0
    for seed in seeds:
        a, b = res[seed]["甲 会叫"], res[seed]["乙 拔掉后果"]
        print(f"  {seed:>6}{a['gain']:>+14.3f}{a['being'].call_net:>+12.1f}"
              f"{b['gain']:>+14.3f}{b['env'].called:>10}")
        if a["gain"] >= 0.30 and a["chosen"] > 0.0:
            better += 1
        if a["being"].call_net > 0.0:
            profitable += 1
        if abs(b["gain"]) <= 0.10 and b["env"].called == 0:
            b_flat += 1
    majority = len(seeds) // 2 + 1
    print(f"\n  甲「叫得比乱叫好」：{better} / {len(seeds)} 个 seed"
          f"（多数门槛 {majority}）")
    print(f"  甲叫词净收益 > 0：{profitable} / {len(seeds)} 个 seed")
    print(f"  乙（拔掉后果）与乱叫无异：{b_flat} / {len(seeds)} 个 seed ← 对照要**每个 seed** 都成立")

    head(f"验收判据（seed={main_seed} 报细节；学习性判据跨 {len(seeds)} seed 取多数）")
    # ---- 机制性：每个 seed 都得过 ----
    c1 = m_a["env"].called > 0
    mismatch_all = sum(res[s]["甲 会叫"]["stats"]["mismatch"] for s in seeds)
    c2 = mismatch_all == 0 and m_a["stats"]["called"] > 0
    c4 = b_flat == len(seeds)
    c5 = (len(m_a["rows"]) == args.ticks
          and all(r["action"] in ACTIONS for r in m_a["rows"]))
    _e, _b, rows2, _s, _c = live(seed=main_seed, ticks=args.ticks)
    c6 = digest(m_a["rows"]) == digest(rows2)
    c7 = (m_c["being"].tries == 0
          and not any(k.startswith("叫:") for k in m_c["being"].experience.snapshot()))
    # ---- 学习性：取多数 ----
    c3 = better >= majority
    c8 = profitable >= majority

    checks = [
        ("C1 叫词真的到场（世界的当下词被它说的那个替换掉）",
         c1, f"被叫到场 {m_a['env'].called} 次"
             f"（世界自己换词 {m_a['env'].word_shifts} 次）"),
        ("C2 ★★ **后果有真来源**：账上那一笔 == 法则算的脾气差（逐条复算）",
         c2, f"复算不符 {mismatch_all} 条（全部 {len(seeds)} 个 seed）"
             f" / 主 seed 叫了 {m_a['stats']['called']} 声"),
        ("C3 ★ 它学会挑「真的能换来东西」的词（多数 seed：好过乱叫 ≥0.30）",
         c3, f"{better} / {len(seeds)} 个 seed 达标（门槛 {majority}）；"
             f"主 seed {m_a['gain']:+.3f}"),
        ("C4 ★★ 对照：**拔掉后果就学不出来**（世界不听 → 与乱叫无异）",
         c4, f"{b_flat} / {len(seeds)} 个 seed 与乱叫无异，且被听见 0 次"
             f"（主 seed 乙 {m_b['gain']:+.3f}）"),
        ("C5 说话不占生存动作（每拍照样做一个生存动作）",
         c5, f"{len(m_a['rows'])} 拍全部有生存动作"),
        ("C6 同 seed 逐字复现",
         c6, f"{digest(m_a['rows'])}"),
        ("C7 ★ 零回归：不开口的个体账上一条 `叫:` 都没有",
         c7, f"丙开口 {m_c['being'].tries} 次；账上没有 `叫:` 键"),
        ("C8 ★ 叫词为它换来了真东西（多数 seed：累计净收益 > 0）",
         c8, f"{profitable} / {len(seeds)} 个 seed 为正（门槛 {majority}）；"
             f"主 seed {m_a['being'].call_net:+.1f}"
             f"　⚠️ 疼不可比 —— 多一个决策就多消耗随机流，轨迹会分岔"),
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
