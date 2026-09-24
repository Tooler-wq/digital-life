"""待核实候选账本 —— "我有一个答案，但不敢当成事实"。（规格 §18）

═══════════════════════════════════════════════════════════════════
  §17 留下的那个洞
═══════════════════════════════════════════════════════════════════

§17.3 说：独处时试错是不安全的，所以试出来的答案一律标"待核实"，
目标不结账。这句话是对的，但它只回答了**"不许做什么"**（不许当结论），
没回答**"接下来做什么"**。

结果就是那个答案被留在了 `goal.resolution` 里，然后就再也没有下文。
如果有一次工具正好解决了同一个目标，它顺带被纠正了（§17 的 SELFCORR）；
如果没这么巧，它就永远挂在那里 —— 一个没有出口的"待核实"。

这一章补的就是这个出口。

═══════════════════════════════════════════════════════════════════
  第一件事：待核实候选 ≠ 挂起的目标
═══════════════════════════════════════════════════════════════════

两者长得很像，行为完全不同。混为一谈，整个机制就塌了：

                    挂起的目标            待核实候选
    缺什么            缺答案                缺**证人**
    手上有啥          什么都没有            有一个答案（但不敢用）
    驱动量            urgency ↑             verify_urge ↑
    想的动作          "我得去查"            "我得找个机会说出来"
    出口              去查 / 去问           主动开口
    状态机            open / blocked        pending / verified / refuted / expired

    "我不知道 546×852 等于几"        → 挂起的目标
    "我觉得是 400000，但没人跟我说过对不对" → 待核实候选

**第二个才是真正像活物的那个。** 前者只需要"缺信息"，后者需要
"有一个信念，并且知道这个信念可能是错的" —— §9.3 的自我模型在这里
第一次落到了具体行为上。

═══════════════════════════════════════════════════════════════════
  第二件事：什么该进这张表
═══════════════════════════════════════════════════════════════════

    ① 独处时自己琢磨出来的答案           §17.3 的 tentative，来源=自己
    ② **可靠度过低的器官给的产出**        新增 —— 见下

②容易被忽略，但它是这条机制里最有价值的一格：

    器官的权威不是全有全无的。

    一个从来没失手过的器官（calc 算算术）→ 它的产出直接可用。
    一个历史上错过几次的器官（小模型、模糊记忆、瞎猜）→ 它的产出
    只能算"某个人这么说过"，不能算事实。

    对照真实架构：**0.5B 感知和 3B 表达的产出，本质上就是低可靠度器官的产出。**
    所以这一条不是抽象洁癖，它是那两层能不能安全接入的前提 ——
    没有这张表，小模型说的错话会直接变成记忆里的事实，而且事后追不回来。

═══════════════════════════════════════════════════════════════════
  第三件事：⚠️ 真值传染（truth contagion）—— 本章最硬的一条
═══════════════════════════════════════════════════════════════════

**一个待核实的候选，绝对不能被当作前提拿去用。**

比如它猜出 123×456 = 400000（错），还没核实。这时候有人问
"400000 的一半是多少" —— 这个问题**建立在那个未核实的值之上**。

    ✗ 程序会怎么做：400000 就在变量里，拿过来就算，返回 200000
    ✓ 活物该怎么做：**拒绝回答**，先把前提坐实

为什么这条必须写死？因为静默固化的危害**不止那一条错值**：

    错值本身错了 → 无所谓，一条脏数据
    错值被当成前提 → 依赖它的那个答案也错了
    那个答案又被当成前提 → 污染沿链向下传递，无限扩散
    而且**事后无法定位**：下游看起来全都自洽，只有源头是错的

一条待核实候选最多污染它自己；一旦允许它当输入，它污染的是整条推论链。
所以宁可不回答 —— **拒绝回答是可恢复的，接受被污染的前提是不可恢复的。**

程序里这个数（`taint_blocks`）恒为 0，因为它没有"未核实"这个概念。

═══════════════════════════════════════════════════════════════════
  第四件事：什么时候开口提
═══════════════════════════════════════════════════════════════════

这是本章最"生活"的一部分。程序会怎么做？—— 建个定时器，到点验证。
那是日志轮转，不是生命。

活物的做法要过三重门：

    门 1  必须有人在              —— 没人你说给谁听
    门 2  必须轮到你说话          —— 别人正说 / 你正说 → 闭嘴（复用 §8 门控）
    门 3  要么**语境相关**，要么**等太久了**

门 3 的两个触发方式，气质完全不同：

    语境相关（contextual）→ 自然。顺着话头提起来，人不会觉得突兀。
    等太久  （overdue）  → 生硬。突然插一句无关的，但它实在憋不住了。

    健康系统里 contextual 应该占多数。overdue 占比过高说明
    它没有说话的时机 —— 这时该修的是交互设计，不是调它的阈值。

还有一个必须有的机制：**被忽略会衰减。**

    提一次没人理 → verify_value ×0.75，它更不安，所以短期 urge 更高
    连提三次没人理 → 它学会"这件事在这人这里不重要" → 遗忘

没有这一条，它会永远絮叨同一件事。**执着和絮叨的区别就在这里：
执着的人会越来越不安，絮叨的人只是重复。**

═══════════════════════════════════════════════════════════════════
  第五件事：三条结案通路（按权威性排序）
═══════════════════════════════════════════════════════════════════

    ① 人确认 / 人否定     最权威。而且**只有这一条能写进自评表** ——
                          因为人回答的是"我答得对不对"，那是我的能力问题；
                          器官错了是器官的问题，不算我的（§16.2）。
    ② 更可靠的器官推翻     次之。低可靠器官的产出被高可靠器官否掉。
                          注意：**不写自评表**，只更新器官自己的可靠度。
    ③ 时间                 最弱。没人问、没人管 → 过期遗忘。

第 ③ 条值得单独说一句：**遗忘的不是事实，是"不确定性"本身。**
一件"我有个说法但没验证"的事，搁太久没人关心，它就该淡掉 ——
这不是丢弃信息，这是把"未决"这个状态本身消化掉。符合 §5「遗忘即概括」。
═══════════════════════════════════════════════════════════════════
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# ---- 参数（都是可以长出性格的数字，见 §18.6）----
WEAK_ORGAN = 0.45        # 器官可靠度低于此，且历史上有过失手 → 产出只算待核实
OVERDUE = 7.0            # 等这么久还没被核实 → 不管语境，硬提
OVERDUE_FLOOR = 0.12     # 但价值掉到这个以下就不再提了（提了也没人关心）
SPEAK_COOLDOWN = 3.0     # 两次主动提核实的间隔，别絮叨
BASE_TTL = 12.0          # 无人问津多久后开始考虑遗忘
IGNORED_PENALTY = 0.75   # 被忽略一次，这件事的重要性衰减多少
MAX_IGNORED = 3          # 说过但被无视这么多次 → 它认了，允许淡掉
MAX_SPEAK_URGE = 1.2

# ---- 语境匹配用的廉价分词（一次正则，不是一次推理）----
_NUM = re.compile(r"\d+")
_CN_RUN = re.compile(r"[\u4e00-\u9fff]+")
# 模板用字 —— 这些字几乎出现在所有问句里，留着会让"沾边"变成"全都沾边"
_TEMPLATE = set("等于多少是什么意思几怎么为在一的了这那吗呢着过就都也"
                "说我你他它好还不没和与能会要想去来对错是啊哦嗯个把被")
# 问句尾巴 —— 剥掉之后剩下的才是实词
_TAILS = ("等于多少", "等于几", "是什么意思", "是啥", "是什么", "多少",
          "长什么样", "该怎么算", "怎么算")
# 高频 2-gram —— 光靠 2-gram 会有误命中，这些词一律不算"沾边"
_COMMON = {"今天", "天天", "天气", "一个", "这个", "那个", "时候", "可以",
           "应该", "我们", "你们", "他们", "现在", "以后", "觉得", "知道",
           "已经", "反正", "其实", "所以", "但是", "然后", "就是"}


def keywords(text: str) -> set[str]:
    """把一个句子变成一组可比较的关键词。

    不需要理解，只需要能判"这两句话在说同一件事吗"。
    数字整段保留（最强信号），中文剥掉模板用字后取 2-gram。

    ⚠️ 这是整章最糙的一处，也是下一步最该换掉的一处：
    2-gram 会有误命中（"今天天气"和"天气不错"共享"天气"）。
    生产环境该换成 IDF 加权或一张实词表。见 §18.9 待定问题。
    """
    ks: set[str] = set()
    t = text or ""
    for tail in _TAILS:
        t = t.replace(tail, " ")
    for m in _NUM.findall(t):
        if len(m) >= 2:               # 单位数字噪声太大，不要
            ks.add(m)
    for run in _CN_RUN.findall(t):
        core = "".join(ch for ch in run if ch not in _TEMPLATE)
        for i in range(len(core) - 1):
            bg = core[i:i + 2]
            if bg not in _COMMON:
                ks.add(bg)
    return ks


@dataclass
class Candidate:
    """一个"我觉得是这样，但不敢确定"的答案。"""

    cand_id: str
    claim: str                   # 那个答案本身
    query: str                   # 它是在回答什么问题
    sig: str                     # 任务签名（决定要不要写自评表）
    origin: str                  # guess（自己琢磨的）/ weak_organ（低可靠器官给的）
    goal_id: str = ""
    source: str = ""             # 来源器官名（weak_organ 时）
    born_at: float = 0.0         # 模拟时钟
    epoch: int = 0               # 产生它时的"器官纪元"（见 toolbox.epoch）
    self_conf: float = 0.5       # 产生时它对自己的信心
    verify_value: float = 0.55   # 有多值得核实（0..1）—— 决定会不会被遗忘
    state: str = "pending"       # pending / verified / refuted / expired
    brings: int = 0              # 被主动提起过几次
    ignored: int = 0             # 提起了但没得到回应几次
    last_brought: float = -999.0
    witness: str = ""            # 最后是谁结的案（owner / 器官名 / time）
    truth: str = ""              # 核实后拿到的真值（如果有）
    resolved_at: float | None = None
    topics: frozenset = frozenset()
    # ---- §22 ----
    # 判断**当时**有几个来源说了什么 —— (来源名, 说法) 的列表。
    # ⚠️ 这一格是"判断经验"能学出来的唯一通道：
    #   犹豫的时候它只敢**暂挂**，不敢定案，所以那一刻学不到东西；
    #   等真正的锚（人 / 更可靠的器官 / 时间）到了、案子结了，
    #   才回头把当时那几张嘴里**谁对谁错**记下来。
    weighed: tuple = ()

    @property
    def is_pending(self) -> bool:
        return self.state == "pending"

    @property
    def touches_efficacy(self) -> bool:
        """结案时该不该写进自评表。

        ⚠️ 只有"我自己琢磨出来的"才算我的。
        器官给的东西，对了不算我的功劳，错了也不算我的错 —— §16.2 同一铁律。
        """
        return self.origin == "guess"

    def __str__(self) -> str:
        tag = {"guess": "自猜", "weak_organ": "弱器",
               "kin_route": "借路", "judged": "判过"}.get(self.origin,
                                                          self.origin)
        mark = {"pending": "?", "verified": "✓", "refuted": "✗",
                "expired": "…"}.get(self.state, self.state)
        extra = ""
        if self.state == "pending" and (self.brings or self.ignored):
            extra = f" 提起{self.brings}次(被忽略{self.ignored})"
        if self.state in ("verified", "refuted"):
            extra = f"  证人={self.witness}"
        return (f"{mark} {self.cand_id} [{tag}] 「{self.query}」→「{self.claim}」"
                f"  价值={self.verify_value:.2f}{extra}")


class PendingLedger:
    """待核实候选的唯一账本。

    三个对象都在这里：候选本身、真值隔离（taints）、以及"该不该开口"的判断。
    """

    def __init__(self, overdue: float = OVERDUE, ttl: float = BASE_TTL,
                 cooldown: float = SPEAK_COOLDOWN, on_settle=None,
                 on_verified=None):
        self.cands: dict[str, Candidate] = {}
        self._n = 0
        self.overdue = overdue
        self.ttl = ttl
        self.cooldown = cooldown
        # §22：结案后的回调（判断经验靠它学习）。用回调而不是直接 import judge，
        # 是为了守住本层的边界 —— 本层**不主动改别的层**，只把事实报出去。
        self.on_settle = on_settle
        # §25.1：核实成功后的回调（知识内化靠它写事实卡）。
        # 同样只报事实不动手 —— 有没有资格成卡（有没有证人、铁律过不过），
        # 是 FactLedger 自己的事，本层不越权。
        self.on_verified = on_verified

        # ---- 观测（§18.7）----
        self.got = 0                 # 一共产生过多少条不确定的信念
        self.taint_blocks = 0        # ★ 拦下"拿未核实值当前提"的次数（程序恒为 0）
        self.expired = 0
        self.brought = {"contextual": 0, "overdue": 0}

    # ═══════════════ 一、产生 ═══════════════
    def add(self, claim: str, query: str, sig: str, origin: str,
            now: float, goal_id: str = "", source: str = "",
            self_conf: float = 0.5, verify_value: float = 0.55,
            epoch: int = 0, weighed: tuple = ()) -> Candidate:
        """记下一条"我觉得是这样，但不敢确定"。

        verify_value 决定它会活多久：
            有人在依赖它（下游会用到这个值）→ 高，永不遗忘
            纯好奇、没人关心               → 低，迟早淡掉

        epoch 是产生它时的器官纪元。它让"等等，现在有更好的手段了"
        这件事可以被自动识别出来 —— 见 organs/toolbox.py。
        """
        self._n += 1
        c = Candidate(cand_id=f"c_{self._n:03d}", claim=str(claim),
                      query=query, sig=sig, origin=origin, goal_id=goal_id,
                      source=source, born_at=now, epoch=epoch,
                      self_conf=self_conf, verify_value=verify_value,
                      topics=frozenset(keywords(query)), weighed=weighed)
        self.cands[c.cand_id] = c
        self.got += 1
        return c

    def stale_for_goal(self, goal_id: str, epoch: int) -> bool:
        """这个目标上的待核实候选，是不是在**当前手段条件下**产生的。

        是 → 别再重复推进了：它已经有一个说法在等着验证，
             在手段没变的情况下再猜一次，只是多产生一个候选而已。
        否 → 有了新手段（新器官接上了）→ 值得重开。
        """
        pend = self.by_goal(goal_id)
        return bool(pend) and all(c.epoch == epoch for c in pend)

    def get(self, cand_id: str) -> Candidate | None:
        return self.cands.get(cand_id)

    def open(self) -> list[Candidate]:
        return [c for c in self.cands.values() if c.is_pending]

    def by_goal(self, goal_id: str) -> list[Candidate]:
        return [c for c in self.open() if c.goal_id == goal_id]

    # ═══════════════ 二、真值隔离 ═══════════════
    def taints(self) -> list[str]:
        """当前所有"不能被当作事实使用"的值。

        这是 §18.3 的实现：一个值只要还在待核实状态，
        就不许进入任何新的推论。
        """
        return [c.claim for c in self.open() if c.claim]

    def check_taint(self, text: str) -> list[Candidate]:
        """这句话有没有建立在某个**不能当事实用**的值上。

        纯字符串包含 —— 一次扫描，不是一次推理。但它是整章最硬的一道闸。

        ⚠️ §19 补了一类：**已经被证伪的值也算。**

        这件事一开始漏了，漏得还挺隐蔽。原来的判定只看"还在待核实的"，
        于是出现这么一条荒唐的路：

            400000 被推翻了（真值 56088）→ 它不再是 pending → 闸门不再拦它
            → 下次有人拿 400000 当前提，它照样接过来算
            → **它明明已经知道这个数是错的，却还是用了**

        "我还没验证"和"我已经知道它是错的"是两件事，但拦它们的理由是同一条：
        **都不能进新推论**。而且后者更硬 —— 前者顶多是不知道，
        后者是明知故犯。所以两类都拦，只是处理方式不同：
            pending → 拒绝，然后去把它坐实
            refuted → 拒绝，而且**当场就把真值说出来**

        返回的候选里，state 会告诉你它属于哪一种。
        """
        hit = []
        t = text or ""
        for c in self.cands.values():
            if c.state not in ("pending", "refuted"):
                continue
            if not c.claim:
                continue
            if c.claim in t:
                hit.append(c)
        # 待核实的排在前面：不确定的更需要解释，已证伪的直接给答案就行
        hit.sort(key=lambda c: c.state != "pending")
        return hit

    def note_taint_block(self, cand: Candidate, now: float) -> None:
        """被拦下本身是个信号：有人在用这个东西 → 它变得更重要了。

        这条很容易漏。被依赖会让一件事从"我自己瞎想"升级成"这事得坐实"，
        所以 verify_value 直接拉高 —— 之后它就不会被遗忘了。

        （对已证伪的值无效 —— 它已经没有"要不要坐实"这个问题了。）
        """
        self.taint_blocks += 1
        if cand.state != "pending":
            return
        cand.verify_value = 1.0
        cand.last_brought = max(cand.last_brought, now - self.cooldown)

    # ═══════════════ 三、开口的时机 ═══════════════
    def age(self, c: Candidate, now: float) -> float:
        return max(0.0, now - c.born_at)

    def urge(self, c: Candidate, now: float) -> float:
        """有多想说。时间是主要来源。

        刻意做成"越久越急"，而不是"越重要越急" ——
        因为重要的东西一开始就重要，只有**拖着没结果**才会让人坐立不安。
        """
        t = min(1.0, self.age(c, now) / self.overdue)
        u = 0.45 * c.verify_value + 0.55 * t
        u *= 1.0 + 0.10 * min(c.brings, 2)      # 提过没人理 → 短期更不安
        return min(MAX_SPEAK_URGE, u)

    def match(self, c: Candidate, heard: str) -> float:
        """当前这句话和这条候选有多沾边。0 = 完全无关，1 = 明显在说同一件事。

        廉价到可以每 tick 跑一次：一次正则 + 一次集合交集。注意它判的是
        "**是不是同一件事**"，不是"是不是同一个意思" —— 后者需要模型，
        而门 3 每 tick 都要跑，不能有模型。
        """
        if not heard:
            return 0.0
        k = keywords(heard)
        if not k:
            return 0.0
        shared = k & c.topics
        if not shared:
            return 0.0
        nums = {x for x in c.topics if x.isdigit()}
        if nums:
            hit = len(nums & k)
            if hit >= len(nums):            # ★ 数字全对上 → 强命中，几乎不会误判
                return 1.0
            if hit >= max(1, len(nums) - 1):
                return 0.6
            return 0.15                     # 讲了数字但对不上，不算
        # 没有数字可比 → 只能靠实词。1 个 2-gram 就算沾边，多一个加一点
        return min(1.0, 0.55 + 0.15 * (len(shared) - 1))

    def pick(self, heard: str, now: float, someone_here: bool,
             channel_free: bool) -> tuple[Candidate | None, str]:
        """三重门。返回 (候选, 触发方式) —— 触发方式 ∈ contextual / overdue / ""。

        ⚠️ 门 1 门 2 是硬条件，不可绕过：
            没人在场，说了没意义；别人正在说，说了是插嘴。
        这两条不是"优化"，是 §8 门控在这条通路上的延伸。

        门 3 的两种触发，气质完全不同：
            contextual  顺着话头提   自然
            overdue     憋不住才提   生硬
        """
        if not someone_here or not channel_free:
            return None, ""
        if now - max((c.last_brought for c in self.open()), default=-999.0) \
                < self.cooldown:
            return None, ""                    # 刚说过，别絮叨
        if now < 0:
            return None, ""

        pend = self.open()
        if not pend:
            return None, ""

        # ---- 第一优先：顺着话头提（自然）----
        ctx = [(self.match(c, heard), c) for c in pend]
        ctx = [(m, c) for m, c in ctx if m >= 0.5 and self.urge(c, now) >= 0.18]
        if ctx:
            # 同时命中多条时，先提更值钱的那条 —— 但注意用 max 而不是 sort，
            # 一次只说一件事（注意力稀缺，§9.5）
            return max(ctx, key=lambda p: p[1].verify_value)[1], "contextual"

        # ---- 第二优先：实在憋不住了（生硬）----
        stale = [c for c in pend
                 if self.age(c, now) >= self.overdue
                 and c.verify_value >= OVERDUE_FLOOR]
        if stale:
            # 排序键要写全，不能只按 urge：urge 里有 min(1.0, age/overdue)，
            # 等太久之后会**饱和成同一个值**，这时候 max() 就退化成
            # "看字典顺序决定先说哪件事" —— 那是随机的。补上价值和时间。
            return max(stale, key=lambda c: (self.urge(c, now),
                                             c.verify_value,
                                             -c.born_at)), "overdue"

        return None, ""

    def note_brought(self, c: Candidate, now: float, mode: str) -> None:
        c.brings += 1
        c.last_brought = now
        self.brought[mode] = self.brought.get(mode, 0) + 1

    def note_ignored(self, c: Candidate) -> None:
        """提起了，没人接。

        这不是空操作：被忽略会让这件事**在它心里变轻** ——
        连提三次没人理，它就该学会这件事在这人这里不重要。
        """
        c.ignored += 1
        c.verify_value *= IGNORED_PENALTY

    # ═══════════════ 四、结案（三条通路） ═══════════════
    def verify(self, cand_id: str, ok: bool, now: float,
               witness: str, truth: str = "") -> dict:
        """结案。返回一份"接下来该发生什么"的说明，由上层决定怎么落地。

        ⚠️ 返回字典里有两个容易混淆的键，注意区分：
            resolved  这次结案**动作**成功了没有
            ok        那条**说法**最后是真的还是假的

        上面那个 `ok=False` 表示"被否定了"，它是一个**成功**的结案；
        这里返回的 `resolved=False` 才表示"这次结案没做成"。
        把两者混起来，就会把每一次正确的否定都当成失败处理 ——
        这个坑我自己踩过。

        刻意不在这里直接改自评表 / 目标 —— 那些是别的层的职责。
        """
        c = self.cands.get(cand_id)
        if c is None or not c.is_pending:
            return {"resolved": False, "ok": False,
                    "reason": "候选不存在或已结案"}
        c.state = "verified" if ok else "refuted"
        c.witness = witness
        c.truth = truth
        c.resolved_at = now
        # ★ §22：结案了 —— 把"当时那几张嘴里谁对谁错"报出去。
        #   这是判断经验**唯一**的学习时机（犹豫那一刻学不到，见 Candidate.weighed）。
        if self.on_settle is not None and c.weighed:
            self.on_settle(c, ok, truth)
        # ★ §25.1：核实**成功** —— 把这条被坐实的说法报出去（写事实卡）。
        #   ⚠️ 只在 ok=True 时报：被推翻的说法写成卡就是往账本里投毒。
        if ok and self.on_verified is not None:
            self.on_verified(c, truth)
        return {
            "resolved": True,
            "cand": c,
            "ok": ok,
            "witness": witness,
            "truth": truth,
            # 只有"自己琢磨的"才动自评表（§16.2 铁律的延续）
            "touches_efficacy": c.touches_efficacy,
            # 被否掉的：光删掉是浪费 —— 它现在知道自己错了，
            # 应该派生一个"那我到底该怎么算"的追索目标
            "derive_intent": (f"搞清楚「{c.query}」到底该怎么算"
                              if not ok and c.origin == "guess" else ""),
            "weak_organ": c.source if (not ok and c.origin == "weak_organ") else "",
        }

    def settle_by_goal(self, goal_id: str, truth: str,
                       witness: str, now: float) -> list[dict]:
        """某个目标后来被可靠地解决了 → 顺带结掉挂在它上面的待核实候选。

        这就是 §17 那个 SELFCORR 时刻的正式化：
        它自己走完一圈拿到了正确值，于是**自己把自己之前那个错答案纠正了**，
        没有经过任何人。
        """
        out = []
        for c in self.by_goal(goal_id):
            ok = c.claim in str(truth)
            out.append(self.verify(c.cand_id, ok, now, witness, truth))
        return out

    def life(self, c: Candidate) -> float:
        """这条不确定的信念还能活多久。

        ⚠️ 注意 `(1 + 0.5 * brings)` 这一项 —— 它看着不起眼，
        但它是"执着"和"被忽视"之间那个平衡点：

            开过口的东西活得久一些（它在人那里露过面，不该悄悄淡掉）
            但每被忽略一次，verify_value 就掉一档（§18.4）
            两个效应叠起来 → 提起 → 变轻 → 再提起 → 更轻 → 终于淡掉

        也就是说，**它不会一次就放弃，也不会永远絮叨。**
        """
        return self.ttl * (0.6 + c.verify_value) * (1.0 + 0.5 * c.brings)

    def reap(self, now: float) -> list[Candidate]:
        """过期。**遗忘的不是事实，是"不确定性"本身。**

        ⚠️ 但有两条不许忘的规矩，它们不是优化，是诚实性的要求：

            ① 有人在依赖它（下游会拿它当输入） → 不许忘。
               忘了它就等于把污染源藏起来。
            ② **已经开口说过的** → 不许悄悄忘（除非被无视三次以上）。
               它当众说过"我觉得是 X"，然后自己偷偷把这句话删了 ——
               那不叫遗忘，那叫说话不算数。

        所以真正会被淡掉的，只有一种：**从没机会说、也没人问过的那种。**
        忘的不是那条事实，是它自己那个悬着的不确定 ——
        没人关心过这件事，就没有理由一直挂着它。
        """
        gone = []
        for c in list(self.open()):
            if c.verify_value >= 0.95:                  # ① 有人在依赖
                continue
            if c.brings > 0 and c.ignored < MAX_IGNORED:
                continue                                # ② 说过的，等人回应
            if self.age(c, now) > self.life(c):
                c.state = "expired"
                c.witness = "time"
                c.resolved_at = now
                self.expired += 1
                gone.append(c)
        return gone

    # ═══════════════ 观测 ═══════════════
    def stats(self, now: float = 0.0) -> dict:
        st: dict[str, int] = {}
        for c in self.cands.values():
            st[c.state] = st.get(c.state, 0) + 1
        pend = self.open()
        ctx = self.brought.get("contextual", 0)
        od = self.brought.get("overdue", 0)
        return {
            "got": self.got,
            "pending": st.get("pending", 0),        # ★ 程序里恒为 0
            "verified": st.get("verified", 0),
            "refuted": st.get("refuted", 0),
            "expired": st.get("expired", 0),
            "brings": ctx + od,
            "contextual": ctx,
            "overdue": od,
            "contextual_ratio": (ctx / (ctx + od)) if (ctx + od) else 0.0,
            "taint_blocks": self.taint_blocks,      # ★ 程序里恒为 0
            # ★ 最久的一条挂了多久 —— 这个数一直涨 说明它没有说话的时机
            "max_staleness": max((round(self.age(c, now), 1)
                                  for c in pend), default=0.0),
        }

    def dump(self) -> list[str]:
        return [str(c) for c in sorted(self.cands.values(),
                                       key=lambda c: -c.born_at)]
