"""通路账本 —— 「这类问题该走哪条路」的经验。（规格 §21）

═══════════════════════════════════════════════════════════════════
  这一章补的是既有三种经验**中间**那个洞
═══════════════════════════════════════════════════════════════════

在这之前，项目里已经有三样会随经历变化的东西：

  ① 反射权重    l1_reflex.W[(刺激, 响应)]
        记的是**具体答案** —— 「这个问题我见过，答案是 X」。
        对重复的问法极有效，对算术完全无效（答案永远不重复）。

  ② 能力自评表  efficacy.records[sig]
        记的是**「我在这一类上多行」**。
        它决定「要不要自己上」，并且**刻意不记**工具的成功（§16.2）。

  ③ 器官可靠度  Tool.calls / Tool.fails
        记的是**「这个器官整体多行」** —— 注意「整体」，不分类别。
        于是 calc 在「时间」这类它不该碰的问题上失手一次，会连坐地
        拉低它在「乘法」上的路由权重。**分类信息在这里丢了。**

三样合起来，仍然空着一个格子：

    (任务类别, 器官) → 成败

也就是**「这一类问题该走哪条路」**。这就是本文件。

═══════════════════════════════════════════════════════════════════
  ⚠️ 先说清楚：这句话里哪一半能学，哪一半绝不能学
═══════════════════════════════════════════════════════════════════

「看到第一眼知道是算数，于是直接去拿计算器」——这句话是两步，
**一步能学，另一步学了就出大问题**：

  第一步  「第一眼知道是算数」= 分类。
          **不许学。** 它必须是查表（`gap.signature`，一次正则，<1ms）。
          §16.3 的铁律说「要不要用工具」这个判断绝不能过模型 ——
          同理也不能过经验，因为经验意味着它会**漂移**：
          同一种问法今天归 A、明天归 B。
          **分类一旦会变，建在它上面的所有统计全是流沙。**

  第二步  「知道该去拿计算器」= 路由。
          **必须学。** 因为现在它是**写死**的：人在 `Tool.triggers`
          里手填 ("算术", "乘法", "加法", "除法")。

第二步为什么必须学？因为**写死的东西只覆盖它被写下的地方**：

    「多位数乘法」 里含「乘法」     → 命中 ✓   （人写对了）
    「含数字的其他问题」一个词都不含 → 不命中 ✗

后一类问题（例如「400 的十分之一是多少」）计算器明明能做，它却会说
「这一类我这儿没有任何家伙能碰」—— 弃答。而它**刚刚在同一个族
（算术）的问题上用过计算器**。

    这就是「写死」和「学到」的真实区别：
    写死的配置只在那几个词上生效；经验会**自动扩散到整族**。

═══════════════════════════════════════════════════════════════════
  三条设计约束（不写死这三条，经验会退化成上面说的那个毛病）
═══════════════════════════════════════════════════════════════════

  约束一  **只记「路走通了」，绝不记「答案」。**
          答案归反射权重管。这里一记答案，就退化成缓存了 ——
          而算术题的答案永远不重复，缓存毫无价值。

  约束二  **「走通过」≠「可信」。**
          这一条是整章最要紧的，也是所有 agent 系统都会栽的地方。
          一条路走通 5 次，意味着「可以优先去试它」，
          **不意味着它的产出可以当事实**。
          可信度仍然只由 §18.2 的 `Tool.reliability` 单独决定。
          **本账本只影响顺序，绝不影响信任。**
          写死这一条的原因：不写死的话，经验会自然变成「越用越信」，
          而「越用越信」正是 §19 要按死的东西。

  约束三  **经验不许取消安全排序。**
          §18.2 说「历史上有过失手的器官排到队尾」，那是一条安全规则。
          经验只能在同一档可靠度**内部**调整先后 ——
          它没有权力把一个不可靠的器官提前。

═══════════════════════════════════════════════════════════════════
  族（family）—— 「其他类似」靠的是这个
═══════════════════════════════════════════════════════════════════

要能类推，类别之间就得有层级。类别名是从 `gap.signature()` 来的，
往上推一层就是族：

    「多位数乘法」  → 「乘法」 → 「算术」
    「含数字的其他问题」          → 「算术」      ← 它也算算术（人给的先验）
    「事实查询」    → 「查询」

于是「乘法 → calc」这条直接经验，可以**继承**给从没见过的
「含数字的其他问题」。

⚠️ 三个要知道的边界：

  1. **族表是人给的先验，路是学来的。** 别把这两件事混起来说 ——
     「含数字的其他问题 ⊂ 算术」是设计者的判断，不是它的经历。

  2. **继承要打折（FAMILY_DECAY），而且要求更厚的底子。**
     族里的证据算「大半个证据」。具体见下面两个常数的注解。

  3. **「泛泛交谈」不给族。** 它是「没归成类」的桶，不是一个类。
     让它参与继承的话，学到一条路就等于学到所有路 —— 泛化到等于没泛化。

  4. 新增类别时忘了在这张表里登记 → 它照样能学（直接证据不受影响），
     只是不能类推。**这是安全的降级**：少一点泛化，不会错。
     （对比 §16.3 那个教训 —— 少一个词会让整条通路断掉。这次不会。）
"""
from __future__ import annotations

from dataclasses import dataclass

# §23：颗粒度阶梯（竖着的）—— 细桶没样本时往粗桶退。
# ⚠️ 它和下面 `kin()` 那张族表（横着的）是**两种不同的关系**，别混：
#    族回答「隔壁类别能不能借我一条路」（泛化）
#    阶梯回答「这个桶太细、样本不够时往哪退」（回退）
from mind.classify import GRAIN_DECAY, grain, grown_parent

# ═══════════════════ 两个常数，一起读才成立 ═══════════════════
#
# FAMILY_DECAY = 0.75
#     族里的证据打七五折。它的意义是**让继承比直接证据慢一拍**：
#     直接证据 1 次成功 → 0.667 ≥ 0.60，够。
#     族里证据要 3 次成功 → 0.800 × 0.75 = 0.600，才刚够。
#     一句话：**「做过一道算术题」不足以让它把计算器用到没配过的类别上，
#     「做过三道」才够。**
#
# LEARN_MIN = 0.60
#     权重越过这条线才算「学到了」。权重用 Beta(1,1) 平滑
#     （和 efficacy 同一套），于是 0.5 表示「一胜一负」，
#     也就是**中性 = 什么都没学到** —— 这条正好防住「瞎学」。
#
FAMILY_DECAY = 0.75
LEARN_MIN = 0.60

# ★ E5 补上后发现的口径问题：翻卡命中记进通路账的这条路，
# 器官名固定叫 "facts"。它是**记忆**不是器官（§25 公理 4）——
# 记它是为了审计（卡的使用史可看），但它不该被算进
# 「学会了 N 条路」这类**器官**口径的统计里，否则 54 项指标里的
# route_known / route_learned 会虚高（一条卡命中被当成本事）。
# 所以它单独计一个数：route_memory_uses。
MEMORY_ROUTE = "facts"

# 类别 → 它的祖先（近的在前）。没登记的类别，族就是它自己。
_FAMILY: dict[str, tuple[str, ...]] = {
    "多位数乘法": ("乘法", "算术"),
    "单位数乘法": ("乘法", "算术"),
    "多位数加法": ("加法", "算术"),
    "单位数加法": ("加法", "算术"),
    "多位数除法": ("除法", "算术"),
    "单位数除法": ("除法", "算术"),
    # ⚠️ 它是兜底桶，但语义上确实属于算术 ——
    #    正是这一条让「400 的十分之一是多少」能继承到 calc 的路。
    "含数字的其他问题": ("算术",),
    # ── §23 拆出来的三个细桶 ──
    # 它们是从「含数字的其他问题」里拆出来的，但**族不同** ——
    # 这才是拆桶的意义：四则运算那个桶里的底子，纪年问题一点都借不到。
    "分数换算": ("算术",),
    "纪年事件": ("查询",),      # ★ 故意不是算术。拆之前它沾了算术的光，那是误沾。
    "时刻数字": ("查询",),
    "时间查询": ("查询",),
    "事实查询": ("查询",),
    # 「泛泛交谈」故意不给族：它不是一个类，是「没归成类」的桶。
    "泛泛交谈": (),
}


def kin(sig: str) -> tuple[str, ...]:
    """一个类别和它所有的祖先 —— 自己 → 父 → 祖。

    注意第一项**永远是它自己**，所以这个列表天然包含「直接证据」那一格。
    """
    return (sig,) + _FAMILY.get(sig, ())


def same_family(a: str, b: str) -> bool:
    """两个类别是不是同一个族里的。"""
    return bool(set(kin(a)) & set(kin(b)))


def via_of(src: str) -> str:
    """`bias()` / `kin_options()` 的「出处」→ 给人看的「来路」标签。

    ⚠️ §23 之后有**三档**，不许合并成两档 —— 三种来路的说服力差着量级：
        learned = 这一类**自己**走过的路（最硬）
        grain   = 退到**粗一级的桶**借来的（同一条阶梯，§23）
        kin     = 从**语义族**借来的（隔壁类别，最远）
    少写一档 = 让日志说谎。§21 当初就为这个把 learned / kin 拆开过一次。
    """
    if src in ("direct", "learned"):
        return "learned"
    if src.startswith("grain:"):
        return "grain"
    return "kin"


def borrow_where(src: str) -> str:
    """借路的对象**是谁** —— 说给人听的时候要用对词，别把粗桶说成同族。"""
    return "粗桶" if src.startswith("grain:") else "同族"


@dataclass
class Route:
    """一条「某类问题 → 某个器官」的通路。

    ⚠️ 记的是**这条路走没走通**，不是**产出可不可信**（约束二）。
    一个不太可靠的器官给出产出了，这条路照样算「走通」——
    因为路由要回答的是「这条路能不能碰」，不是「碰了能不能信」。
    信任归 §18.2 管，两件事不许混。
    """
    sig: str
    tool: str
    tries: int = 0
    wins: int = 0

    @property
    def weight(self) -> float:
        return (self.wins + 1) / (self.tries + 2)

    @property
    def learned(self) -> bool:
        return self.tries > 0 and self.weight >= LEARN_MIN

    def __str__(self) -> str:
        mark = " ★已学会" if self.learned else ""
        return (f"{self.sig:<10} → {self.tool:<6} "
                f"走{self.tries}次通{self.wins}次 权重={self.weight:.2f}{mark}")


class RouteLedger:
    """通路账本。只读不写统计的观测，和别的账本一个规矩（§20 铁律①）。

    `attached` 是拔掉开关 —— 和工具箱、器官一样，**经验也能被拔掉**。
    拔掉之后它不掉智力，只是退回「每次都要重新想办法」。
    （§15.2 拔掉测试在这里的用法：拔掉经验，那个「他」还在。）
    """

    def __init__(self, attached: bool = True):
        self.routes: dict[tuple[str, str], Route] = {}
        self.attached = attached
        # ---- 观测（§21）----
        self.learned = 0        # ★ 新学会一条路的次数（权重首次过线）
        self.used = 0           # ★ 因为账本上有路、于是直接走了的次数
        self.leaps = 0          # ★ 靠**族继承**（不是直接记录）才敢试的次数
        self.explored = 0       # ★ 配置里没有这一类、靠经验兜底去试器官的次数
        # ---- 观测（§23 颗粒度阶梯）----
        # ⚠️ 用**集合**去重：`bias()` 是个纯查询，同一个 (类别, 器官) 会被反复问，
        #    不去重的话这个数只会随查询次数乱涨 —— 那就成了一条假曲线。
        #    这两个集合**只记账，不参与任何决策**（拔掉它们，路由一字不变）。
        self._grain_hits: set[tuple[str, str]] = set()   # ★ 退到粗桶去问过路
        self._grain_held: set[tuple[str, str]] = set()   # ★ 退到粗桶、且它够厚（敢试）
        # ---- §25.3 复盘否决集 ----
        # (类别, 器官) 的"全败拉黑"名单。⚠️ 与上面的观察集合不同，
        # 这个集合**参与决策** —— 但只改排序，不改信任：
        #   被 veto 的器官在 candidates() 里排到同档最后，
        #   reliability / efficacy / judge 三本账它一个字都碰不着。
        # 写入的唯一入口是复盘（reflect.py）—— 经验不许当场记仇。
        self.vetoes: set[tuple[str, str]] = set()
        # ★ E5：翻卡命中次数（记忆不是器官，单独计 —— 见 MEMORY_ROUTE 注释）
        self.memory_uses = 0

    # ---------------- 拔掉开关 ----------------
    def detach(self) -> None:
        self.attached = False

    def attach(self) -> None:
        self.attached = True

    def note_memory(self, sig: str) -> None:
        """★ E5：翻卡命中记一笔（审计卡的使用史，但不混进器官口径）。"""
        self.note(sig, MEMORY_ROUTE, True)
        self.memory_uses += 1

    # ---------------- 记 ----------------
    def note(self, sig: str, tool: str, ok: bool) -> Route:
        """记一笔。`ok` = 器官有没有给出产出（不是产出可不可信，见 Route 注释）。"""
        r = self.routes.get((sig, tool))
        if r is None:
            r = Route(sig=sig, tool=tool)
            self.routes[(sig, tool)] = r
        before = r.weight
        r.tries += 1
        if ok:
            r.wins += 1
        # 权重「跨过线」的那一次才算学会 —— 反复在线上来回不算新学会
        # ⚠️ 记忆路（facts）不算「学会一条路」—— 它不是器官，见 MEMORY_ROUTE。
        if tool != MEMORY_ROUTE and before < LEARN_MIN <= r.weight:
            self.learned += 1
        return r

    def note_use(self, sig: str, tool: str) -> None:
        """记一次「这条路是被经验提前的」。

        ⚠️ 口径要说清，不然这个数会被读错：
        它数的是「走的时候，账本在这一类上已经有一条过线的路」，
        **不是**「没有账本就一定不会走这条路」。
        后者只有 `kin_options` 那一种才严格成立（配置里根本没有这一类），
        那一种单独记在 `explored` / `leaps` 里。

        所以这条指标的意义是「经验有没有在参与决策」，不是「经验省了多少次」。
        """
        w, _src = self.bias(sig, tool)
        if w >= LEARN_MIN:
            self.used += 1

    # ---------------- 查 ----------------
    def direct(self, sig: str, tool: str) -> Route | None:
        """这一类自己名下的记录。"""
        r = self.routes.get((sig, tool))
        return r if r and r.tries else None

    def family_weight(self, fam: str, tool: str,
                      exclude: str | None = None) -> tuple[float, int]:
        """族 fam 底下**所有类别合并**后，这个器官的战绩。

        为什么是合并、不是逐条看？因为要回答的是「这一族里这条路多行」。
        在「多位数乘法」上成 2 次、在「多位数加法」上成 2 次，
        合起来就是这一族里成了 4 次 —— 分着看会低估族上的底子。
        """
        t = w = 0
        for (s, tn), r in self.routes.items():
            if tn != tool or not r.tries or s == exclude:
                continue
            if fam in kin(s):
                t += r.tries
                w += r.wins
        return (w + 1) / (t + 2), t

    def grain_weight(self, coarse: str, tool: str,
                     exclude: str | None = None) -> tuple[float, int]:
        """粗桶底下**所有细桶合并**后，这个器官的战绩。（§23）

        ⚠️ 它是**算出来的，不是存下来的** —— 账本里没有一条记录叫
           「粗桶 → 器官」。粗桶的战绩 = 它底下所有细桶的记录之和。

        为什么不老老实实存一份镜像？因为存了的话，那些镜像记录会被
        `family_weight()` 一并扫进去，**同一份证据就被算两遍** ——
        §21 观测仪那个「账本学会 4 条、报告显示 8 条」的坑，换个入口又踩一次。
        算出来就没这个问题：一份证据只在一个地方躺着。
        """
        t = w = 0
        for (s, tn), r in self.routes.items():
            if tn != tool or not r.tries or s == exclude:
                continue
            if s == coarse or coarse in grain(s):
                t += r.tries
                w += r.wins
        return (w + 1) / (t + 2), t

    def bias(self, sig: str, tool: str) -> tuple[float, str]:
        """这一类走这个器官，值不值得提前。返回 (权重, 出处)。

        出处是给人看的 —— 观测仪上用得上：
            「direct」= 这一类自己的经历
            「grain:含数字的其他问题」= 退到粗一级的桶问来的（§23）
            「kin:算术」= 从语义族继承来的
        **退回来的、继承来的路，都比直接记录的路更值得怀疑**，看得到才审计得了。

        ⚠️ 三条来源的**远近**别弄反：
            自己 direct 　最近 —— 这一类我自己干成过
            粗父 grain   次之 —— 同一件事，只是说糊了（§23）
            族   kin     最远 —— 只是「隔壁类别也长这样」
        三条都是**推出来的**路，证明的是「可能能碰」，不是「这一次可信」。
        """
        if not self.attached:
            return 0.0, ""
        d = self.direct(sig, tool)
        if d is not None:
            return d.weight, "direct"

        best, src = 0.0, ""
        # §23：先退到粗一级的桶（竖着退）—— 它比族近
        for anc in grain(sig):
            gw, n = self.grain_weight(anc, tool, exclude=sig)
            if not n:
                continue
            v = gw * GRAIN_DECAY
            if v > best:
                best, src = v, f"grain:{anc}"
        # 再向语义族借（横着借）
        for anc in kin(sig)[1:]:
            fw, n = self.family_weight(anc, tool, exclude=sig)
            if not n:
                continue
            v = fw * FAMILY_DECAY
            if v > best:
                best, src = v, f"kin:{anc}"

        # 只记账，不决策（集合去重，见 __init__ 的注解）
        if src.startswith("grain:"):
            self._grain_hits.add((sig, tool))
            if best >= LEARN_MIN:
                self._grain_held.add((sig, tool))
        return best, src

    def known(self, sig: str) -> list[tuple[str, float]]:
        """这一类**已经学会**的路。⚠️ 不算记忆路（facts）—— 它不是器官。"""
        out = [(tn, r.weight)
               for (s, tn), r in self.routes.items()
               if s == sig and r.learned and tn != MEMORY_ROUTE]
        return sorted(out, key=lambda x: -x[1])

    def kin_options(self, sig: str) -> list[tuple[str, float, str]]:
        """配置里没有这一类能用的器官时，**经验**说还有哪些路可以试。

        三个来源，**优先级不许反**：

          ① 这一类**自己**学到的路    → 直接证据，**不打折**
          ①bis 退到**粗一级的桶**问来的 → 同一件事说糊了，打 GRAIN_DECAY 折（§23）
          ② 从**语义族**继承来的路      → 隔壁类别也长这样，打 FAMILY_DECAY 折

        ① 必须排在前面，而且必须先被算进 `hit` —— 否则会出现一件荒唐的事：
        它明明在**这一类**上成功过，却要去参考隔壁类别才知道该走这条路。
        那是把最硬的证据让位给最软的。

        返回 [(器官名, 权重, 出处)]，权重高的在前，**只留过线的**。

        ⚠️ 调用方必须清楚：无论哪一条来源，这都是**推出来的**路，不是人写的。
        它证明的是「可能能碰」，不是「这一次可信」。
        """
        if not self.attached:
            return []
        hit: dict[str, tuple[float, str]] = {}

        # ① 本类自己的记录 —— 最硬的证据
        for (s, tn), r in self.routes.items():
            if s == sig and r.tries and r.weight >= LEARN_MIN:
                hit[tn] = (r.weight, "direct")

        # ①bis §23：退到粗一级的桶（竖着退）—— 比族近，所以排在族前面
        for anc in grain(sig):
            tools_here = {tn for (s, tn), r in self.routes.items()
                          if s != sig and r.tries and (s == anc or anc in grain(s))}
            for tn in tools_here:
                gw, n = self.grain_weight(anc, tn, exclude=sig)
                if not n:
                    continue
                v = gw * GRAIN_DECAY
                if v >= LEARN_MIN and v > hit.get(tn, (0.0, ""))[0]:
                    hit[tn] = (v, f"grain:{anc}")
                    self._grain_hits.add((sig, tn))
                    self._grain_held.add((sig, tn))

        # ② 族里继承来的 —— 软的，要打折，而且只在①没给出更好选项时才算数
        for anc in kin(sig)[1:]:
            tools_here = {tn for (s, tn), r in self.routes.items()
                          if s != sig and r.tries and anc in kin(s)}
            for tn in tools_here:
                fw, n = self.family_weight(anc, tn, exclude=sig)
                if not n:
                    continue
                v = fw * FAMILY_DECAY
                if v >= LEARN_MIN and v > hit.get(tn, (0.0, ""))[0]:
                    hit[tn] = (v, f"kin:{anc}")

        return sorted([(k, v, s) for k, (v, s) in hit.items()],
                      key=lambda x: -x[1])

    # ---------------- 复盘否决（§25.3） ----------------
    def veto(self, sig: str, tool: str) -> None:
        """把一条全败的路拉黑。**只许复盘调** —— 当场记仇不是经验，是赌气。"""
        self.vetoes.add((sig, tool))

    def vetoed(self, sig: str, tool: str) -> bool:
        """这条路被复盘否决过吗。账本被拔掉 → 否决一并失效（经验是可拔的）。

        ── E2 补丁：长出来的桶要**继承**粗父的否决 ──
        否决集的键是 (旧桶名, 器官)。长出新桶后，同类问题的签名换成了
        新桶名，原样查询会查不到 —— 复盘刚拉黑的路，被自己的学习成果
        解了禁。所以这里**查的时候**动态继承：新桶自己没被否决过，
        但粗父被否决、且新桶在这条路上还**一次都没赢过** → 算被否决。
        新桶亲自赢过一次 → 解除继承（给它证明自己的机会，只给一次）。

        ⚠️ 继承放在查询时而不是 grow 时硬拷贝，有一个理由：无需持久化
        新数据 —— 睡眠存档只装回 vetoes 和自长桶，继承关系天然成立。
        """
        if not self.attached:
            return False
        if (sig, tool) in self.vetoes:
            return True
        parent = grown_parent(sig)
        if parent and (parent, tool) in self.vetoes:
            r = self.routes.get((sig, tool))
            if r is None or r.wins == 0:
                return True
        return False

    # ---------------- 观测 ----------------
    def stats(self) -> dict:
        return {
            "route_records": len(self.routes),
            "route_known": sum(1 for tn, r in self.routes.items()
                               if r.learned and tn[1] != MEMORY_ROUTE),
            # 下面四条是「程序恒为 0」的那一类 ★ —— 0.5B / 3B 接进来之后
            # 它们会立刻从 0 长起来，而现在只有真在学的系统才 > 0。
            "route_learned": self.learned,
            "route_used": self.used,
            "route_leaps": self.leaps,
            "route_explored": self.explored,
            # ---- §23 颗粒度阶梯 ----
            # 这两个数说的是「阶级的退路被走过几次」——
            # 它们**只有拆过桶才可能 > 0**：没拆桶的时候 grain() 恒空。
            "cls_grain_hits": len(self._grain_hits),
            "cls_grain_held": len(self._grain_held),
            # ---- §25.3 复盘否决 ----
            "route_vetoes": len(self.vetoes),
            # ★ E5：翻卡命中次数（记忆不是器官，单列 —— 见 MEMORY_ROUTE）
            "route_memory_uses": self.memory_uses,
        }

    def dump(self) -> list[str]:
        return [str(r) for r in
                sorted(self.routes.values(), key=lambda r: -r.weight)]
