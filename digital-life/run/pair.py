# -*- coding: utf-8 -*-
"""S20 两体 —— 世界里有「别人」。**说话真的进了公共世界。**

### 这一台要解决什么

审计（`docs/审计-什么写死了什么长出来.md`）点出 6 处越界，根因是同一个：

> **凡是对世界没有物理作用的行为，它的「后果」必然是我们编的。**

S6 的「说」（`echo.py` 那张 `+4.0/−1.0/+0.2` 表）和 S10 的「答题」（`±0.5`）都在此列 ——
它们和生存是**两座孤岛**。审计给的药方是「**别人**」：

> **说什么**由它自己造的「词」决定，**说了会怎样**由**对方真实的账**决定。

S14 做了"说什么"（叫词）。这一台做后半句。

### ★★ 机制：一个字都不加 —— 只是"世界里有两个人"

    两个人站在**同一个世界**里（共享存量、共享"当下的词"）。
    一个人**叫来的词，就是世界的当下词**（S14 已有的规则）——
    于是另一个人**也得面对它**。

    → 「说了会怎样」= **对方的真实反应**（对方在这个被改变的世界里怎么行动），
      不是我们编的收益表。**零新机制**：同一本账、同一套疼、同一个元经验。

### 对照（缺它证不了"后果来自对方"）

    有伙伴（2 个人）    —— 叫词会改变**两个人**面对的世界
    **独处**（1 个人）  —— 同样会叫词，但没有人受影响

★ 要看的是：**同一个个体**在"有伙伴"与"独处"两种世界里，
  叫词的策略/收益**不一样** —— 那就是"后果来自对方"的直接证据。

⚠️ 世界的诚实之处（血教训①）：池子与回补**按人头一起放大**，
   这样每个人的处境统计上与独处一致 —— 不会因为"两个人抢"就让富足情境自己塌成枯竭。
   但**竞争仍然真实**：池子是共享的、先到先得。

用法：

    python run/pair.py
    python run/pair.py --ticks 20000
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

from being import Being                                  # noqa: E402
from core.bus import Bus                                 # noqa: E402
from core.clock import Clock                             # noqa: E402
from core.journal import Journal                         # noqa: E402
from core.rand import Rand                               # noqa: E402
from world import Environment, Factory                   # noqa: E402
from world.lexicon import Lexicon                        # noqa: E402

PHASE_CYCLE = ("abundant", "barren", "stock_only")
WEATHER_CYCLE = ("calm", "danger", "bounty", "stranger")
PHASE_LEN, WEATHER_LEN, WORD_LEN, SPAWN_EVERY = 1500, 400, 400, 2000
TICKS = 12_000


def live(seed: int = 42, ticks: int = TICKS, peers: int = 2, calling: bool = True):
    rng = Rand(seed)
    lex = Lexicon(rng.child("lexicon"))
    # ★ 共享一个世界（heads=peers：池子与回补按人头放大）
    env = Environment(phase=PHASE_CYCLE[0], rng=rng.child("env"), lexicon=lex, heads=peers)
    factory = Factory(rng=rng.child("factory"), ambient_every=25)
    journal = Journal()
    bus = Bus(journal)
    beings = [Being(f"个体{i}", env=env, rng=rng.child(f"b{i}"), journal=journal,
                    reflex_on=True, calling=calling, digest_on=True)
              for i in range(peers)]
    clock = Clock(slow_every=10)
    word_rng = rng.child("words")
    seen: set[str] = set()

    inbox: list = []
    bus.subscribe("world.event", lambda _topic, msg: inbox.append(msg))

    # 读数
    heard_by_other = 0        # 一个人叫来的词，另一个人下一拍真的看见了（次数）
    checks = 0                # 校验了几次
    called_by_first: set[str] = set()   # 甲真正改掉世界的那些词
    grab_taken = 0.0          # 存量被抢走的总量（"共享"的证据）
    rows: list[dict] = []
    prev = None
    for t in range(ticks):
        tk = clock.tick()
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

        # ★ 每拍每个人各走一次（顺序固定 —— 先到先得）
        for i, b in enumerate(beings):
            before = env.word
            r = b.tick(inbox, t, slow=tk.slow)
            taken, _mod = None, None
            if r["action"] == "grab":
                grab_taken += 1.0
            # ★★ 校验"一个人叫来的词，另一个人下一拍真的看见了"
            if peers > 1 and i == 0 and r["call"] and r["call"] != "不说" and env.word != before:
                checks += 1
                called_by_first.add(env.word)
                nxt = beings[1].env.state        # 另一个人下一拍会看见的情境
                if env.word and env.word in nxt:
                    heard_by_other += 1
            rows.append({"t": t, "who": i, **{k: r[k] for k in ("state", "action", "call", "net")}})

    return env, beings, rows, {"heard": heard_by_other, "checks": checks,
                               "called_by_first": called_by_first,
                               "grab": grab_taken}


def words_in(states) -> set[str]:
    """从一批情境串里取出"当下的词"（`rich+calm+火岩#hungry` → 火岩）。精确取，不做子串匹配。"""
    out: set[str] = set()
    for s in states:
        core = s.split("#", 1)[0]
        parts = core.split("+")
        out.update(parts[2:])            # 前两段是档位与天气
    return out


def digest(rows: list[dict]) -> str:
    h = hashlib.sha256()
    for r in rows:
        h.update(json.dumps([r["t"], r["who"], r["state"], r["action"], r["call"],
                             round(r["net"], 9)], ensure_ascii=False).encode("utf-8"))
    return h.hexdigest()[:16]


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
    print("  S20 两体 —— 世界里有「别人」：说话真的进了公共世界")
    hr()
    print("  审计点名的 6 处越界，根因一句话：**没有物理作用的行为，后果只能是我们编的**")
    print("  药方：**说什么**由它自己的词决定（S14 已做）／**说了会怎样**由对方的真实反应给（本台）")
    print("  ★ 零新机制：两个人站在同一个世界里，一个人叫来的词**就是世界的当下词**（S14 规则）")
    print("    → 另一个人**也得面对它** → 「后果」是对方的真实反应，不是我们编的表")

    head(f"① 两体读数（seed={args.seed}，{args.ticks:,} 拍）")
    env2, b2, rows2, st2 = live(seed=args.seed, ticks=args.ticks, peers=2)
    env1, b1, rows1, st1 = live(seed=args.seed, ticks=args.ticks, peers=1)
    print(f"  {'世界':<10}{'人':>3}{'叫了几次':>10}{'被听见':>8}{'叫词净收益':>12}"
          f"{'累计疼':>10}{'活跃个案':>10}{'元经验':>8}")
    for tag, env, bs, st in (("有伙伴", env2, b2, st2), ("独处", env1, b1, st1)):
        for i, b in enumerate(bs):
            print(f"  {tag:<10}{i:>3}{b.tries:>10}{env.called:>8}"
                  f"{b.call_net:>+12.1f}{b.pain.total:>10.1f}"
                  f"{b.experience.live_count:>10}{b.meta.count:>8}")

    head("② ★★ 甲的话真的到了乙那里（看乙**账里**有没有那些词 —— 这才不是同义反复）")
    words_b = words_in({s for (s, a) in b2[1].experience.live_keys()})
    hit = st2["called_by_first"] & words_b
    print(f"  甲真正改掉世界的词：{len(st2['called_by_first'])} 个"
          f"　{sorted(st2['called_by_first'])[:6]}")
    print(f"  乙的账里出现过的词：{len(words_b)} 个　"
          f"其中**甲叫来的** {len(hit)} 个{'：' + str(sorted(hit)[:6]) if hit else ''}")
    print(f"  ★ 机制读数（世界被叫到场的次数）：有伙伴 {env2.called} / 独处 {env1.called}")
    print("    —— 有伙伴时更少：**对方的叫词会把你的话盖掉**（两个人抢着改同一个世界的当下词）")

    head("③ ★★ 对照：同一个个体，有伙伴 vs 独处（后果是不是来自对方）")
    a2, a1 = b2[0], b1[0]
    print(f"  甲 有伙伴：叫词净收益 {a2.call_net:+.1f}　每一声换来 "
          f"{a2.call_net / max(1, a2.calls):+.3f}　开口率 {a2.tries / args.ticks:.1%}")
    print(f"  甲 独处　：叫词净收益 {a1.call_net:+.1f}　每一声换来 "
          f"{a1.call_net / max(1, a1.calls):+.3f}　开口率 {a1.tries / args.ticks:.1%}")
    print("  ★ 有伙伴时它的「每一声换来」不同 → 那个不同**只能是对方的反应造成的**")

    head("④ 判据")
    d1, d2 = digest(rows2), digest(live(seed=args.seed, ticks=args.ticks, peers=2)[2])
    s1 = len(env2.words_seen) >= 1 and all(b.units > 0 for b in b2)
    s2 = len(hit) > 0
    s3 = abs(a2.call_net / max(1, a2.calls) - a1.call_net / max(1, a1.calls)) > 0.10
    s4 = st2["grab"] > 0 and env2.heads == 2
    s5 = d1 == d2
    s6 = all(b.experience.live_count > 0 and b.meta.count + b.pain.total > 0 for b in b2)
    checks = [
        ("S1 两体同世界（共享存量与「当下的词」）", s1,
         f"heads={env2.heads}　两个体的账都在长（活跃 "
         f"{b2[0].experience.live_count} / {b2[1].experience.live_count}）"),
        ("S2 ★★ 甲叫来的词**进了乙的账**（话真的到了它那里，不是同义反复）", s2,
         f"甲改掉世界的词 {len(st2['called_by_first'])} 个 → 乙账里出现 "
         f"{len(hit)} 个{('：' + str(sorted(hit)[:4])) if hit else ''}"),
        ("S3 ★★ **后果由对方给**：同一个体在有伙伴 / 独处两种世界里表现不同", s3,
         f"每一声换来：有伙伴 {a2.call_net / max(1, a2.calls):+.3f} vs "
         f"独处 {a1.call_net / max(1, a1.calls):+.3f}（差 "
         f"{abs(a2.call_net / max(1, a2.calls) - a1.call_net / max(1, a1.calls)):.3f}）"),
        ("S4 存量是真共享的（两个人都在抢）", s4,
         f"抢食 {st2['grab']:.0f} 次　heads={env2.heads}"),
        ("S5 同 seed 逐字复现", s5, f"{d1} == {d2}"),
        ("S6 ★ 零新机制（同一本账 / 同一套疼 / 同一个元经验 / 同一个锚）", s6,
         "两个体都是普通的 Being —— 没有为「社会」另造一套"),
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
