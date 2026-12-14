# S72 把「随机 broken」钉成正式世界法则

日期：2026-09-26
改动：`world/environment.py`（新增随机 broken 法则，**默认关**）

## 一、为什么先做这一步（评审的顺序）

评审说：「**先固化世界，再动机制** —— 不固化世界，机制侧测试的结果不可信。」
同意。S71 的「随机 broken」只在探针里 monkeypatch，不是稳定可复现的世界。

## 二、做法

```python
# world/environment.py
BROKEN_ACTIONS: tuple[str, ...] = ("grab",)     # 哪些动作会被随机打断

class Environment:
    def __init__(...):
        # ★ 独立子熵流 —— 不扰动主轨迹（`Rand.child` 的纪律）
        self.broken_rng = rng.child("broken") if rng is not None else None
        self.broken_hits = 0
        self.broken_rate = 0.0        # 0.0 = 关 → 不抽签 → 逐字不变

    def take(self, action):
        if action in PHASES[self.phase].get("broken", ()):
            return 0.0, self.mod_for(action)          # ① 法则换档（**周期**）
        # ★★ S72：② **逐拍掷骰**（不可由 `t` 预测）
        if self.broken_rate > 0.0 and action in BROKEN_ACTIONS and self.broken_rng is not None:
            if self.broken_rng.random() < self.broken_rate:
                self.broken_hits += 1
                return 0.0, self.mod_for(action)
        ...
```

★ **两条并列，但性质完全不同**（这是这一轮的要害）：

| | 机制 | 可由 `t` 预测？ | 算条件吗 |
|---|---|---|---|
| ① `PHASES[...]["broken"]` | 法则换档（**周期**） | ✓ 能 | ✗ **不算**（是时间的伪装）|
| ② `self.broken_rate` | **逐拍掷骰**（随机） | ✗ 不能 | ★ **算**（S71 证的）|

★ 关键设计：**独立子流** `rng.child("broken")` —— 否则「每拍多掷一次骰」
会改掉主轨迹，同 seed 的对照实验当场失效（`core/rand.py` 的纪律）。

## 三、验证

| 检验 | 结果 |
|---|---|
| **默认关**（`broken_rate=0.0`） | hide 个案 **534**、第一层叶子 **2**、`broken_hits=0` → ★ **逐字不变** ✓ |
| **开着**（0.3） | 双峰串 **144**（探针 146）、\|低簇窗口内 − 高簇窗口内\| 平均差 **0.005**（探针 0.006）→ ★ **复现** ✓ |

（144 vs 146：正式法则用 `rng.child("broken")`，探针用 `Rand(999)` —— 不同随机流，统计等价。）

**全台回归**：
- `live.py` **6/6 ✓**（含「同 seed 逐字复现」）
- `reflex.py`（poison 台）**9/9 ✓**（含「同 seed 逐字复现」）

## 四、待办（按评审的顺序，下一步是机制侧）

评审建议机制侧做三件事：
1. 决策时除了 `mean`，也算 `min(ok,bad)/(ok+bad)`；
2. 超过阈值 → 标「不一致」；
3. 不一致时走三条路之一（探索 / 谨慎 / 不知道）。

★ 但评审对第 3 步有一条我认为**对**的约束：
> 「第 3 步不该由你设计。按你自己的原则：**这本身也是经验，该由疼裁决**。
> 所以第 3 步不是『设计三条路』，是『**把三条路放进策略池，让它自己长**』。」

★ 评审还提前指了一个坑（我要记住）：
> 「探索本身可能改变状态 —— 探索去了新情境，那里没有双峰。
> 这意味『探索』的账本和『行为』的账本可能不同。
> 但要小心：**不要重复策略层的错** —— 如果探索的差异太小，也会学不动。」
