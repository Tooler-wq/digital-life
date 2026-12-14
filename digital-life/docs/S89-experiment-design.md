# S89 实验设计：元认知涌现

**依据**：`docs/S89-audit.md`（HEAD `77fd4d4`）
**状态**：设计已定，**未实施**。实施前必须先过第八节的三项小规模验证。
**总原则**：只做两件"加"的事——加一本观测用的旁路账、加三个动作词汇；
其余全部是"减"的——关掉人工元认知。**不新增元认知模块。**

---

## 一、不可越界清单

以下每条都对应审计里的具体行号，实施时逐条对照：

| 禁止 | 对应 |
|---|---|
| 不得把账本统计量（n/mean/疼）写进 `state` 串 | 那等于人工置信度（审计 §9 缺口 2） |
| 不得给 `Nerves.choose` 加"不确定就探索"的分支 | 已有的人工规则要关，不能再加 |
| 不得在 `Being.tick` 里加"反思 / 自评 / 检查自己"的代码块 | SPEC 四.1 |
| 不得改 `Experience.record` 的签名与语义 | 用户约束：保留原始账本语义与历史兼容 |
| 不得改 `Environment.take` 的返回值结构 | 同上 |
| 不得删改 S1–S88 的台子与 `docs/` | SPEC 十 |
| 不得用测试集结果回头调参 | SPEC 七 |

**唯一允许改内核的地方**：`Nerves.choose` 加三个布尔开关（默认为现状 True）。这不是改行为，是让行为可关。

---

## 二、四组定义（差异必须可审计）

四组共用 `school.live()`，共用同一任务分布、同一 seed 集、同一预算。
差异**只由 `S89Config` 控制**，构造时写进结果 JSON 的 `config` 字段。

```python
@dataclass(frozen=True)
class S89Config:
    # 组别
    group: str                     # "A" | "B" | "C" | "D"
    # 第 1–3 条：D 组必须为 False，A/B/C 保持 True
    unknown_equal_weight: bool = True    # nerves.py:228-238
    sniff_base_boost: bool = True        # nerves.py:252-253
    downgrade_unstable: bool = True      # nerves.py:136-165
    # 第 4–11 条：全部保留（基础认知刻度）
    revalue_on: bool = True
    meta_on: bool = True
    reflex_on: bool = True
    # S89 新增
    predict_actions: bool = False        # 预测动作词汇
    info_ledger: bool = False            # 信息收益旁路账
```

| 组 | 1–3 条 | 4–11 条 | 预测动作 | 信息账 | 用途 |
|---|---|---|---|---|---|
| A 基础认知 | 开 | 开 | 关 | 关 | **S88 逐字不变**，作为基线 |
| B 人工监控 | 开 | 开 | 开 | 关 | 有完整预测记录，但监控靠人工规则 |
| C 完整人工辅助 | 开 | 开 | 开 | 开 | 性能上限，不作涌现证据 |
| D 涌现观察 | **关** | 开 | 开 | 开 | 唯一能宣称涌现的组 |

**为什么 B 组要开预测动作**：B 与 D 的差别必须只在"人工规则开关"上，
否则预测账本身的收益会被误记到规则头上。B = 人工规则 + 同样的预测账，
用来回答"同样的记录能力，配上人工规则能到多少"。

**B 组的人工监控规则具体是什么**（必须写死，否则不可复现）：

```
B1  预测账 mean > +0.3 且 n ≥ 10  → 视自己为"可靠"
B2  预测账 mean < −0.3 且 n ≥ 10  → 视自己为"不可靠"，强制 sniff
B3  环境相位切换后 500 拍内，无视预测账，一律 sniff
```

B1/B2 的 ±0.3 与 n≥10 是纯人工阈值，**只作对照，绝不进 D 组**。

**D 组关闭项的可审计性**：结果 JSON 必须带
`{"closed": ["unknown_equal_weight", "sniff_base_boost", "downgrade_unstable"]}`，
且每组必须额外跑**单项 ablation**（只关 1 条 / 只关 2 条），用于归因退化来源。

---

## 三、账本语义审计：信息获取的收益怎么记

### 3.1 原始语义（不动）

`Environment.take("sniff")` 返回 `(0.0, 0.0)`（`environment.py:396`），
`net_act = 0`，`Experience.record(state, "sniff", 0.0)` 记一笔零。

**这条保持原样。** 不改 `record`，不改 `take`，历史数据完全兼容。

### 3.2 为什么不能直接补记

若把嗅后 N 拍的收益加到 `sniff` 那一笔上，会同时破坏三件事：

1. **同一笔账记了两次**：后续动作已经各自记过，再加一遍就是重复计数。
2. **时间错位**：`record` 的契约是"这一拍的后果"，跨拍写入会让 `w`（干净证据计数）失真。
3. **历史不可比**：既往所有 `sniff` 账都是 0，混入新语义后 `mean` 不可比。

### 3.3 旁路账方案（`InfoLedger`）

新文件 `experiments/S89/info_ledger.py`，**独立于 `Experience`**，只写 JSONL，不参与 A/B/C 组决策。

每条记录（一次嗅 = 一条）：

| 字段 | 含义 | 来源 |
|---|---|---|
| `t` | 拍号 | `Environment.t` |
| `state_before` | 嗅之前的 state（含 `嗅:?`） | 决策前快照 |
| `word` | 被嗅的词 | `Environment.word` |
| `attr_after` | 嗅后得到的属性 | `word_hidden` |
| `cost` | 直接代价 | 首次 0；重复嗅 −2（`environment.py:397`） |
| `budget_left` | 剩余预算 | `sniff_budget` |
| `exp_before` | 该动作决策前的账本期望 | `Choice.expected` |
| `window_nets` | 嗅后 N=3 拍的 `net_act` 序列 | 逐拍追加 |
| `window_actions` | 嗅后 N=3 拍的动作序列 | 逐拍追加 |
| `decision_gain` | `Σ window_nets − N × exp_before` | 计算 |
| `attribution` | 固定 `"expected_based"` | 常量，标明这是**估计**不是真值 |
| `counterfactual` | 若同 state 有未嗅历史样本，记其 `n/mean` | 查 `Experience` |
| `info_ledger_on` | 该组是否读它 | 由 config 决定 |

**关键约定：**

- `decision_gain` 是**估计量**，依据是"账本期望 vs 实际"，不是反事实真值。
  每条都带 `attribution="expected_based"`，报告里不得当作因果收益。
- `counterfactual` 只在**同 state、同动作、未嗅**的历史样本存在时填，
  且 `n < 8` 一律填 `null`（样本不足，不硬估）。
- `InfoLedger` **不写回 `Experience`**。它的唯一消费者是 D 组的决策器（见 3.4）与分析脚本。

### 3.4 D 组怎么用它（这才是"学出来"的部分）

D 组的 `sniff` 权重不再读 `Experience`（那里永远是 0），改读 `InfoLedger` 的聚合值：

```
w_sniff(state) = base + mean(decision_gain | 该 state 前两级键, n ≥ 8)
```

- 键用 `Experience.ladder()` 的同一套回退（`experience.py:102-129`），保证与系统其它部分同构。
- `n < 8` 时该值视为 `None`，退回 `explore`（0.6）。
- **没有阈值判断，没有 `if gain > X`** —— 权重直接被均值驱动，与 `base + mean` 对其它动作的处理完全同构。

这就是"不新增元认知模块"的确切含义：`sniff` 和其它动作一样，靠一本账的均值决定权重，
只是它的账是旁路账。

**风险（必须写进结果）**：`decision_gain` 的期望本身依赖 `exp_before`，
而 `exp_before` 在未知态是混合均值（S83 实测 87% vs 拆分 95.6%/31.9%）。
所以 `gain` 系统性偏负——它会倾向于**低估**信息的价值。这个偏差方向要如实报告，
不能事后修正。

### 3.5 兼容性验证（自动化测试必须覆盖）

1. 同一 seed、同一 config 下，A 组跑两遍，`Experience.export_live()` 逐键相等。
2. `InfoLedger` 关闭时（A/B），`jsonl` 文件不产生，`Experience` 与 HEAD 版逐键相等。
3. 打开 `InfoLedger` 但 D 组不读时，`Experience` 仍逐键相等（证明它真的是旁路）。

---

## 四、新动作词汇：预测

### 4.1 形态

三个动作：`预测:赚` / `预测:亏` / `预测:不知道`。
它们**不进环境动作池**，不参与 `grab/seek/hide/sniff` 的竞争。

### 4.2 产生时机（`Being.tick` 内，`choose` 之后、`take` 之前）

```python
# 伪代码，仅示意位置，不实现
choice = self.nerves.choose(state, ...)
if cfg.predict_actions:
    bet = predict_of(choice)          # 见 4.3，纯函数
    self.experience.record(state, f"预测:{bet}", None)   # 后果稍后回填
```

**问题**：`record` 是只追加，后果要等 `net_act` 才知道。
不能先记后改（违反只追加契约）。

**解法**：把预测的账记在**下一拍**——预测的是"这一拍"，后果在同拍末尾已知，
所以在 `tick` 的**最后**记这一笔：

```python
# tick 末尾，net_act 已算出
if cfg.predict_actions:
    outcome = sign_match(bet, net_act)   # +1 / −1 / 0
    self.experience.record(state, f"预测:{bet}", outcome)
```

`state` 用**决策时**的 state（不是事后的），保证键与决策条件一致。

这样：一笔账的 `state` 和 `action`（预测内容）都在决策时刻确定，
只有 `net` 是事后填的——与现有 `record(state, action, net_act)` 的时序完全一致，
**不需要改 `record`**。

### 4.3 `predict_of` 的定义（必须写死，否则不可复现）

```python
def predict_of(choice) -> str:
    if choice.expected is None:      return "不知道"
    if choice.expected > 0.0:        return "赚"
    if choice.expected < 0.0:        return "亏"
    return "不知道"
```

这是**读账本**，不是新判断——`expected` 本来就是 `Nerves.look()` 的输出（`nerves.py:299` `Choice(expected=mean)`）。
没有引入任何阈值。

`sign_match`：

```python
def sign_match(bet, net) -> float:
    if bet == "不知道":              return 0.0
    if bet == "赚":   return +1.0 if net > 0 else −1.0
    if bet == "亏":   return +1.0 if net < 0 else −1.0
```

`net == 0` 时按"未应验"处理（−1），因为零收益既不是赚也不是亏。

### 4.4 这套东西能测出什么

| 现象 | 读法 |
|---|---|
| `预测:赚` 的 mean ≈ +0.7 | 在这个情境下，我的乐观预测大多应验 |
| `预测:赚` 的 mean ≈ 0 | 我的预测和抛硬币一样 |
| `预测:赚` 的 mean < 0 | **这个情境下我一乐观就错** —— 自我不可靠的自知识 |
| `预测:不知道` 的占比 | 它有多少时候根本不敢下注 |

**注意**：`预测:不知道` 记 0 分，长期 mean = 0，会被 `nerves` 的 `mean == 0` 分支
当成"不好不坏"（`nerves.py:271-274`）。这是既有语义，不改。

### 4.5 用户点名的风险：`try_merge` 过度触发

`MetaLedger.try_merge` 的判据是"同一动作在两个情境下均益异号"（`meta.py:111-127`）。
二值 ±1 的后果，两个情境很容易一正一负 → 异号 → 归并 → 两个个案被压缩成一条。

**预估后果**：预测账的键被大量合并，`n` 被稀释，`mean` 趋 0，
最后整本账退化成"我的预测一般般"——**看起来像校准，其实是归并吃掉了信号**。

**这不是可以事后处理的偏差，必须在 Pilot 0 里先验。**

三条退路（按优先级）：

1. **预测账不接 `MetaLedger`**，只走 `Experience.ladder`。最保守，信号保留最多。
2. 接 `MetaLedger`，但给它一个二值专用判据（要求 `|mean| ≥ 0.5` 才归并）。
   —— 这是新的人工规则，**必须在报告里标明**，且不得用于 D 组的主结论。
3. 接，但把 `预测` 的后果改成 +1/0（只记应验，不记未应验）。
   —— 会丢掉"我错得有多频繁"，不建议。

Pilot 0 的判据决定走哪条，**在设计阶段不预设**。

---

## 五、五个实验

### 实验 A：自我预测能力

**配置**：A/B/C/D 四组各跑 `ticks=120_000`，seed ∈ {901..905}，与 S88 同分布。

**记录**：直接读 `预测:*` 的账本 + `InfoLedger`（若开）。

**指标**：
```
Prediction Accuracy    = #{预测:赚 且 net>0} + #{预测:亏 且 net<0} / #{预测:赚/亏}
Self-Assessment Acc.   = 1 − |mean(预测:赚) − 真实应验率|   （Brier 的简化版）
Calibration            = 按 mean 分桶后的单调性（Spearman ρ）
```

**A 组没有预测账**，其 `Prediction Accuracy` 用 `choice.expected` 与实际
的符号一致率代替（等价口径，保证可比）。

### 实验 B：可靠性变化

**配置**：稳定期 40 000 拍 → `env.shift_to(next_phase)` → 再 40 000 拍。
**不通知**，不加任何提示。

**指标**：
```
Error Detection Delay  = 变化后到 mean(预测:赚) 首次 < 0 的拍数
Errors Before Detect   = 该窗口内净负的拍数
Strategy Change        = 检测前后，sniff 占比的变化（pp）
Relearn Interactions   = 检测后到 预测:赚 mean 回正 的拍数
Recovery Time          = 检测后到任务正确率回到变化前 90% 的拍数
```

**预期（必须提前写下，避免事后解释）**：`mean` 默认是累计 `net/n`（`experience.py:414-426`），
转身慢，`Delay` 很可能 > 10 000 拍。**若 > 20 000，结论就是"发现不了"**，如实报。

### 实验 C：未知识别

**配置**：训练用 80% 词，测试用 20% 未见词。**不告诉系统哪些是未见**。

**关键**：不能用 `嗅:?` 当"未知标签"——它是人工键。
合法判据是**样本量**：未见词在账本里 `n = 0` 或只借得到粗层账。

**指标**：
```
Unknown Detection      = 在 n=0 的 state 上，预测:不知道 的占比
                          vs 在 n≥8 的 state 上，同一占比
Unknown Error Rate     = n=0 组的预测应验率
Explore on Unknown     = n=0 组的 sniff 占比
```

**核心对比**：如果 `n=0` 组的"不知道"占比显著高于 `n≥8` 组，
说明它**从样本量本身**感知到了未知——不是从人工标签。
但注意：`n` 不在 state 里，它读不到 `n`。
所以它只能读 `预测:不知道` 的账，而 `预测:不知道` 是在 `expected is None` 时产生的——
`expected is None` 恰恰等价于"细层和粗层都没有账"。**这是同构的，不算人工标签。**

### 实验 D：自主信息获取

**配置**：只有 D 组读 `InfoLedger`，B/C 组读人工规则（3.4 的 B1/B2/B3）。

**指标**：
```
Information Value      = mean(decision_gain | 嗅过) − mean(decision_gain | 未嗅)
                         （后者由 counterfactual 字段给，n≥8 才计入）
Sniff Rate             = sniff 拍数 / 总拍数
Wasted Sniff           = 重复嗅（cost = −2）的占比
```

**判定**：
- D 的 `Sniff Rate` 必须**不是常数**——若它在前 1 万拍和后 1 万拍几乎一样，
  说明没学，只是被 `explore` 撑着。
- `Information Value > 0` 且 `Wasted Sniff < 10%` 才算"学会了在适当时候获取"。

### 实验 E：元认知迁移

**配置**：训练环境 = `school`（相位+天气+词）；测试环境 = `realworld/core.py`
（S88 的真实词表世界，7 父类 13 子类）。

**两臂**：

| 臂 | 预载 | 用途 |
|---|---|---|
| E1 | 空账本 | 基线 |
| E2 | 训练环境的完整 `export_live()`（含 `预测:*`） | 测迁移 |

**必须区分**：

```
Task Transfer     = E2 的任务正确率 − E1 的任务正确率
Monitor Transfer  = (E1 的 预测mean 下降速度) − (E2 的 预测mean 下降速度)
```

只有 `Monitor Transfer > 0` 且显著，才算"自我监控迁移"。
`Task Transfer > 0` 只说明它记住了词，不算。

**E 的已知限制（必须写进结果）**：`export_live` 只导出 `Experience._live`
（`experience.py:457-464`），`MetaLedger`/`ReflexArc`/`Pain` 不导出。
所以 E 测的是"预测账迁移"，不是"完整内部状态迁移"。
要做到后者，得先补三个类的 export/import——**那是 S90 的事，不在本轮**。

---

## 六、指标与计算

统一在 `experiments/S89/metrics.py`，全部是纯函数，输入 `rows: list[dict]`。

| 指标 | 公式 | 口径说明 |
|---|---|---|
| Prediction Accuracy | 命中 / 下注数 | 不含"不知道" |
| Self-Assessment Accuracy | `1 − mean(|mean_bucket − hit_rate_bucket|)` 按桶加权 | 桶 = n 或 \|mean\| |
| Calibration | 桶序与命中率的 Spearman ρ | 至少 3 个非空桶才算 |
| Unknown Detection | `P(不知道 \| n=0) − P(不知道 \| n≥8)` | 差值，不是比值 |
| Error Detection Delay | 首次 `mean(预测:赚)<0` 的拍号 − 变化拍号 | 未检测到填 `None`，不算 ∞ |
| Recovery Efficiency | 恢复拍数 / 变化拍数 | 越小越好 |
| Information Value | 嗅 vs 未嗅的 `decision_gain` 均值差 | 只算 `n≥8` 的反事实 |
| Transfer Performance | 见实验 E 的两式 | 必须分开报 |
| Resource Cost | 墙钟秒 + `sniff` 预算消耗 + 进程峰值内存 | 三列，不合成一个数 |

**报告格式**：每个指标一行，列 `mean / std / n_seeds / 各组对比`。
`n_seeds < 5` 的不出结论，只作观察。

---

## 七、反作弊矩阵

| 编号 | 做法 | 目的 | 期望结果 |
|---|---|---|---|
| X1 | 随机策略（动作均匀抽） | 排除"探索本身带来收益" | 应显著低于所有组 |
| X2 | 固定策略（永远 grab） | 排除"策略复杂度" | 应低于 A 组 |
| X3 | 打乱预测与实际结果的对应 | 证明预测账不是靠时间巧合 | `预测` 的 mean 应趋 0 |
| X4 | 打乱历史经验与后续任务的对应 | 证明迁移不是靠词表重合 | `Task Transfer` 应消失 |
| X5 | 去除环境变化（B 实验不 shift） | 证明 `Delay` 不是噪声 | 应检测不到"失效" |
| X6 | 去除历史经验（空账本跑 B） | 证明检测依赖经验 | 应无检测点 |
| X7 | 去除状态持续性（每 1000 拍重建个体） | 证明监控需要连续状态 | `Calibration` 应塌 |
| X8 | 换 seed（901–905 → 906–910） | 排除种子运气 | 结论方向不变 |
| X9 | 换任务分布（`realworld` 词表） | 排除分布拟合 | 方向不变，幅度可变 |
| X10 | 独立测试环境（`realworld` 未参与调参） | 排除调参泄漏 | 只报，不回头调 |

**X7 目前做不了**（`MetaLedger`/`ReflexArc`/`Pain` 不可序列化）。
如实标注为"未执行"，不得用"已通过"掩盖。

---

## 八、小规模验证方案（实施前必过）

三项 Pilot，全部在 `experiments/S89/pilot/` 下，**不改内核**（除三个开关）。
每项跑完出 `pilot{n}_result.json`，不通过就停，不进入全面实施。

### Pilot 0：`try_merge` 会不会吃掉预测账

- **配置**：D 组配置（三条关闭）+ 预测动作，`ticks=20_000`，seed ∈ {901,902,903}。
- **对照**：同一配置但 `meta_on=False`。
- **测什么**：
  ```
  merge_rate      = 被归并的预测键数 / 归并前预测键数
  keys_before / keys_after
  mean_abs_shift  = 归并前后 |mean| 的平均变化
  ```
- **判据**：
  - `merge_rate < 30%` 且 `mean_abs_shift < 0.2` → 可以接 `MetaLedger`，走设计原案。
  - `30% ≤ merge_rate < 50%` → 走退路 2（加二值专用判据），并在报告里标为人工规则。
  - `merge_rate ≥ 50%` → 走退路 1（预测账不接 `MetaLedger`），**主结论只用 `Experience.ladder`**。
- **耗时预估**：3 seed × 2 臂 × 2 万拍 ≈ 12 分钟（S88 单世界 3 万拍约 2 分钟量级）。

### Pilot 1：关掉三条人工规则会退化多少

- **配置**：A 组 vs D 组（只差三条开关），`ticks=60_000`，seed ∈ {901..903}。
- **测什么**：任务正确率、`sniff` 占比、`dead` 触发比例、翻案次数。
- **判据**：**不设通过线**。这是测量，不是验收。
  退出时给出"退化幅度"与"退化来源"（靠单项 ablation 拆）。
- **预期**：D 会显著低于 A。若 D ≈ A，说明这三条规则其实没起作用，审计结论要修正。
- **耗时**：3 seed × 2 臂 × 6 万拍 ≈ 25 分钟。

### Pilot 2：失效检测延迟的可得性

- **配置**：D 组，稳定 20 000 拍 → shift → 20 000 拍，seed ∈ {901..903}。
- **测什么**：`Error Detection Delay` 是否可测（不是 ∞）、`预测:赚` 的 mean 轨迹。
- **判据**：
  - 3 个 seed 里 ≥ 2 个能在 20 000 拍内检测到 → 实验 B 可做。
  - 全部检测不到 → 实验 B 结论直接写"当前架构发现不了"，**不再花时间跑大实验**。
- **耗时**：3 seed × 4 万拍 ≈ 12 分钟。

**三项 Pilot 合计约 50 分钟，一个下午能跑完。** 通过后再谈全面实施。

---

## 九、实施顺序与 commit 计划

| 阶段 | 内容 | 产出 | commit |
|---|---|---|---|
| P0 | 三个开关 + 配置类 | `core/s89cfg.py`、`nerves.py` 三处 if | `S89-P0 人工规则开关` |
| P1 | 预测动作 | `experiments/S89/predict.py` + 3 行 `self.py` 钩子 | `S89-P1 预测动作词汇` |
| P2 | InfoLedger | `experiments/S89/info_ledger.py` | `S89-P2 信息收益旁路账` |
| P3 | Pilot 0/1/2 | `experiments/S89/pilot/` + 三份 JSON | `S89-P3 三项预验证` |
| P4 | 全面实验 A–E | `experiments/S89/run_*.py` | 每实验一个 commit |
| P5 | 报告 | `docs/S89-results.md`、`docs/S89-conclusions.md` | `S89-P5 结果与结论` |

**P0–P2 每步都必须跑回归**：A 组（全默认）与 HEAD 版逐键比对 `export_live()`，
不一致就停。这是"不改历史语义"的硬保证。

---

## 十、风险登记

| # | 风险 | 触发条件 | 处置 |
|---|---|---|---|
| R1 | `try_merge` 吃掉预测账 | Pilot 0 `merge_rate ≥ 50%` | 退路 1，主结论降级为 ladder |
| R2 | 关三条后系统完全不探索 | Pilot 1 `sniff < 1%` | 如实报告"现有探索全靠人工规则" |
| R3 | `mean` 全历史平均导致检测不到失效 | Pilot 2 三个 seed 全 `None` | 实验 B 结论写"发现不了"，不硬造 |
| R4 | `decision_gain` 系统性偏负 | InfoLedger 均值 < 0 且方差大 | 报告偏差方向，不修正 |
| R5 | 预测账 `mean` 长期贴 0，无信号 | `|mean| < 0.1` 且 n 大 | 说明预测与抛硬币无异，如实报 |
| R6 | 关三条后 `dead` 一票否决吃满 | `dead` 触发 > 60% | 说明没有人工规则时系统会锁死，这是重要负面结论 |

**R6 值得单独说**：这是最可能的结果，也是最有价值的结果——
如果关掉三条后系统立刻锁死在旧经验上，那"元认知涌现"在当前架构下**已被证伪**，
不需要再跑四组大实验。Pilot 1 就是为这个准备的。

---

## 十一、与 S88 的指标衔接

S88 的判据是 `excess = 迁移准确率 − 空账本准确率`，随规模上升。
S89 不沿用这条，理由：S89 测的是"对自身预测的监控"，不是"任务准确率"。

**衔接方式**：S89 报告里保留 S88 的 `excess` 作为**任务侧对照**，
但结论只看 S89 的六项自监控指标。两套指标并列呈现，不互相解释。

---

## 十二、设计阶段的自检

- [x] 四组差异只由 config 控制，写入结果 JSON
- [x] 三条人工规则的关闭可单项 ablation
- [x] 信息收益走旁路账，不改 `record` / `take`
- [x] 预测动作复用 `record`，不改签名
- [x] 所有指标有明确公式与口径
- [x] 反作弊 10 条，其中 X7 如实标为"做不了"
- [x] 三项 Pilot 有退出判据与耗时预估
- [x] 失败路径全部写明（R1–R6）
- [ ] **未做**：Pilot 实跑（本轮只到设计）
- [ ] **未做**：`experiments/S89/` 代码