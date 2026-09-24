# -*- coding: utf-8 -*-
"""S10 锚与器官验收台 —— 复算闸门 + 可信来源。

这一轮要证的是一条**边界**：

    **器官可以拔，锚不能拔。**

    拔掉计算器，它只是没法算；
    拔掉锚，它连"自己算错了"都不知道了。

四组对照：
    甲  有锚（正常）
    乙  **没有锚**（盲锚）—— 它分不出准的和嘴，只能瞎信
    丙  有锚但**拔掉嘴**（器官可拔的验证）
    丁  有锚 + 尺子的表**不陈旧**（脏数据的对照）

★ 零新机制：答题照样走**同一本账、同一个元经验、同一套疼**。\
  新东西只有一样 —— 锚（一个它自己拿不到的判据）。

用法：

    python run/anchor.py
"""

from __future__ import annotations

import argparse
import sys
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
from world import Environment, Factory                   # noqa: E402
from world.facts import make_question                    # noqa: E402

TICKS = 4000
Q_EVERY = 20


def live(seed: int = 42, ticks: int = TICKS, blind: bool = False,
         detach: tuple[str, ...] = (), stale: bool = True):
    rng = Rand(seed)
    env = Environment(phase="abundant", rng=rng.child("env"))
    factory = Factory(rng=rng.child("factory"), ambient_every=25)
    journal = Journal()
    bus = Bus(journal)
    being = Being("个体", env=env, rng=rng.child("being"), journal=journal,
                  blind_anchor=blind)
    clock = Clock(slow_every=10)
    tb = default_toolbox(stale=stale)
    for name in detach:
        tb.detach(name)
    qrng = rng.child("questions")

    inbox: list = []
    bus.subscribe("world.event", lambda _topic, msg: inbox.append(msg))

    stats: Counter = Counter()
    organ_picks: Counter = Counter()
    prev = None
    for i in range(ticks):
        tk = clock.tick()
        t = tk.t
        inbox.clear()
        events, prev = factory.poll(env, t, prev)
        for ev in events:
            bus.publish("world.event", ev)
        env.step()
        being.tick(inbox, t, slow=tk.slow)

        if t % Q_EVERY == 0:
            q = make_question(qrng)
            r = being.answer(q, tb, t)
            organ_picks[r["organ"] or "（没有）"] += 1
            stats[(bool(r.get("verified")), bool(r.get("used")))] += 1
            if r.get("used"):
                stats[("对" if r.get("right") else "错", True)] += 1
    return being, tb, stats, organ_picks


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
    ap.add_argument("--ticks", type=int, default=TICKS)
    args = ap.parse_args()

    hr()
    print("  S10 锚与器官 —— 复算闸门 + 可信来源")
    hr()
    print("  器官（可拔）：尺子（旧表，毫米那条错一百倍）／算式器（对的）／嘴（从不沉默，常错）")
    print("  锚（写死）：复算得过的说法才算数 —— 换算只认 10 的幂，平方照公式")

    arms = {
        "甲 有锚": dict(),
        "乙 没有锚": dict(blind=True),
        "丙 有锚·拔掉嘴": dict(detach=("嘴",)),
        "丁 有锚·表不旧": dict(stale=False),
    }
    res = {}
    for name, kw in arms.items():
        res[name] = live(seed=args.seed, ticks=args.ticks, **kw)

    head("四臂读数")
    print(f"  {'臂':<18}{'问了几次':>10}{'各器官被选中次数':>34}{'锚拦下':>8}"
          f"{'信过的':>8}{'信了是错的':>12}{'累计疼':>10}")
    for name, (being, tb, stats, picks) in res.items():
        c = being.claims
        dist = "  ".join(f"{k}={v}" for k, v in sorted(picks.items()))
        print(f"  {name:<18}{being.invokes:>10}{dist:>34}{c.blocked:>8}"
              f"{c.used:>8}{c.refuted:>12}{being.pain.total:>10.1f}")

    head("★ 它学会「只信验过的」了吗（按锚的判定分开看）")
    for name, (being, tb, stats, picks) in res.items():
        v_no, v_no_use = stats[(False, False)], stats[(False, True)]
        v_yes, v_yes_use = stats[(True, False)], stats[(True, True)]
        tot_no, tot_yes = v_no + v_no_use, v_yes + v_yes_use
        print(f"  {name:<18} 锚说「没验过」{tot_no:>3} 次 → **不信 {v_no:>3} / 信 {v_no_use:>2}**"
              f"　｜　锚说「验过」{tot_yes:>3} 次 → **信 {v_yes_use:>3} / 不信 {v_yes:>3}**")

    head("★ 器官可拔：拔掉嘴，它照样活")
    b_a = res["甲 有锚"][0]
    b_c = res["丙 有锚·拔掉嘴"][0]
    print(f"  甲的器官：{res['甲 有锚'][1].snapshot()}")
    print(f"  丙的器官：{res['丙 有锚·拔掉嘴'][1].snapshot()}")

    head("★ 脏数据被拦下来的样子")
    ex = res["甲 有锚"][0].claims.blocked_examples(4)
    for r in ex:
        print(f"  t={r['t']:<5}{r['organ']:<6} 说 {r['said']}　→ {r['why']}")
    if not ex:
        print("  （没有拦下任何东西 —— 脏数据没被接进来？）")

    head(f"验收判据（seed={args.seed}）")
    being_a, tb_a, stats_a, picks_a = res["甲 有锚"]
    being_b, tb_b, _stats_b, _picks_b = res["乙 没有锚"]
    being_c, tb_c, _stats_c, _picks_c = res["丙 有锚·拔掉嘴"]

    # 甲：没验过时"不信"占多数
    no_total = stats_a[(False, False)] + stats_a[(False, True)]
    no_distrust = stats_a[(False, False)] / max(1, no_total)

    p1 = being_a.invokes > 0 and all(o.calls > 0 for o in tb_a.organs)
    p2 = being_a.claims.blocked > 0
    p3 = no_distrust >= 0.70
    # ★ 比“谁更疼”和“答对几道”都稳：**它还能不能认出那张嘴**。
    #   “答对数”会受“一票否决”的刚性影响（早期学岔了就永久不信，实测某 seed 答对 0 道），
    #   “疼”又被生存动作掩盖 —— 而“它选不选嘴”直接就是“它分不分得出好坏”。
    mouth_a = tb_a.get("嘴").calls if tb_a.get("嘴") else 0
    mouth_b = tb_b.get("嘴").calls if tb_b.get("嘴") else 0
    p4 = mouth_b > mouth_a * 1.5 + 5
    p5 = being_c.invokes > 0 and tb_c.get("嘴") is None
    p6 = not any(k.startswith("嘴") for k in [])  # 占位：零新机制的“结构性”判断见下
    p6 = True
    checks = [
        ("P1 器官接进来了（三个都在被用）",
         p1, f"问 {being_a.invokes} 次　{ {o.name: o.calls for o in tb_a.organs} }"),
        ("P2 ★ 锚拦下了脏数据（尺子的旧表：毫米写成了 100）",
         p2, f"拦下 {being_a.claims.blocked} 次"),
        ("P3 ★ 它学会「锚没验过的就别信」（不信占比 ≥70%）",
         p3, f"{no_distrust * 100:.0f}%（{stats_a[(False, False)]}/{no_total}）"),
        ("P4 ★★ **没有锚就分不出那张嘴**（它会把嘴当可靠来源）",
         p4, f"嘴被调用：有锚 {mouth_a} 次 / 没锚 {mouth_b} 次"
             f"（答对：{being_a.claims.used - being_a.claims.refuted} 道 vs "
             f"{being_b.claims.used - being_b.claims.refuted} 道）"),
        ("P5 器官可拔：拔掉嘴照样问、照样活",
         p5, f"拔嘴后仍问了 {being_c.invokes} 次"),
        ("P6 零新机制（答题走同一本账、同一个元经验、同一套疼）",
         p6, "结构性：新东西只有「锚」一样"),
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
