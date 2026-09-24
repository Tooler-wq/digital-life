# -*- coding: utf-8 -*-
"""
最小「经验 → 元经验」质变引擎 —— 验证《认知总纲》§5.1.1。

命题（总纲 §5.1.1）：
  一个经验单独看永远「像是对的」（a0 的「grab 最优」在它经历过的环境里确实对），
  只有在新情境下失效、被打脸，才知道它「在什么条件下成立」。
  这个「失效条件」不是凭空悟出来的，是「旧经验被打脸」这个后果里长出来的。

四个最小要件（缺一即无法质变）：
  ① 情境   —— 环境有 rich / lean 两态，个体动作前看得见（World.mode）。这是打脸的物理前提：
              环境同质 → 经验永不失效 → 永远打不了脸 → 元经验无从生长。
  ② 条件经验 —— 经验键 = (情境, 动作)；「总是」键 = 无条件的偏经验（= a0 的处境）。
  ③ 打脸   —— 按「总是」经验选的动作，实测 Δenergy < 0 → 记一笔，并写下当时的情境。
  ④ 归并   —— 同一动作在两个情境的均益「异号」→ 合成一条元经验，那些具体个案退役。
              质变标志：1 条替换 N 条，不是把一个桶堆到 N 条。

四臂对照（2×2 + 归并开关）：
  甲 rich_only      环境恒定      + 会条件化 + 归并   → 没打脸，长不出元经验
  乙 flip           环境两段翻转   + 会条件化 + 归并   → 被打脸 → 质变
  丙 flip_no_merge  环境两段翻转   + 会条件化 − 归并   → 行为对，但结构上无质变
  丁 flip_blind     环境两段翻转   − 条件化   + 归并   → 打脸上百次仍长不出元经验

零模型、纯 CPU、纯标准库。同 seed 逐字可复现。
"""

from __future__ import annotations

import random
import sys

try:                       # Windows 控制台默认 GBK，中文会炸
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


# ---------------------------------------------------------------------------
# 规则 A：环境法则（写死的，不是经历）
# ---------------------------------------------------------------------------
# 三段环境参数。注意「情境标签」与「环境参数」是两回事：
#   rich_tap 与 rich_stock 的 mode 都是 rich —— 同一个情境，经验可迁移（这就是质变的价值）。
PHASES = {
    "rich_tap":   {"regrow": 12.0, "forage": 6.0},   # 存量足 + 流量足：grab 最优，seek 也能活
    "lean":       {"regrow": 0.0,  "forage": 6.0},   # 存量枯竭：grab 变坑，seek 是活路
    "rich_stock": {"regrow": 12.0, "forage": 0.0},   # 只有存量：唯 grab 能活，seek 变坑
}
# ⚠️ 回补必须 > 抢食量（10），否则「rich 情境」会被个体自己抢空 ——
#    情境就会由**行为**决定而不是由**环境法则**决定，实验对照立刻失效。
#    （第一版 regrow=8 < grab=10，rich 段 t=39 就自己塌成 lean，已修）

ACTIONS = {
    "seek": {"kind": "flow",  "cost": 3.0},                  # 找：吃流量
    "grab": {"kind": "stock", "amount": 10.0, "cost": 3.0},  # 抢：吃存量（足则暴利，枯则血本无归）
    "hide": {"kind": "none",  "cost": 2.5},                  # 躲：不进账
}

METABOLISM = 1.5          # 基础代谢：活着就要持续进食，避免「吃饱即无反馈」
GRAB_ENOUGH = 10.0        # 存量 ≥ 此值 → 看得见的情境是 rich（且 grab 真能抢到 10）
CAP = 30.0
ENERGY_MIN = 30.0         # 低于 = 饿 = 疼（疼有强度梯度）
ENERGY_MAX = 60.0         # 中间水平：既不会长期饱和（无反馈），也不会一秒饿死

# 决策权重：均益 → 软选择权重
W_UNKNOWN = 0.6           # 没试过 → 要探索
W_BAD = 0.0               # 试过且不划算 → 彻底不再选（无条件经验的刚性：一票否决就是否掉了）
W_BASE = 0.6


class World:
    """稀缺资源 + 会翻转的情境。"""

    def __init__(self, seed: int | None = None, phase: str = "rich_tap"):
        self.rng = random.Random(seed)
        self.phase = phase
        self.resource = CAP

    # -- 情境（个体看得见的刺激；是环境事实，不是我们写的答案表）
    @property
    def mode(self) -> str:
        return "rich" if self.resource >= GRAB_ENOUGH else "lean"

    @property
    def regrow(self) -> float:
        return PHASES[self.phase]["regrow"]

    def step(self) -> None:
        if self.phase == "lean":
            self.resource = 0.0        # 枯竭期：存量归零且不回升（规则 A）
            # ⚠️ 不能用「很小的回补」代替 —— 600 tick × 0.3 = 180 > 阈值，
            #    枯竭期会自己慢慢攒回 rich，情境又由历史长度而不是法则决定。
            return
        self.resource = max(0.0, min(CAP, self.resource + self.regrow + self.rng.uniform(-0.2, 0.2)))

    def enter(self, phase: str) -> None:
        """环境翻转：法则换档 + 当下的存量随之骤变。"""
        self.phase = phase
        self.resource = CAP if phase != "lean" else 0.0

    # -- 动作接口
    def grab(self, amount: float) -> float:
        got = min(amount, self.resource)
        self.resource -= got
        return got

    def forage(self) -> float:
        return PHASES[self.phase]["forage"]


class Agent:
    """一个最小生命：有驱力、会疼、会记个案、会被打脸、会把个案归并成元经验。"""

    def __init__(self, name: str, seed: int | None = None,
                 merge_on: bool = True, condition_blind: bool = False):
        self.name = name
        self.rng = random.Random(seed)
        self.merge_on = merge_on
        self.condition_blind = condition_blind   # 拔掉「经验带条件」这个能力

        # 驱力
        self.energy = 20.0                       # 出生即饿（< ENERGY_MIN）

        # 通路账（§5.4 ④ 疼改通路，保留 minimal_life 的原机制）
        self.routes = {a: 1.0 for a in ACTIONS}

        # 经验账本
        self.cases: dict[tuple[str, str], dict] = {}   # (情境, 动作) → 个案统计
        self.meta: dict[str, dict] = {}                # 动作 → 元经验（分情境的结论表）
        self.retired: list[tuple] = []                 # 退役个案（被元经验替换）

        # 打脸
        self.punches = 0
        self.punch_always = 0
        self.meta_punches = 0
        self.punch_log: list[tuple] = []
        self.merge_log: list[tuple] = []

        # 统计
        self.total_pain = 0.0
        self.pains: list[tuple[int, float]] = []
        self.acts: list[tuple] = []
        self.meta_used = 0

    # ---- 经验视图：更具体的视图优先（元经验 > 情境个案 > 「总是」个案）----
    @staticmethod
    def _mean(stat: dict) -> float:
        n = stat["ok"] + stat["bad"]
        return stat["gain"] / n if n else 0.0

    def _view(self, cond: str, action: str):
        if not self.condition_blind:
            m = self.meta.get(action)
            if m and cond in m["per_cond"]:
                return self._mean(m["per_cond"][cond]), "meta"
            c = self.cases.get((cond, action))
            if c is not None:
                return self._mean(c), "cond"
        c = self.cases.get(("总是", action))
        if c is not None:
            return self._mean(c), "always"
        return None, None

    def choose(self, cond: str):
        weights, srcs = {}, {}
        for a in ACTIONS:
            mean, src = self._view(cond, a)
            if mean is None:
                w = W_UNKNOWN
            elif mean <= 0.0:
                w = W_BAD
            else:
                w = W_BASE + mean
            weights[a] = w
            srcs[a] = src
        names = list(ACTIONS)
        if sum(weights.values()) <= 0.0:
            action = self.rng.choice(names)          # 全拉黑的极端情况：不得已随机
        else:
            action = self.rng.choices(names, weights=[weights[a] for a in names], k=1)[0]
        expected = self._view(cond, action)[0]
        return action, srcs[action], expected

    # ---- 记账 ----
    def _note(self, cond: str, action: str, delta: float) -> None:
        if delta == 0.0:
            return          # 无后果的一次不算经历（能量封顶期的「空活」不进账本）
        k = (cond, action)
        c = self.cases.setdefault(k, {"ok": 0, "bad": 0, "gain": 0.0})
        if delta > 0:
            c["ok"] += 1
        elif delta < 0:
            c["bad"] += 1
        c["gain"] += delta

    # ---- 归并：个案 → 元经验（质变发生地）----
    def _maybe_merge(self, action: str) -> None:
        if self.condition_blind:
            return
        by_cond = {}
        for (cond, a), c in self.cases.items():
            if a == action and cond != "总是" and (c["ok"] + c["bad"]) > 0:
                by_cond[cond] = c
        if len(by_cond) < 2:
            return                                   # 只有一个情境 → 条件还没分化
        means = {c: self._mean(s) for c, s in by_cond.items()}
        if not (min(means.values()) < 0.0 < max(means.values())):
            return                                   # 均益没异号 → 不是元经验的材料

        m = self.meta.get(action)
        if m is None:
            # 质变发生：无条件结论被「分情境的结论」取代
            m = {"per_cond": {}, "subsumed": 0, "obs": 0,
                 "revisions": 0, "last_signs": None, "retired_always": 0}
            self.meta[action] = m
            old = self.cases.pop(("总是", action), None)
            if old is not None:
                self.retired.append(("总是", action, dict(old)))
                m["retired_always"] = 1

        signs = tuple(sorted((c, means[c] > 0.0) for c in means))
        if m["last_signs"] is not None and signs != m["last_signs"]:
            m["revisions"] += 1                      # 元经验被打脸 → 条件被磨
        m["last_signs"] = signs

        sub = obs = 0
        for c, s in by_cond.items():
            self.cases.pop((c, action), None)
            tgt = m["per_cond"].setdefault(c, {"ok": 0, "bad": 0, "gain": 0.0})
            tgt["ok"] += s["ok"]
            tgt["bad"] += s["bad"]
            tgt["gain"] += s["gain"]
            sub += 1
            obs += s["ok"] + s["bad"]
            self.retired.append((c, action, dict(s)))
        m["subsumed"] += sub
        m["obs"] += obs
        self.merge_log.append((action, {c: round(means[c], 2) for c in means}, sub, obs, m["revisions"]))

    # ---- 一拍 ----
    def act(self, world: World, t: int) -> None:
        cond = world.mode
        action, basis, expected = self.choose(cond)
        spec = ACTIONS[action]

        prev = self.energy
        if spec["kind"] == "stock":
            got = world.grab(spec["amount"])
        elif spec["kind"] == "flow":
            got = world.forage()
        else:
            got = 0.0
        net = got - spec["cost"] - METABOLISM          # 动作净收益：这一步的「后果」
        self.energy = max(0.0, min(ENERGY_MAX, prev + net))

        # ⚠️ 账本记的是 net，不是 energy 的实际变化 ——
        #    能量封顶/触底会把反馈归零（吃到饱 +0、饿到底 -0），负证据停止累积，学习停摆。
        #    这正是 minimal_life 踩过的坑③ 的同族：用「这一步做对没」记账，不用「余额变了多少」。

        # 疼（越界即疼，有强度梯度）
        pain = max(0.0, ENERGY_MIN - self.energy)
        self.total_pain += pain

        # 打脸：经验说「这么做有赚」（预期 > 0），实测却亏了
        if expected is not None and expected > 0.0 and net < 0.0:
            self.punches += 1
            if basis == "always":
                self.punch_always += 1
            if basis == "meta":
                self.meta_punches += 1
            self.punch_log.append((t, cond, action, round(expected, 2), round(net, 2), basis))

        # 记账：情境个案（条件化的原料）+ 「总是」个案（无条件的偏经验）
        self._note("总是", action, net)
        if not self.condition_blind:
            self._note(cond, action, net)

        # 通路账：疼跟着「这一步做对了没」走（§5.4 ④）
        if net > 0:
            self.routes[action] = min(10.0, self.routes[action] + 0.3 * min(1.0, net / 5.0))
        elif net < 0:
            self.routes[action] = max(0.01, self.routes[action] * (1.0 - 0.3 * min(1.0, -net / 8.0)))

        if basis == "meta":
            self.meta_used += 1
        if self.merge_on:
            self._maybe_merge(action)

        self.pains.append((t, pain))
        self.acts.append((t, cond, action, round(net, 2), basis,
                          expected is not None and expected > 0.0 and net < 0.0))


# ---------------------------------------------------------------------------
# 跑一臂
# ---------------------------------------------------------------------------
TICKS = 1200
FLIP_LEAN = 300      # rich → lean
FLIP_BACK = 900      # lean → rich（只有存量：唯 grab 能活）


def run(flip: bool = True, merge_on: bool = True, condition_blind: bool = False,
        seed: int = 42, ticks: int = TICKS):
    world = World(seed=seed)
    agent = Agent("个体", seed=seed, merge_on=merge_on, condition_blind=condition_blind)
    for t in range(ticks):
        if flip and t == FLIP_LEAN:
            world.enter("lean")
        elif flip and t == FLIP_BACK:
            world.enter("rich_stock")
        world.step()
        agent.act(world, t)
    return world, agent


def segment(t: int) -> str:
    if t < FLIP_LEAN:
        return "rich1"
    if t < FLIP_BACK:
        return "lean"
    return "rich2"


def stats(agent: Agent) -> dict:
    seg = {"rich1": [], "lean": [], "rich2": []}
    pain = {"rich1": 0.0, "lean": 0.0, "rich2": 0.0}
    for t, _cond, action, _delta, _basis, _p in agent.acts:
        seg[segment(t)].append(action)
    for t, p in agent.pains:
        pain[segment(t)] += p

    def share(name: str, action: str) -> float:
        rows = seg[name]
        return sum(1 for a in rows if a == action) / len(rows) if rows else 0.0

    return {
        "punches": agent.punches,
        "punches_lean": sum(1 for r in agent.punch_log if FLIP_LEAN <= r[0] < FLIP_BACK),
        "punches_rich2": sum(1 for r in agent.punch_log if r[0] >= FLIP_BACK),
        "punches_always": agent.punch_always,
        "meta_punches": agent.meta_punches,
        "meta": len(agent.meta),
        "subsumed": sum(m["subsumed"] for m in agent.meta.values()),
        "retired": len(agent.retired),
        "retired_always": sum(m["retired_always"] for m in agent.meta.values()),
        "meta_used": agent.meta_used,
        "revisions": sum(m["revisions"] for m in agent.meta.values()),
        "live_cases": len([k for k in agent.cases if k[0] != "总是"]),
        "pain_total": round(agent.total_pain, 1),
        "pain_rich1": round(pain["rich1"], 1),
        "pain_lean": round(pain["lean"], 1),
        "pain_rich2": round(pain["rich2"], 1),
        "grab_rich1": round(share("rich1", "grab"), 3),
        "seek_rich1": round(share("rich1", "seek"), 3),
        "grab_lean": round(share("lean", "grab"), 3),
        "seek_lean": round(share("lean", "seek"), 3),
        "grab_rich2": round(share("rich2", "grab"), 3),
        "energy_end": round(agent.energy, 1),
    }


ARMS = [
    ("甲 环境恒定",     dict(flip=False)),
    ("乙 环境翻转",     dict(flip=True)),
    ("丙 翻转·拔掉归并", dict(flip=True, merge_on=False)),
    ("丁 翻转·拔掉条件化", dict(flip=True, condition_blind=True)),
]


def verdicts(res: dict) -> list[tuple[str, bool]]:
    A, B, C, D = res["甲 环境恒定"], res["乙 环境翻转"], res["丙 翻转·拔掉归并"], res["丁 翻转·拔掉条件化"]
    return [
        ("P1 恒定环境：没打脸 → 长不出元经验",
         A["punches"] == 0 and A["meta"] == 0),
        ("P2 翻转环境：被打脸 → 质变（元经验≥1 且 1 替 N 且真被决策用上）",
         B["punches"] >= 1 and B["meta"] >= 1 and B["subsumed"] >= 2 and B["meta_used"] >= 1),
        ("P3 翻转环境：lean 段换路（grab≤5% 且 seek≥90%）",
         B["grab_lean"] <= 0.05 and B["seek_lean"] >= 0.90),
        ("P4 翻转环境：lean 段疼 << 拔掉条件化（改了→疼消退）",
         B["pain_lean"] * 2 < D["pain_lean"]),
        ("P5 回到 rich：带条件的经验走回 grab（≥50%）",
         B["grab_rich2"] >= 0.50),
        ("P6 拔掉条件化：lean 段打脸上百次仍在该避的地方继续踩（分不开情境）",
         D["punches"] >= 100 and D["grab_lean"] >= 0.30 and D["meta"] == 0),
        ("P7 拔掉条件化：回到 rich 拿不出笃定结论（半信半疑地摇摆）→ 一直挨饿",
         D["grab_rich2"] <= 0.75 and B["grab_rich2"] >= 0.85
         and D["pain_rich2"] > 1000 and D["pain_rich2"] > B["pain_rich2"] * 10 + 1000),
        ("P8 拔掉归并：行为仍对但无元经验（质变是可单独指认的结构事件）",
         C["meta"] == 0 and C["grab_lean"] <= 0.05 and C["grab_rich2"] >= 0.50),
        ("P9 恒定环境：全程以 grab 为主 (rich 下本就最优) 且终局没饿死",
         A["grab_rich1"] >= 0.50 and A["energy_end"] >= ENERGY_MIN),
    ]


def hr(n: int = 78) -> None:
    print("─" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def detail(res: dict, run_detail: dict) -> None:
    head("四臂读数（seed=42，1200 tick）")
    cols = ["punches", "meta", "subsumed", "retired_always", "meta_used", "revisions",
            "live_cases", "pain_lean", "pain_rich2", "grab_rich1", "grab_lean", "seek_lean", "grab_rich2"]
    print(f"{'臂':<22}" + "".join(f"{c:>14}" for c in cols))
    for name, _ in ARMS:
        r = res[name]
        print(f"{name:<22}" + "".join(f"{r[c]:>14}" for c in cols))

    for name in ("乙 环境翻转", "丁 翻转·拔掉条件化"):
        r, ag = run_detail[name]
        head(f"{name} · 打脸日志（前 6 条 + 后 2 条，共 {ag.punches} 条）")
        rows = ag.punch_log
        show = rows[:6] + ([] if len(rows) <= 8 else [("...", "", "", "", "", "")] + rows[-2:])
        print(f"{'tick':>6}{'情境':>8}{'动作':>8}{'经验预期':>12}{'实测净收益':>14}{'经验来源':>12}")
        for row in show:
            print(f"{row[0]:>6}{str(row[1]):>8}{str(row[2]):>8}{str(row[3]):>12}{str(row[4]):>14}{str(row[5]):>12}")

    head("乙 环境翻转 · 归并日志（个案 → 元经验）")
    ag = run_detail["乙 环境翻转"][1]
    if not ag.merge_log:
        print("  （无归并）")
    seen = set()
    for action, per_cond, sub, obs, rev in ag.merge_log:
        key = (action, tuple(sorted(per_cond.items())), rev)
        if key in seen:
            continue
        seen.add(key)
        conds = "  ".join(f"{c}={v:+.2f}" for c, v in per_cond.items())
        print(f"  {action:<6} 各情境均益：{conds}   ← 吸收个案 {sub} 条 / 观测 {obs} 次 / 修订 r{rev}")

    head("乙 环境翻转 · 最终元经验")
    for action, m in ag.meta.items():
        conds = "  ".join(f"{c}={Agent._mean(s):+.2f}" for c, s in m["per_cond"].items())
        good = [c for c, s in m["per_cond"].items() if Agent._mean(s) > 0]
        bad = [c for c, s in m["per_cond"].items() if Agent._mean(s) <= 0]
        print(f"  {action}：{conds}")
        print(f"       → 结论：在 {'/'.join(good) or '—'} 上划算；在 {'/'.join(bad) or '—'} 上是坑"
              f"（个案退役 {m['subsumed']} 条，无条件结论退役 {m['retired_always']} 条，修订 {m['revisions']} 次）")


def key_contrast(res: dict) -> None:
    B, C, D = res["乙 环境翻转"], res["丙 翻转·拔掉归并"], res["丁 翻转·拔掉条件化"]
    A = res["甲 环境恒定"]
    head("关键对照（同一具身体，唯一变量写在行首）")
    rows = [
        ("甲 环境不翻转",
         f"打脸 {A['punches']} 次 → 元经验 {A['meta']} 条：**没打脸，就长不出元经验**"),
        ("乙 有条件的经验+归并",
         f"lean 段只被打脸 {B['punches_lean']} 次就换路 → lean 段疼 {B['pain_lean']:.0f}"
         f" → 回 rich 笃定抢 grab {B['grab_rich2'] * 100:.1f}%"),
        ("丙 有条件但不归并",
         f"行为与乙逐字相同（lean 段打脸 {C['punches_lean']} = {B['punches_lean']} 次）"
         f" → 但元经验 {C['meta']} 条：**质变是可单独指认的结构事件，不是行为的同义反复**"),
        ("丁 无条件的经验",
         f"lean 段被打脸 {D['punches_lean']} 次仍 {D['grab_lean'] * 100:.1f}% 在坑里"
         f" → lean 段疼 {D['pain_lean']:.0f}（乙：{B['pain_lean']:.0f}）"
         f" → 回 rich 只有 {D['grab_rich2'] * 100:.1f}% 地摇摆"),
    ]
    for who, what in rows:
        print(f"  {who:<20}{what}")


def seed_table(all_res: dict) -> bool:
    head("多 seed 复现（每个 seed 都要满足 P1–P9）")
    seeds = sorted(all_res)
    names = [n for n, _ in ARMS]
    print(f"{'seed':>6}" + "".join(f"{n[:8]:>10}" for n in names) + f"{'判据':>10}")
    ok_all = True
    for s in seeds:
        res = all_res[s]
        vs = verdicts(res)
        ok = all(v for _, v in vs)
        ok_all = ok_all and ok
        marks = "  ".join(f"{res[n]['meta']}/{res[n]['punches']}" for n in names)
        print(f"{s:>6}   {marks:<34}{'PASS' if ok else 'FAIL':>10}")
    print()
    print("  格内 = 元经验条数 / 打脸次数")
    return ok_all


def main() -> int:
    seed = 42
    res, run_detail = {}, {}
    for name, kw in ARMS:
        world, agent = run(seed=seed, **kw)
        res[name] = stats(agent)
        run_detail[name] = (res[name], agent)

    hr()
    print("  最小「经验 → 元经验」质变引擎 · 验证《认知总纲》§5.1.1")
    hr()
    print("  规则 A（环境法则，写死）：净收益 = 拿到 − 动作成本 − 基础代谢 1.5")
    print("    rich_tap   (0–300)    存量足+流量足 → grab 净 +5.5   seek 净 +1.5   hide 净 −4.0")
    print("    lean       (300–900)  存量枯竭      → grab 净 −4.2   seek 净 +1.5   hide 净 −4.0")
    print("    rich_stock (900–1200) 只有存量      → grab 净 +5.5   seek 净 −4.5   hide 净 −4.0")
    print("  情境（个体看得见）：rich = 存量≥10；lean = 存量<10")
    print("  同一情境两种法则（rich_tap / rich_stock）→ 经验可迁移，这正是质变的价值")

    detail(res, run_detail)

    key_contrast(res)

    head("验收判据（seed=42）")
    vs = verdicts(res)
    for text, ok in vs:
        print(f"  {'✓' if ok else '✗'}  {text}")

    all_res = {s: {n: stats(run(seed=s, **kw)[1]) for n, kw in ARMS}
               for s in (1, 7, 42, 99, 123)}
    ok_all = seed_table(all_res)

    # 可复现性：同 seed 两次逐字一致
    a = str([(n, stats(run(seed=42, **kw)[1])) for n, kw in ARMS])
    b = str([(n, stats(run(seed=42, **kw)[1])) for n, kw in ARMS])
    same = a == b
    head("可复现 & 汇总")
    print(f"  {'✓' if same else '✗'}  P10 同 seed 两次运行逐字一致")
    print(f"  {'✓' if ok_all else '✗'}  P11 5 个 seed 全部满足 P1–P9")
    passed = sum(1 for _, v in vs if v) + int(same) + int(ok_all)
    total = len(vs) + 2
    print()
    print(f"  判据合计：{passed} / {total} ✓")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
