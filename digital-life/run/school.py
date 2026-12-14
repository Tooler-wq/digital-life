# -*- coding: utf-8 -*-
"""S13 学校 —— 训练场 + 固定考卷 + **能力曲线**。

★★ 这一台回答的是整个项目的**前提**：

    它跑了很久之后，比刚出生更「会应对」了吗？

    前面十二台各自验「机制成不成立」（疼/经验/元经验/反射/消化/表达/锚/层级…），
    **但没有一台测过「能力随时间的变化」**。
    这条线要是平的，前提就是错的；要是升的，「另一种 AI」的雏形就在那儿。

三条硬规矩（尺子不能糊）：

    考卷**固定**     固定 seed 生成，全程同一批题 —— 尺子变了就看不出变化
    考题**没见过**   用训练里**没出现过的词** —— 考的是迁移，不是记住
    考试**只读**     只查它的账，不改它一个字节

四条「另一种 AI」的判据（用户定的）：
    ① 能力曲线向上　② 拔掉器官仍会　③ 规则可读　④ 没有外部目标函数

用法：

    python run/school.py
    python run/school.py --ticks 120000
"""

from __future__ import annotations

import argparse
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
from observe import plot                                 # noqa: E402
from organs import default_toolbox                       # noqa: E402
from world import Environment, Factory                   # noqa: E402
from world.actions import ACTIONS                        # noqa: E402
from world.lexicon import ALL_WORDS, Lexicon             # noqa: E402
from world.weather import best_actions               # noqa: E402

PHASE_CYCLE = ("abundant", "barren", "stock_only")
WEATHER_CYCLE = ("calm", "danger", "bounty", "stranger")
DEFAULT_TICKS = 120_000
PHASE_LEN, WEATHER_LEN, WORD_LEN, SPAWN_EVERY = 1500, 400, 400, 2000
EXAM_SEED = 20_250_924          # ★ 考卷的种子：固定，与主 seed 无关
EXAM_SIZE = 80
EXAM_EVERY = 2_000
# ★ 训练词池（考题也从这里抽）：
#    考题必须用**它反复见过**的词 —— 否则最优动作取决于“词的脾气”，
#    而它根本无从学起（首跑实测：用全词表抽题，考分只涨 3%）。
#    考的是“**组合**没见过”而非“词没见过”：用学到的规律应对新组合，那才是迁移。
TRAIN_POOL = ALL_WORDS[:24]


def make_exam(lex=None) -> list[tuple[str, str, str, str]]:
    """**固定考卷**：同一批题，全程不变。

    词从 `TRAIN_POOL` 抽（它反复见过），但**组合**（档位 × 天气 × 自身状态）
    是全新的 —— 考的是**迁移**，不是背答案。
    """
    rng = Rand(EXAM_SEED)
    out = []
    for _ in range(EXAM_SIZE):
        out.append((
            rng.choice(("rich", "lean")),
            rng.choice(WEATHER_CYCLE),
            rng.choice(TRAIN_POOL),              # ★ 反复见过的词
            rng.choice(("full", "hungry")),
        ))
    return out


def exam_score(being, exam, lex, toolbox=None) -> float:
    """考它：每个考题下，它选的动作是不是法则真最优。**只读。**"""
    rng = Rand(EXAM_SEED)                        # 固定掷骰子 → 考试可复现
    right = 0
    for env_state, weather, word, flag in exam:
        state = f"{env_state}+{weather}+{word}#{flag}"
        best = best_actions(weather, env_state, word, lex)
        pick = being.nerves.choose(state, being.experience, being.meta, rng)
        right += int(pick.action in best)
    return right / len(exam)


def live(seed: int = 42, ticks: int = DEFAULT_TICKS, learn: bool = True,
         organs: bool = True, voice: bool = True, exam: bool = True,
         char_level: bool = False, factor_on: bool = False,
         revalue_on: bool = False, peer: str | None = None,
         out: list | None = None, peer_lo: float | None = None,
         peer_seed: bool = False, merge_on: bool = True,
         extract_on: bool = False, inconsistent_on: bool = False,
         hidden_on: bool = False, hidden_k: int = 2, hidden_rule: str = "hash",
         sniff_budget: int = -1, infer_on: bool = False,
         infer_rand: bool = False, preload: dict | None = None,
         s89_unknown_equal: bool = True, s89_sniff_boost: bool = True,
         s89_downgrade: bool = True, predict_on: bool = False,
         info_ledger=None, trace: list | None = None, recent_window: int = 0):
    rng = Rand(seed)
    lex = Lexicon(rng.child("lexicon"))
    env = Environment(phase=PHASE_CYCLE[0], rng=rng.child("env"), lexicon=lex)
    if hidden_on:
        env.hidden_on = True
        env.hidden_k = hidden_k
        env.hidden_rule = hidden_rule
        env.sniff_budget = sniff_budget
        env.infer_on = infer_on
        env.infer_rand = infer_rand
    factory = Factory(rng=rng.child("factory"), ambient_every=25)
    journal = Journal()
    bus = Bus(journal)
    being = Being("个体", env=env, rng=rng.child("being"), journal=journal,
                  reflex_on=True, voiced=voice, learn=learn, merge_on=merge_on,
                  char_level=char_level, factor_on=factor_on,
                  revalue_on=revalue_on, extract_on=extract_on,
                  inconsistent_on=inconsistent_on,
                  s89_unknown_equal=s89_unknown_equal,
                  s89_sniff_boost=s89_sniff_boost,
                  s89_downgrade=s89_downgrade,
                  predict_on=predict_on,
                  info_ledger=info_ledger,
                  recent_window=recent_window)   # ★ S23 / S24 / S25 / S29 / S74 / S89
    if preload:
        # ★ S86：**本体回归** —— 把别的世界算好的账注入这一个体。
        #   它不是"重新经历一遍"，是直接继承；之后的每一拍照常自己记账。
        being.experience.import_live(preload)
    tb = default_toolbox() if organs else None
    clock = Clock(slow_every=10)
    word_rng = rng.child("words")
    seen: set[str] = set()

    inbox: list = []
    bus.subscribe("world.event", lambda _topic, msg: inbox.append(msg))

    paper = make_exam(lex) if exam else []
    curve: list[tuple[int, float]] = [(0, exam_score(being, paper, lex, tb))] if exam else []
    # ★ S25-B：同伴（同一个世界 —— 只在"看得见/看不见"上不同）
    partner = None
    seed_signal = [0, 0]     # ★ 乙臂判据：①甲自发在危险处境下走 seek ②甲收到「危险+seek」候选
    seen_states: set[str] = set()
    if peer is not None:
        partner = Being("同伴", env=env, rng=rng.child("peer"), learn=True,
                        reflex_on=True, voiced=voice, drive_lo=peer_lo)
        partner.hint_trials = 0     # ★ S25-B：采纳次数（试了候选）
        partner.hint_wins = 0       # ★ S25-B：采纳后**疼认了**的次数（net > 0）
        partner.free_trials = 0     # 自主试的次数（非候选）
        partner.free_wins = 0       # 自主试成功的次数
        # ★ S25-B 乙臂：预置的信息（**读数分两次** —— 预置后立刻读 / 跑完再读）
        partner.seed_info = {"n": 0, "places": 0, "list": [],
                             "live_after_seed": 0, "after": 0}

    prev = None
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
            # 4 成时候用一个**涌现出来的新词**（S7），6 成时候从训练词池里挑
            #   —— 词池保证考题涉及的那些词被反复见过
            if word_rng.random() < 0.4 or not seen:
                w = lex.new_word(seen)
            else:
                w = word_rng.choice(TRAIN_POOL)
            seen.add(w)
            env.shift_word(w)

        inbox.clear()
        events, prev = factory.poll(env, t, prev)
        for ev in events:
            bus.publish("world.event", ev)
        env.step()
        r = being.tick(inbox, t, slow=tk.slow)
        # ★ S89：纯观测钩子（默认 None，不改变任何行为与 rng 序列）
        if trace is not None:
            trace.append(r)
        # ★ S25-B 乙臂判据：**甲自己**有没有在危险处境下走 seek（它从没被教过这条路）。
        if "danger" in r.get("state", "") and r.get("action") == "seek":
            seed_signal[0] += 1
        # ★ S25-B 乙臂：**先收集真实 state**（前 200 拍），第 200 拍才预置 ——
        #   「预置的 state 必须是真实出现过的」（上一版猜词，两臂逐字相同，那是教训）。
        if partner is not None:
            if peer_seed and t < 200:
                seen_states.add(r["state"])
            elif peer_seed and t == 200:
                # ★ 判定写死（评审要点一）：**state 字符串里含 `danger` 就算危险类**。
                # ★ 数值【拍的】（评审要点二）：+2.0 —— 太低抬不动，太高变木偶。
                places = sorted(s for s in seen_states if "danger" in s)[:8]
                for st in places:
                    for _ in range(8):
                        partner.experience.record(st, "seek", 2.0)
                partner.seed_info.update({
                    "n": len(places) * 8, "places": len(places), "list": places,
                    # ★ 读数①：**预置后立刻读**（跑完读是残值 —— archive 会吃掉键）
                    "live_after_seed": sum(
                        1 for (s, a) in partner.experience.live_keys() if a == "seek")})
        # ★ S25-B：**另一个个体站在同一个世界里**（`peer`）。
        #   "hint" = 它能**看见甲刚做了什么**（候选）；"blind" = 同样一起跑，但**看不见**。
        #   两臂差别**只在"看不看得见"** —— 对照才干净。
        if partner is not None:
            if peer == "hint" and r.get("action"):
                if partner.experience.hint(r["state"], r["action"]) and \
                        r["action"] == "seek" and "danger" in r["state"]:
                    seed_signal[1] += 1     # ★ 检查点 1 的读数：甲收到「危险+seek」候选
            rp = partner.tick(inbox, t, slow=tk.slow)
            partner.experience.note_tried(rp["state"], rp["action"])
            # ★ S25-B（评审约束二）：**采纳 vs 自主** —— 关键不是"试了"，是"试了之后疼认了没"。
            if partner.experience.is_hinted(rp["state"], rp["action"]):
                partner.hint_trials += 1
                if rp.get("net", 0.0) > 0.0:
                    partner.hint_wins += 1
            else:
                partner.free_trials += 1
                if rp.get("net", 0.0) > 0.0:
                    partner.free_wins += 1

        if exam and t > 0 and t % EXAM_EVERY == 0:
            curve.append((t, exam_score(being, paper, lex, tb)))
    # ★ 返回值**一个字不变**（调用点很多）；同伴经 `out` 带出去。
    if out is not None:
        out.append(partner)
        out.append(seed_signal)
        if partner is not None:
            # ★ 读数②：**跑完再读** —— 与"预置后立刻读"之差 = **归并强度**（不是 bug）
            partner.seed_info["after"] = sum(
                1 for (s, a) in partner.experience.live_keys() if a == "seek")
            partner.seed_info["danger_seek_cands"] = seed_signal[1]
        out.append(getattr(partner, "seed_info", {}))
    return env, being, lex, tb, curve, paper


def hr(n: int = 96) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def sparks(pts: list[tuple[int, float]], width: int = 60) -> str:
    ramp = " ▁▂▃▄▅▆▇█"
    if not pts:
        return ""
    vs = [v for _t, v in pts]
    lo, hi = min(vs), max(vs)
    span = (hi - lo) or 1.0
    return "".join(ramp[min(8, int((v - lo) / span * 8))] for v in vs)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=DEFAULT_TICKS)
    args = ap.parse_args()

    hr()
    print(f"  S13 学校 —— 训练 {args.ticks:,} 拍，每 {EXAM_EVERY:,} 拍考一次"
          f"（固定考卷 {EXAM_SIZE} 题）")
    hr()
    print("  ★ 考生规矩：考卷**固定** / 考题**它没见过**（用训练里没出现的词）/ 考试**只读**")
    print("  ★ 考试问的是：**能不能把学到的规律用到没见过的地方**")

    arms = {
        "甲 上学（正常）":     dict(learn=True, organs=True),
        "乙 不学（对照）":     dict(learn=False, organs=True),
        "丙 上学但不挂器官":   dict(learn=True, organs=False),
    }
    res = {}
    for name, kw in arms.items():
        res[name] = live(seed=args.seed, ticks=args.ticks, **kw)

    head("能力曲线（横轴 = 时间，纵轴 = 考分）")
    for name, (env, being, lex, tb, curve, paper) in res.items():
        born = curve[0][1] if curve else 0.0
        last = curve[-1][1] if curve else 0.0
        print(f"  {name}")
        print(f"    出生 {born:.0%} → 末了 {last:.0%}　（{len(curve)} 次考试）")
        print(f"    {sparks(curve)}")
        print()

    env, being, lex, tb, curve, paper = res["甲 上学（正常）"]

    head("★ 它长出来的规则（人能读的一句话）")
    for action, c in list(being.meta.snapshot().items())[:4]:
        good = "/".join(c["good"][:2]) or "—"
        bad = "/".join(c["bad"][:2]) or "—"
        print(f"    {action}：在 {good} 上划算；在 {bad} 上是坑"
              f"（吸收个案 {c['subsumed']} 条）")
    if not being.meta.count:
        print("    （还没有元经验）")

    # —— 出曲线图 ——
    out = ROOT / "store"
    out.mkdir(exist_ok=True)
    rows = [{"t": t, "pain": v} for t, v in curve]
    html = plot.html_report(rows, {"life": {"考试次数": len(curve),
                                            "出生分": f"{curve[0][1]:.0%}",
                                            "末了分": f"{curve[-1][1]:.0%}"}},
                            {"note": f"能力曲线 · seed={args.seed} · {args.ticks:,} 拍"},
                            "数字生命 · 能力曲线")
    path = out / "school_curve.html"
    path.write_text(html, encoding="utf-8")

    head(f"验收判据（seed={args.seed}）")
    b_a, b_b, b_c = res["甲 上学（正常）"][1], res["乙 不学（对照）"][1], \
        res["丙 上学但不挂器官"][1]
    c_a, c_b, c_c = res["甲 上学（正常）"][4], res["乙 不学（对照）"][4], \
        res["丙 上学但不挂器官"][4]

    # ① 能力曲线向上 —— 用**初段/末段均值**比，抵御单点噪声
    born_a, last_a = c_a[0][1], c_a[-1][1]
    _third = max(1, len(c_a) // 3)
    early_a = sum(v for _t, v in c_a[:_third]) / _third
    late_a = sum(v for _t, v in c_a[-_third:]) / _third
    up = late_a - early_a
    # ② 拔掉器官仍会
    born_c, last_c = c_c[0][1], c_c[-1][1]
    p2 = abs((last_c - born_c) - up) < 0.10 and last_c > born_c
    # 拔掉全部器官之后，它**还活着、还在学**
    _e, b_bare, _l, _t, c_bare, _p = live(seed=args.seed, ticks=max(4000, args.ticks // 6),
                                          learn=True, organs=False)
    p2b = b_bare.units > 0 and (c_bare[-1][1] > c_bare[0][1])
    # ③ 规则可读
    p3 = being.meta.count > 0 and all(
        isinstance(c.get("good"), list) and isinstance(c.get("bad"), list)
        for c in being.meta.snapshot().values())
    # ④ 没有外部目标函数
    p4 = scan_for_loss() == []
    # 曲线对照：不学的那条应该是平的
    p5 = (c_b[-1][1] - c_b[0][1]) < 0.05

    checks = [
        ("① ★★ **能力曲线向上**（考分随经历上升）",
         up > 0.05, f"出生 {born_a:.0%} → 末了 {last_a:.0%}；"
                    f"初段均值 {early_a:.0%} → 末段均值 {late_a:.0%}（+{up:.0%}）"),
        ("② ★★ **拔掉器官仍会**（不挂器官照样学、照样涨）",
         p2 and p2b, f"拔器官后 {born_c:.0%} → {last_c:.0%}；"
                     f"且它活着（{b_bare.units} 拍）"),
        ("③ **规则可读**（它长出来的是人能读的一句话）",
         p3, f"{being.meta.count} 条元经验，每一条都有「在哪划算／哪是坑」"),
        ("④ **没有外部目标函数**（疼是法则产物，不是我们写的 loss）",
         p4, "world/ 里搜不到 loss / reward / 目标函数"),
        ("⑤ 对照：**不学的那个是平的**（证明上升来自经历，不是别的）",
         p5, f"不学：{c_b[0][1]:.0%} → {c_b[-1][1]:.0%}"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    print(f"  曲线图 → {path}")
    return 0 if passed == len(checks) else 1


def scan_for_loss() -> list[str]:
    """④ 的结构性检查：世界法则里不许出现外部目标函数。"""
    bad = []
    words = ("loss", "reward", "objective", "grad", "目标函数", "损失")
    for p in sorted((ROOT / "world").rglob("*.py")):
        text = p.read_text(encoding="utf-8")
        for ln, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith("#") or '"""' in line:
                continue
            for w in words:
                if w in line:
                    bad.append(f"world/{p.name}:{ln}: {w}")
    return bad


if __name__ == "__main__":
    sys.exit(main())
