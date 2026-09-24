# -*- coding: utf-8 -*-
"""
最小生命个体 —— 验证「疼 → 改 → 不疼」进化闭环本身是否成立。

不依赖现有 28 章规格，从零写，只对齐《认知总纲》里钉死的「疼的定义」：

  疼 = 规则 A 的「不可逆后果」信号，不改参数，只改通路账。
  - 来源：环境给的（饿了没吃到），不是我们写死的目标函数
  - 改了就不疼 / 没改一直疼 / 改错了更疼
  - 急疼递减成反射 / 慢疼递增逼策略
  - 上有顶、下有底、中间能转移

个体 = 驱力(会饿) + 动作(抢/找/躲) + 疼(越界即疼) + 通路账(改了没)
环境 = 有限资源池，动作之间收益有真实梯度，疼有指向性 → 个体能学会"哪个动作好"
"""

from __future__ import annotations
import random


# ---------------------------------------------------------------------------
# 环境：稀缺资源（规则 A 的「稀缺」）
# ---------------------------------------------------------------------------
class World:
    """资源有限、会随个体取用而减少、缓慢回补的世界。

    关键是：不同动作拿资源的方式不同，让疼有「指向性」——
    选错动作 → 更饿 → 更疼 → 降权更狠 → 个体学会避开差动作。
    """

    def __init__(self, seed: int | None = None, resource: float = 30.0):
        self.rng = random.Random(seed)
        self.resource = resource          # 存量资源（grab 抢这个）
        self.regrow = 6.0                 # 每 tick 回补（seek 吃这个稳定流量）
        self.cap = 30.0                   # 存量上限（稀缺）

    def step(self):
        self.resource = min(self.cap, self.resource + self.regrow)

    def grab(self, amount: float) -> float:
        """抢：吃存量。资源充足时能抢到，枯竭时抢不到（赌博）。"""
        got = min(amount, self.resource)
        self.resource -= got
        return got

    def forage(self) -> float:
        """找：吃回补流量。稳定，是「可持续活路」——学会 seek 就能活。"""
        return 6.0   # 稳定进账，足够养活一个个体（净 +3）


# ---------------------------------------------------------------------------
# 动作（收益有真实梯度，疼才有指向性）
# ---------------------------------------------------------------------------
# 三个动作的「稳定收益」有明确梯度：
#   seek：稳定中等收益（最优解——够吃、不亏）
#   grab：资源充足时暴利，资源枯竭时血本无归（赌博，有时最优有时最差）
#   hide：几乎不耗能但也不进账（保命，长期会饿）
ACTIONS = {
    "seek": {"gain": 6.0,  "cost": 3.0},   # 找：吃稳定流量，净 +3（可持续活路）
    "grab": {"gain": 10.0, "cost": 3.0},   # 抢：吃存量，净 +7（足时）或 -3（枯竭时）
    "hide": {"gain": 0.0,  "cost": 2.5},   # 躲：净 -2.5（必饿，逼它别躲）
}


# ---------------------------------------------------------------------------
# 个体
# ---------------------------------------------------------------------------
class Agent:
    """一个最小生命：有驱力(会饿)，会用动作获取资源，会疼，会改通路账。"""

    def __init__(self, name: str, seed: int | None = None):
        self.name = name
        self.rng = random.Random(seed)

        # 驱力
        self.energy = 20.0              # 出生即饿（低于下限，起步就要学会觅食）
        self.energy_min = 30.0        # 低于 = 饿 = 疼
        self.energy_max = 1000.0      # 上限极高：让「活得好的」持续涨、和「不会的」拉开差距

        # 通路账：每个动作一个权重（改了没改 = 权重升降）
        self.routes = {a: 1.0 for a in ACTIONS}   # 冷启动：均等，无经历

        # ---- 经验账本（新增：数据多了 → 总结成经验）----
        # 经验 = 从一段经历里抽象出来的结论，独立于即时权重
        # 每条经验：{动作: (成功次数, 失败次数, 累计收益)}
        self.experiences = {}      # 最终沉淀下来的经验（周期性总结写入）
        self.raw_tally = {a: {"ok": 0, "bad": 0, "gain": 0.0} for a in ACTIONS}  # 正在积累的经历统计

        # 疼的追踪
        self.pain_level = 0.0
        self.last_action = None

        # 统计
        self.total_pain = 0.0
        self.history = []          # 完整经历（供观察，最终会被"总结"压缩）

    def pain(self) -> float:
        """越界即疼：能量低于下限，疼 = 缺口（有强度梯度）。"""
        return max(0.0, self.energy_min - self.energy)

    def choose(self) -> str:
        """按通路账权重软选择动作。"""
        names = list(self.routes.keys())
        weights = [self.routes[a] for a in names]
        return self.rng.choices(names, weights=weights, k=1)[0]

    def act(self, world: World):
        action = self.choose()
        spec = ACTIONS[action]

        # 执行动作拿资源
        if action == "grab":
            got = world.grab(spec["gain"])       # 抢存量：资源枯竭时抢不到
        elif action == "seek":
            got = world.forage()                 # 找流量：稳定但有限
        else:  # hide
            got = 0.0

        # 能量结算
        prev_energy = self.energy
        self.energy += got - spec["cost"]
        self.energy = max(0.0, min(self.energy_max, self.energy))
        delta = self.energy - prev_energy   # 这一步做对没（能量升还是降）

        # ---- 疼 ----
        p = self.pain()

        # ---- 改通路账：疼跟着「这一步做对了没」走（用 Δenergy，不是能量绝对值）----
        # 核心：动作好不好，看它让能量「升了还是降了」，而不是看「现在饿不饿」。
        # 能量升了 → 这一步做对了 → 升权；能量降了 → 做错了 → 降权。
        if delta > 0:
            # 做对了：能量升了 → 巩固这个动作（升得越多奖励越强）
            self.routes[action] = min(10.0, self.routes[action] + 0.3 * min(1.0, delta / 5.0))
            self.raw_tally[action]["ok"] += 1
            self.raw_tally[action]["gain"] += delta
        elif delta < 0:
            # 做错了：能量降了 → 惩罚这个动作（降得越多惩罚越狠）
            self.routes[action] = max(0.01, self.routes[action] * (1.0 - 0.3 * min(1.0, -delta / 8.0)))
            self.raw_tally[action]["bad"] += 1
            self.raw_tally[action]["gain"] += delta
        # delta == 0：无变化，不动（不给反馈，避免盲目升权）
        if p > 0:
            self.total_pain += p

        self.pain_level = p
        self.last_action = action
        self.history.append((action, round(self.energy, 2), round(p, 2)))

        return action, got, p

    # ---- 总结：把一段经历抽象成经验（路线 A 的核心）----
    def summarize(self):
        """周期性地把「即时经历统计」抽象成「经验」，然后清空原始经历。

        这是「数据多了 → 总结 → 经验替代碎经历」的落点：
        个体不是存下每一件事，是把它们提炼成一条可复用的结论。
        """
        for a in ACTIONS:
            t = self.raw_tally[a]
            total = t["ok"] + t["bad"]
            if total == 0:
                continue  # 这段没经历到这个动作，不产生经验
            success_rate = t["ok"] / total
            avg_gain = t["gain"] / total
            # 经验：这个动作「成功率」和「平均收益」，够不够格成为经验看样本量
            if total >= 5:   # 样本够多，才配抽象成经验（否则是噪声）
                self.experiences[a] = {
                    "samples": total,
                    "success_rate": round(success_rate, 3),
                    "avg_gain": round(avg_gain, 3),
                }
        # 经历被消化成经验后，清空原始统计（个体是消化器不是存储罐）
        self.raw_tally = {a: {"ok": 0, "bad": 0, "gain": 0.0} for a in ACTIONS}
        return self.experiences

    def best_experience(self) -> str | None:
        """从已沉淀的经验里，选出「最靠谱」的动作（成功率高优先，其次平均收益）。

        这是「经验反过来指导行动」的入口——比即时权重更「抽象」的决策依据。
        """
        if not self.experiences:
            return None
        # 成功率高优先，成功率相近时看平均收益
        return max(self.experiences, key=lambda a: (
            self.experiences[a]["success_rate"],
            self.experiences[a]["avg_gain"],
        ))


# ---------------------------------------------------------------------------
# 主循环
# ---------------------------------------------------------------------------
def run(n_agents: int = 3, ticks: int = 500, seed: int = 42, summarize_every: int = 50):
    world = World(seed=seed, resource=5.0)   # 初始存量极低，个体起步就饿，逼出竞争
    agents = [Agent(f"a{i}", seed=seed + i) for i in range(n_agents)]

    # 记录每次总结的经验快照，供观察「经验怎么一层层长出来」
    snapshots = {a.name: [] for a in agents}

    for t in range(ticks):
        world.step()
        for a in agents:
            a.act(world)

        # 周期性：个体把这段经历总结成经验
        if (t + 1) % summarize_every == 0:
            for a in agents:
                a.summarize()
                snapshots[a.name].append((t + 1, dict(a.experiences)))

    return world, agents, snapshots


def report(agents, ticks, snapshots=None):
    print(f"=== 最小生命个体 · 进化闭环验证（{ticks} tick）===\n")
    print(f"{'个体':<6}{'最终能量':>8}{'累计疼':>8}{'动作权重分布':>44}")
    for a in agents:
        total = sum(a.routes.values())
        dist = ", ".join(f"{k}={v/total:.2f}" for k, v in sorted(a.routes.items(), key=lambda x: -x[1]))
        print(f"{a.name:<6}{a.energy:>8.1f}{a.total_pain:>8.1f}  {dist}")

    # ---- 经验沉淀过程（路线 A 的核心展示）----
    print(f"\n--- 经验沉淀过程（每 50 tick 总结一次，展示「数据多了 → 抽象出经验」）---")
    for a in agents:
        print(f"\n  个体 {a.name} 的经验如何一层层长出来：")
        if snapshots and snapshots[a.name]:
            for tick, exps in snapshots[a.name]:
                if not exps:
                    print(f"    tick {tick:>4}: （样本不足，还没抽象出经验）")
                    continue
                parts = []
                for act, e in sorted(exps.items(), key=lambda x: -x[1]["success_rate"]):
                    parts.append(f"{act}(成功率{e['success_rate']:.2f}/均益{e['avg_gain']:+.1f}/n{e['samples']})")
                print(f"    tick {tick:>4}: " + "  ".join(parts))
        # 最终经验选出的最优动作
        best = a.best_experience()
        if best:
            print(f"    → 最终经验判定「最优动作」= {best}")
        else:
            print(f"    → 尚未形成经验")


if __name__ == "__main__":
    world, agents, snapshots = run(n_agents=3, ticks=500, seed=42)
    report(agents, ticks=500, snapshots=snapshots)
