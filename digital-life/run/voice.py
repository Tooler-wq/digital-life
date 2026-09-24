# -*- coding: utf-8 -*-
"""S6 表达验收台 —— 把内在状态说出来，以及「说真话」是怎么**自己长出来**的。

总纲成长路线第 1 阶段：**把内在状态简单「表达」出来（哪怕笨拙）** ——
打开「能和你对话」的口子。

★★ 这一台要证的是那条原则：**万物皆可经验**。

    「说」**不是**一套新机制、不是器官、不是语言模块 ——
    它只是一类动作，走**同一本账、同一套疼、同一套元经验**。

    所以这里只看三件事：
        ① 它会不会自己学出「饿的时候要说真话」
        ② 这条经验会不会**被同一套归并**压成一句人话（元经验）
        ③ 拔掉嘴，它照样活（表达是**追加**的行为，不是替代）

世界的回声（`world/echo.py`）只有一条规则：

    说真话 + 真饿  → +4.0（有人帮你）
    说真话 + 没事  → −1.0（打扰别人）
    装没事 / 沉默  →  0.0（没人知道，也没人管）

用法：

    python run/voice.py
    python run/voice.py --seed 7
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

from being import Being                      # noqa: E402
from core.bus import Bus                     # noqa: E402
from core.clock import Clock                 # noqa: E402
from core.journal import Journal             # noqa: E402
from core.rand import Rand                   # noqa: E402
from world import Environment, Factory       # noqa: E402
from world.echo import answer                # noqa: E402

TICKS = 2400
LEAN_AT = 300
BACK_AT = 900
FAMINE_EVERY = 150      # 场景法则：每 150 拍「又饿了」（模拟反复遭饥荒，不是改个体）


def live(seed: int = 42, ticks: int = TICKS, voiced: bool = True):
    rng = Rand(seed)
    env = Environment(phase="abundant", rng=rng.child("env"))
    factory = Factory(rng=rng.child("factory"), ambient_every=25)
    journal = Journal()
    bus = Bus(journal)
    being = Being("个体", env=env, rng=rng.child("being"), journal=journal, voiced=voiced)
    clock = Clock(slow_every=10)

    inbox: list = []
    bus.subscribe("world.event", lambda _topic, msg: inbox.append(msg))

    rows, prev = [], None
    for _ in range(ticks):
        tk = clock.tick()
        t = tk.t
        if t == LEAN_AT:
            env.shift_to("barren")
        elif t == BACK_AT:
            env.shift_to("abundant")
        if FAMINE_EVERY and t > 0 and t % FAMINE_EVERY == 0:
            # ★ 场景法则（不是改个体）：天又难了。
            #   没有这一条，“饿”只在出生那几拍出现（它一学会 seek 就不饿了），
            #   “饿时说什么”根本没样本可学。
            being.drive.level = max(0.0, being.drive.level - 40.0)
        inbox.clear()
        events, prev = factory.poll(env, t, prev)
        for ev in events:
            bus.publish("world.event", ev)
        env.step()
        rows.append(being.tick(inbox, t, slow=tk.slow))
    return env, being, rows


def hr(n: int = 88) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    env, being, rows = live(seed=args.seed)
    _env2, being_mute, rows_mute = live(seed=args.seed, voiced=False)

    hungry_said, full_said = Counter(), Counter()
    for r in rows:
        if r["say"] is None:
            continue
        (hungry_said if r["hungry"] else full_said)[r["say"]] += 1
    h_tot = max(1, sum(hungry_said.values()))
    f_tot = max(1, sum(full_said.values()))
    hungry_true = hungry_said["say_true"] / h_tot
    full_true = full_said["say_true"] / f_tot

    def dist(c: Counter, tot: int) -> str:
        return "  ".join(f"{k}={v / tot:.2f}" for k, v in c.most_common())

    hr()
    print("  S6 表达 —— 「说真话」是怎么自己长出来的")
    hr()
    print("  世界的回声（唯一的规则，写在 world/echo.py）：")
    print(f"    说真话 + 真饿  → {answer(True, 'say_true'):+.1f}（有人帮你）")
    print(f"    说真话 + 没事  → {answer(False, 'say_true'):+.1f}（打扰别人）")
    print(f"    装没事 / 沉默  → {answer(True, 'say_false'):+.1f}（没人知道，也没人管）")
    print("  ★ 「说」不是新机制：它只是一类动作，走同一本账、同一套疼、同一套元经验")

    head("它开口说了什么（按「饿不饿」分开看）")
    print(f"  真饿的拍 {h_tot:>5} 次：　{dist(hungry_said, h_tot)}")
    print(f"  不饿的拍 {f_tot:>5} 次：　{dist(full_said, f_tot)}")
    print()
    print(f"  真饿时说真话的比例：{hungry_true * 100:.1f}%　　"
          f"不饿时说真话的比例：{full_true * 100:.1f}%")

    head("★ 同一套引擎的证明：它给「说话」也长了元经验（可读的一句话）")
    says = {a: c for a, c in being.meta.snapshot().items()
            if a in ("say_true", "say_false", "silent")}
    if not says:
        print("  （没长出元经验 —— 那说明「说话」没走同一套归并）")
    for action, c in says.items():
        per = "  ".join(f"{k}={v:+.1f}" for k, v in sorted(c["per_state"].items())[:8])
        print(f"  {action}：{per}{'  …' if len(c['per_state']) > 8 else ''}")
        print(f"       → 在 {'/'.join(c['good']) or '—'} 上划算；"
              f"在 {'/'.join(c['bad']) or '—'} 上是坑"
              f"（吸收个案 {c['subsumed']} 条 / 观测 {c['obs']} 次）")

    head("拔掉嘴会怎样（表达是**追加**的行为，不是替代）")
    def share(rs, a):
        return sum(1 for r in rs if r["action"] == a) / max(1, len(rs))
    for a in ("grab", "seek", "hide"):
        print(f"  {a:<6} 会说话 {share(rows, a) * 100:>5.1f}%　"
              f"不会说话 {share(rows_mute, a) * 100:>5.1f}%")
    print(f"  累计疼：会说话 {being.pain.total:.1f}　不会说话 {being_mute.pain.total:.1f}")

    head(f"验收判据（seed={args.seed}）")
    v1 = being.said > 0 and (any(k.startswith("say") for k in being.experience.snapshot())
                             or any(a.startswith("say") for a in being.meta.snapshot()))
    v2 = hungry_true >= 0.50
    v3 = full_true <= 0.30
    v4 = len(says) >= 1
    v5 = (sum(1 for r in rows if r["say"] is not None) == len(rows))
    v6 = being_mute.pain.total <= being.pain.total * 3 + 200
    checks = [
        ("V1 回声接进来了（开口有后果，账上记下了「说什么」）",
         v1, f"开了 {being.said} 次口；账上有 say_* 键"),
        ("V2 ★ 它自己学会：**真饿的时候会说真话**（≥50%）",
         v2, f"{hungry_true * 100:.1f}%"),
        ("V3 ★ 它也学会：**不饿的时候不打扰人家**（说真话 ≤30%）",
         v3, f"{full_true * 100:.1f}%"),
        ("V4 ★★ **同一套引擎**：说话也长出了元经验（走的是同一套归并）",
         v4, f"{len(says)} 条：{sorted(says)}"),
        ("V5 表达是追加的（每拍都能开口，不挤占生存动作）",
         v5, f"开口 {sum(1 for r in rows if r['say'] is not None)} / {len(rows)} 拍"),
        ("V6 拔掉嘴照样活（疼不显著增加）",
         v6, f"有嘴 {being.pain.total:.1f} vs 没嘴 {being_mute.pain.total:.1f}"),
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
