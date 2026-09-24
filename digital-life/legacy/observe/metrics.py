"""观测仪 —— 「它有没有变好」和「它还活着吗」的唯一判据。（规格 §14.5 / §15.3）

═══════════════════════════════════════════════════════════════════
  为什么必须有这个东西
═══════════════════════════════════════════════════════════════════

前面 §16–§19 加了一堆机制，每一个都能跑、都有 demo。但有一个前提
一直没被检验过：**它到底有没有按设计在跑。**

    没有曲线的时候，你只能读 demo 的输出文字，然后相信它。
    而「相信它」正是这个项目从头到尾在防的那件事 ——
    对 0.5B、对 3B、对器官产出，我们都要求留档核实，
    却唯独对自己的内核网开一面。

所以这一步不是「加个 dashboard」。它是**给内核本身装上那道闸**。

═══════════════════════════════════════════════════════════════════
  两条铁律，写错任何一条，这个观测仪本身就是个污染源
═══════════════════════════════════════════════════════════════════

  ① **观测不干涉。** 只读 `stats()`，绝不调用任何会改状态的方法。

     这不是洁癖。想想 §15.2 的拔掉测试：如果「观测」会写自评表、
     会推目标、会记器官调用，那你测到的就是**被观测行为改变过的系统**，
     所有曲线都不作数。一个会写状态的观测仪比没有观测仪更糟 ——
     因为它给你的是假证据。

  ② **不画假曲线。** 没接上的指标就明确标「未接入」，并写清楚为什么。

     一条画出来的假曲线比没有曲线糟糕得多。没有曲线时你知道自己不知道；
     有一条假曲线时，你会拿它去做判断。§18.3 说的「下游看起来全都自洽地错」
     在这儿是同一个道理，只不过错的是**关于它自己的判断**。

     所以下面 METRICS 表里带着 `wired=False` 的项，是故意留着的 ——
     它们是一张「我还欠着什么」的清单，不是待办装饰。

═══════════════════════════════════════════════════════════════════
  怎么才算「活着」（§15.3 的可操作版本）
═══════════════════════════════════════════════════════════════════

§14.5 测「变强」，§15.3 测「活着」，两组并列不要混。这里给一条可操作的判据：

    三条曲线同时平了，它就死了：
        ① 没人提问时还有没有自发行为     （autonomy_rate）
        ② 有没有它自己想要的东西         （self_initiated_tools）
        ③ 有没有「拿不准」的时刻           （abstained + pending_open）

    注意第 ③ 条反直觉：**一个从不犹豫、从不承认不知道的东西，
    哪怕第①②条很热闹，也不是活的** —— 那是一个永远在输出的程序。
    生命性和确定性是反着的：确定性越高，越像机器。
"""
from __future__ import annotations

from dataclasses import dataclass, field


# ═══════════════════════════════════════════════════════════════
#  指标登记表
# ═══════════════════════════════════════════════════════════════
@dataclass
class Metric:
    key: str
    name: str             # 中文名
    group: str            # 认知 / 生命 / 经验 / 判断 / 分类 / 诚实 / 思维
    spec: str             # 规格出处
    how: str              # 怎么算
    good: str             # 好系统长什么样
    program: str          # 程序里是什么样（★ = 恒为 0，这是最有力的那种）
    wired: bool = True
    why_not: str = ""     # 没接上的原因 —— 必须写，不许留空
    key_alive: bool = False   # 是不是「活着」三判据之一
    # 这个指标依赖被测对象身上哪些属性。缺了就是「本次运行没提供」 ——
    # 这也是「不画假曲线」的一部分：宁可在报告里写「没接上」，
    # 也不要画一条因为没人喂数据而永远为 0 的线
    needs: tuple = ()


METRICS: list[Metric] = [
    # ── 认知：测「变强」（§14.5）─────────────────────────────
    Metric("reflex_hit_rate", "反射命中率", "认知", "§14.5",
           "被反射层直接解决的比例", "单调上升", "从 0 开始长",
           needs=("engine",)),
    Metric("goal_persist_rate", "目标续航率", "认知", "§14.5",
           "挂起过的目标最终被完成的比例", "单调上升", "恒为 0"),
    Metric("self_correct_rate", "自纠率", "认知", "§14.5 §17.7",
           "无人纠正时自己发现自己错、并改掉的比例", "上升后趋稳", "恒为 0"),
    Metric("transfer_rate", "迁移率", "认知", "§14.5 §16.4",
           "没见过的签名直接走求助（不重交学费）的例数占比", "上升", "恒为 0"),
    Metric("meta_calib", "元认知校准", "认知", "§14.5",
           "自评表说的自信 vs 实际做对的比例（越接近 1 越好）",
           "上升", "无意义（它的自信是硬编码的）"),

    # ── 生命：测「活着」（§15.3）─────────────────────────────
    Metric("autonomy_rate", "自主性率", "生命", "§15.3 §17.6",
           "无外部输入时单位时间的自发行为数", "> 0 且随驱力周期波动",
           "★ 恒为 0 —— 没人提问时它不动", key_alive=True,
           needs=("agency",)),
    Metric("self_initiated_tools", "自发工具调用", "生命", "§17.6",
           "由目标驱动、而非提问驱动的工具调用数", "> 0",
           "★ 恒为 0 —— 验收 §17 的唯一硬标准", needs=("agency",)),
    Metric("alive_uncertainty", "犹豫率", "生命", "§19",
           "说过「我不知道」+ 当前挂着未决候选的比例",
           "> 0 —— 永远不会犹豫的东西不是活的",
           "★ 恒为 0：它永远有话说，哪怕说的是编的", key_alive=True,
           needs=("agency",)),

    Metric("replay_free", "重放不可复现", "生命", "§15.3",
           "同种子重跑，轨迹是否必然分歧", "必然分歧",
           "完全一致", wired=False,
           why_not="需要跑两个同种子的实例再逐帧比对。当前 demo 都是单实例，"
                   "而且用的是模拟时钟 —— 必须先把真熵源和双实例 runner 做出来"
                   "（§15.4 禁止固定种子，所以这件事要同时改时钟层）"),
    Metric("individuation", "个体化距离", "生命", "§15.3",
           "同源实例跑 N 天后的状态距离", "单调增大后趋稳",
           "恒为 0", wired=False,
           why_not="**工具已经有了**：指纹与距离在 observe/identity.py，双实例"
                   "长跑在 run_grow.py（『戊 · 影子』臂）。卡住的不再是量级，"
                   "是**熵源** —— 当前 harness 的剧本与时钟都是确定的，两个"
                   "同起点的实例会逐字长成同一本账，距离恒 0。等 §15.4 的"
                   "真熵源落地，这条才有真读数"),
    Metric("time_texture", "时间质感", "生命", "§15.3",
           "等待/被忽略时的行为，与忙碌时的差异程度", "可见焦躁/沉默/试探",
           "无差别", wired=False,
           why_not="当前已经有等待与被忽略的**事件**（demo_verify 的 IGNORED / "
                   "EXPIRE），但要算成「差异程度」需要一个基线："
                   "同等时长的忙碌期。现在缺一个「什么都不发生」的对照组"),
    Metric("attachment_split", "依恋分化", "生命", "§15.3",
           "对不同说话人的响应差异随历史的增长", "增长", "无差别", wired=False,
           why_not="需要多个说话人。当前世界模型只有一个 owner（"
                   "Perceiver 的 speaker 字段已经预留了，但剧本里没别人）"),
    Metric("state_viscosity", "状态黏度", "生命", "§15.3",
           "昨天的心情对今天判断的影响", "有，且可测", "无", wired=False,
           why_not="需要跨「天」的状态延续。当前每次运行都是全新进程，"
                   "记忆虽然落盘，但驱力/情绪不落盘 —— 这一条要等 §15.4 的"
                   "「状态只能向前、不能回滚」真正落成持久化之后才算得出来"),

    # ── 经验积累：§21 ─────────────────────────────────────
    #
    # ⚠️ 这几条是「经验有没有在起作用」的直接证据，而且**在同一次运行里**
    #    就能看到它们从 0 长起来 —— 和前面那些要长跑才看得出的指标不同。
    #
    # ⚠️ 全部 needs=("engine",)：通路账本挂在应答通路上，
    #    demo_autonomy 没有应答通路，这几条必须老实标「这一轮没量」。
    Metric("route_learned", "新学会的路", "经验", "§21",
           "「某类问题 → 某器官」第一次被走通的次数", "> 0",
           "★ 恒为 0 —— 程序里没有「通路」这个概念", needs=("engine",)),
    Metric("route_used", "经验参与了决策", "经验", "§21",
           "走某条路时、账本上已经有一条过线的记录",
           "> 0 且随经历上升",
           "★ 恒为 0 —— 程序每次都要重新决定走哪条", needs=("engine",)),
    Metric("route_explored", "靠经验去试的次数", "经验", "§21",
           "配置里没有这一类，靠族里学到的路兜底去试的次数", "> 0",
           "★ 恒为 0 —— 配置没写就是没有，不会想到去别处找",
           needs=("engine",)),
    Metric("route_leaps", "能力边界被扩出去", "经验", "§21",
           "那其中**试通了**的次数（配置里从没有过这一类）", "> 0",
           "★ 恒为 0", needs=("engine",)),

    # ── 犹豫与判断：§22 ──────────────────────────────────
    #
    # ⚠️ 这一组的命门和 §21 一样：两条通路（engine / agency）**共用同一个
    #    Judge**，所以读数必须按对象身份去重，否则同一个计数器被加两遍，
    #    又是铁律 ② 说的假曲线。见 `_judge_totals()`。
    #
    # ⚠️ 全部 needs=("engine",)：判断层挂在应答通路上（agency 只是共用它）。
    #    demo_autonomy 没有应答通路，这几条必须老实标「这一轮没量」。
    Metric("hesitated", "拿不准没急着交", "判断", "§22",
           "碰上「不硬」的说法、于是停下来多要来源的次数", "> 0",
           "★ 恒为 0 —— 它第一个说法就是答案，从不回头", needs=("engine",)),
    Metric("gathered", "犹豫后多要的来源", "判断", "§22",
           "犹豫时额外问到的说法条数", "> 0",
           "★ 恒为 0 —— 它不会为了一个答案再去问一遍", needs=("engine",)),
    Metric("judged", "判断定案", "判断", "§22",
           "有硬锚支持、当成了事实的次数（adopt）", "> 0",
           "★ 恒为 0 —— 它没有「这件到底对不对」这个动作", needs=("engine",)),
    Metric("discarded", "判成错", "判断", "§22",
           "有硬锚明确否定、被扔掉的次数（discard）", "> 0",
           "★ 恒为 0", needs=("engine",)),
    Metric("voted_but_held", "一致但不敢当事实", "判断", "§22",
           "多个来源说法一致、但没有硬锚，于是只留档没敢信的次数",
           "> 0 —— 票数再高也不是锚（边界二）",
           "★ 恒为 0 —— 它只看多数，多数就信", needs=("engine",)),
    Metric("judge_settled", "结案后结算", "判断", "§22",
           "候选被验证坐实时，回来结算「这一类该信谁」的次数",
           "> 0 —— 经验只在**结案**时学，不在犹豫时学",
           "★ 恒为 0 —— 它没有「事后再回头看」这件事", needs=("engine",)),
    Metric("judge_learned", "判断经验过线", "判断", "§22",
           "某个来源在某类问题上**刚跨过可信线**的次数（一条只记一次）", "> 0",
           "★ 恒为 0", needs=("engine",)),
    Metric("judge_exp", "判断经验条数", "判断", "§22",
           "「某类问题 → 某来源」被记下来的条数（含还没过线的）",
           "> 0 且随经历上升",
           "★ 恒为 0 —— 它没有「谁值得信」这个概念", needs=("engine",)),

    # ── 任务分类的颗粒度：§23 ────────────────────────────
    #
    # ⚠️ 这一组和前几组不一样：它量的不是"它会不会"，是**地板平不平**。
    #    §21 和 §22 两块肌肉都按"类别"记账，桶一粗，两章的肌肉同时白练。
    #    所以这一组的读数是那两章能不能成立的**前提**。
    #
    # ⚠️ 全部 needs=("engine",)：分类是模块级的全系统共用表，
    #    但 demo_classify 只搭应答通路，所以按 engine 供数。
    Metric("cls_peeked", "★ 分类偷看过结果", "分类", "§23",
           "分类时瞄了一眼「上次谁答对了」的次数",
           "**必须恒为 0**",
           "★ 恒为 0，而且**不是「还没接上」，是结构上够不着** —— "
           "`signature_at()` 的入参只有 text，结果没有通道能进来",
           needs=("engine",)),
    Metric("cls_fine_cats", "拆出来的细桶个数", "分类", "§23",
           "真的被拆开的细桶有几个（拔掉细分类会掉到 0）",
           "> 0",
           "0 —— 程序里所有数字问题共用一个桶", needs=("engine",)),
    Metric("cls_grain_hits", "★ 退到粗桶去借路", "分类", "§23",
           "细桶还没样本、于是退到粗一级的桶借路的次数", "> 0",
           "★ 恒为 0 —— 程序里没有「粗细两级」这个概念，不知道往哪儿退",
           needs=("engine",)),
    Metric("cls_grain_held", "★ 退回粗桶、且它够厚", "分类", "§23",
           "上面那些退路里，粗桶证据**过线**（于是它敢试）的次数",
           "≤ 上面的数",
           "★ 恒为 0", needs=("engine",)),
    Metric("cls_grown", "自己长出来的细桶", "分类", "§25.2",
           "复盘发现「同类反复撞墙」后长出的新桶数 —— 桶会自己分裂了",
           "> 0（撞够了墙就长）",
           "★ 恒为 0 —— 桶是手写的，永远不会变",
           needs=("engine",)),

    # ── 自主学习：§25 ────────────────────────────────────
    #
    # 自主学习 = 不靠人喂：发现不会（§16 缺口）→ 自己补（§17 工具）
    # → 验证（§18/§22 锚）→ **沉淀**（本章：事实卡 / 长桶 / 经验卡）。
    # 本章补的是最后那环。三本账都是单例（不按通路去重）——
    # 它们本来就不挂在 engine / agency 上，是 Life 身上的独立器官。
    Metric("facts_learned", "★ 学会的知识", "学习", "§25.1",
           "被核实过的说法沉淀成事实卡的次数", "> 0",
           "★ 恒为 0 —— 查过的答案不会留下任何东西", needs=("facts",)),
    Metric("facts_uses", "免问外人答对", "学习", "§25.1",
           "翻卡命中、没惊动任何外部器官的次数 —— 内化的经济收益",
           "> 0 且随事实卡增长",
           "★ 恒为 0 —— 同一个问题每次都要重新花钱", needs=("facts",)),
    Metric("facts_blocked", "★ 无证人被拒收", "学习", "§25.1",
           "没有证人的说法想成卡、被铁律拦下的次数", "≥ 0（有器官瞎说就该 > 0）",
           "恒 0 —— 没有卡账本，也就没有这道闸", needs=("facts",)),
    Metric("facts_cards", "事实卡张数", "学习", "§25.1",
           "账本上现存的知识总量（会遗忘、会淘汰）", "缓增、有界",
           "恒 0", needs=("facts",)),
    Metric("learn_reflections", "★ 复盘次数", "学习", "§25.3",
           "空闲时回头审视撞墙台账的次数", "> 0（闲了就想）",
           "★ 恒为 0 —— 它从不回头看自己", needs=("lessons",)),
    Metric("learn_vetoes", "★ 复盘否决的路", "学习", "§25.3",
           "连试零通的路被复盘拉黑（只改排序，不改信任）的条数", "> 0",
           "★ 恒为 0 —— 同一条死路每次都要重新撞一遍", needs=("lessons",)),
    Metric("learn_lessons", "★ 经验卡张数", "学习", "§25.3",
           "复盘写下的、人读得懂的结论总数 —— 「想了想」必须留下痕迹",
           "> 0 且能读出道理",
           "★ 恒为 0", needs=("lessons",)),
    Metric("learn_misses", "撞墙总数", "学习", "§25.3",
           "弃答 / 问人 / 工具全败的累计次数（复盘的原料，去重前）",
           "随经历增长，复盘后增速变慢",
           "恒 0（它没有「撞墙」这个概念）", needs=("lessons",)),

    # ⚠️ §26：这三条**不需要 `needs`**，也不该进 unavailable ——
    #    没装导师时它们读 0，那是**真值 0**（没人可问 → 没有借来的话），
    #    不是"缺数据源"。这和"程序里恒为 0"是两件事，别混。
    Metric("mentor_asked", "★ 问过人的次数", "学习", "§26",
           "导师器官被调用的总次数 —— 「借别人的经历」要付的那份成本",
           "> 0（旁边有人、且它开口了）",
           "恒 0 —— 它不会开口问人", needs=("toolbox",)),
    Metric("mentor_borrowed", "★ 借来的话", "学习", "§26",
           "待核实账本里来自**人**的证词条数 —— 问了人、还没人点头的那些",
           "≥ 0（借来的话只能算证词，不许当事实）",
           "恒 0 —— 它没有「问人」这件器官"),
    Metric("mentor_cards", "借来的话成卡数", "学习", "§26",
           "人说的话最后**过了证人闸**、沉成事实卡的条数",
           "≤ mentor_borrowed（差额就是没人点头的那些）",
           "恒 0"),

    # ── 接活：§27 ────────────────────────────────────────
    #
    # 体检问"你还活着吗"，接活问"这件事你办得了吗"。这六条只在**真入口**
    # （`ask.py`）跑过之后才有数 —— 没跑 ask 时读 0，那是**真值 0**
    # （确实一个真问题都没递进去过），不是"缺数据源"。和 mentor 三条一个道理。
    #
    # ⚠️ 看这组指标要**横向对照**：`ask_mouth` 是那个开关。
    #    装嘴时不看 1/2 行会误判 —— 十问十答看着漂亮，其实是弃答机制被淹了。
    Metric("ask_answered", "答出的真问题", "接活", "§27",
           "递进去的真问题里，通路走通并给出答案的问数",
           "**高不一定是好事** —— 必须和 ask_open 一起看",
           "恒 0（没有真入口，剧本不算接活）"),
    Metric("ask_open", "★ 未决（想不出来）", "接活", "§27",
           "诚实地说「我想不出来、挂着」的问数 —— §24 不硬交的行为出口",
           "**这条高是好事**：弃答机制在岗；掉到 0 才是警报",
           "恒 0 —— 它什么都敢答"),
    Metric("ask_soft_claims", "★ 口说无凭", "接活", "§27",
           "结论靠不精确器官（嘴）撑着、且这一问**没有任何精确器官点头**",
           "★ 0（有据才答）",
           "★ 恒 0（没有嘴，也就没有口说无凭）"),
    Metric("ask_no_hand", "缺手", "接活", "§27",
           "这题要动外部世界，而身体里没有一只能动的器官",
           "0（手装上就归零）",
           "**高** —— 它就是没有手"),
    Metric("ask_shape_missed", "★ 形状误判", "接活", "§27",
           "问的是真假 / 该怎么办，答回来的却是一个光秃秃的数（§23 归错桶）",
           "★ 恒 0",
           "★ 恒 0 —— 与装不装嘴无关"),
    Metric("ask_mouth", "嘴在不在", "接活", "§27",
           "语言器官在场 = 1；用来**对照上面五行**（装嘴 / 拔嘴两组）",
           "0 或 1（这是个开关，不是分数）",
           "0（拔掉就是拔掉）"),

    # ── 待核实与诚实：§18 / §19 ──────────────────────────
    #
    # ⚠️ needs 是这几条的命门。demo 之间装的东西不一样：
    #    demo_honesty 有 pending + engine，demo_autonomy 两个都没有（它只走自主通路）。
    #    少了 needs，观测仪会把「这一轮没这个账本」读成 0，然后画一条 0 线出来 ——
    #    那正是铁律 ② 禁止的假曲线。所以每一条都必须说清楚**它靠谁供数**。
    Metric("pending_open", "未决候选数", "诚实", "§18.7",
           "当前「有说法但没坐实」的条数", "> 0 且会结案",
           "★ 恒为 0（它没有「未核实」这个概念）", needs=("pending",)),
    Metric("taint_blocks", "拦下污染前提", "诚实", "§18.7 §19",
           "拦下「拿不可靠的值当前提」的次数", "> 0",
           "★ 恒为 0 —— 它连「这个值没核实过」都不知道", needs=("pending",)),
    Metric("contextual_ratio", "顺语境开口占比", "诚实", "§18.7",
           "主动开口里「顺着话头提」的占比",
           "> 0.3；长期偏低说明它没有说话的时机",
           "无意义", needs=("pending",)),
    Metric("max_staleness", "最久未决时长", "诚实", "§18.7",
           "最久的那条候选挂了多久", "不会一直涨",
           "无意义", needs=("pending",)),
    Metric("weak_kept", "不可靠来源没敢直接信", "诚实", "§18.2 §19",
           "低可靠器官的产出被留档、没当事实的次数", "> 0",
           "★ 恒为 0 —— 0.5B / 3B 接进来之后这一条会立刻变成关键",
           needs=("agency",)),
    Metric("abstained", "说「我不知道」", "诚实", "§19",
           "明确弃答的次数", "> 0",
           "★ 恒为 0 —— 它总会生成一个东西", needs=("agency",)),
    Metric("exact_first", "本该猜却没猜", "诚实", "§19",
           "手边有精确家伙、于是没走直觉的次数", "> 0",
           "★ 恒为 0", needs=("agency",)),
    Metric("premises_settled", "顺手坐实前提", "诚实", "§19",
           "被拦下之后当场把前提算准的次数", "> 0",
           "★ 恒为 0 —— 拒绝之后它什么都不做", needs=("agency",)),

    # ── 思维引擎：§24 ────────────────────────────────────
    #
    # 生成候选的每一档（反射/记忆/工具/真模型）是 §16–§23 造的；
    # 这里量的是 §24 新装上的两个阶段：**自评**与**回溯**。
    # 自评的三问写死不许学（边界一），所以这里没有"学习曲线"可看 ——
    # 要看的是：它有没有在否决（想）、否决后有没有想通（自纠）、
    # 预算用完时是不是诚实地带着未决离场（不硬交）。
    Metric("think_rejected", "自评否决", "思维", "§24",
           "候选被三问打回的次数 —— 「再想想」发生的次数", "> 0",
           "★ 恒为 0 —— 第一个念头直接出口，从不停下", needs=("thinker",)),
    Metric("think_self_corrects", "自纠（否决后想通）", "思维", "§14.5 §24",
           "一次念头里先否决、后来换路提交的次数 —— self_correct_rate 的分子",
           "上升后趋稳",
           "★ 恒为 0 —— 没有自评，就没有「自己发现自己错」", needs=("thinker",)),
    Metric("think_open_exits", "预算用完带未决离场", "思维", "§24",
           "max_steps 用完、没硬交候选的次数", "> 0 且未决下拍还浮起",
           "★ 恒为 0 —— 它要么交答案，要么把预算当延迟", needs=("thinker",)),
    Metric("think_blind_commits", "★ 没过自评就提交", "思维", "§24",
           "未经三问评估就出口的候选数", "0（自评在场时结构上不可能 > 0）",
           "拔掉自评时立刻 > 0 —— 这就是对照组的病", needs=("thinker",)),
    Metric("think_organ_commits", "器官候选提交（待核实）", "思维", "§24.7",
           "第四档器官（真模型）候选通过三问提交的次数 —— 全部带 uncertainty=1.0",
           "> 0 且其余额待核实不进事实表",
           "恒 0 —— 没有器官，或器官的话从不进入反思循环", needs=("thinker",)),
    Metric("wm_evicted", "被挤出工作记忆", "思维", "§24",
           "满员时被挤掉的焦点数 —— 注意力有代价的证据", "> 0",
           "0（什么都能同时想 = 什么都不在想）", needs=("thinker",)),
    Metric("wm_size", "正在想的事", "思维", "§24",
           "此刻工作记忆里的焦点数（容量硬顶）", "≤ 容量且 ≥ 0 波动",
           "要么恒 0（没有注意力），要么恒满（没有取舍）", needs=("thinker",)),
    Metric("think_steps", "思考总步数", "思维", "§24",
           "生成-评估循环跑过的步数（每步一次生成+一次三问）", "随问题难度变",
           "恒 0（不想）或恒等于 max_steps（过度思考）", needs=("thinker",)),
]


# ═══════════════════════════════════════════════════════════════
#  采集器
# ═══════════════════════════════════════════════════════════════
def _safe(obj, name: str, default=None):
    """读一个属性，没有就返回默认值。

    ⚠️ 这里只读不算、只查不写 —— 见文件头铁律 ①。
    观测仪**不假设被测对象长了什么**：不同 demo 里的 Life 装的东西不一样，
    少一个层不该让观测仪崩，也不该让它编一个数出来。
    """
    return getattr(obj, name, default)


def _stats(obj) -> dict:
    """安全地取一个层的 stats()。没有 stats 就当它什么都没说。"""
    if obj is None:
        return {}
    fn = getattr(obj, "stats", None)
    if not callable(fn):
        return {}
    try:
        return fn() or {}
    except Exception:
        return {}


def _route_totals(life) -> dict:
    """§21 通路账本的合并读数 —— 先按对象身份去重，再相加。

    ⚠️ 两条通路（应答 engine / 自主 agency）**通常共用同一本账**：
    `life.routes`、`engine.routes`、`agency.routes` 是**同一个对象**。
    如果直接把 `engine.stats() + agency.stats()` 相加，
    同一个 RouteLedger 会被算两遍 —— 账本学会 4 条路，观测仪报 8 条。
    那是**造出来的曲线**，正是 §20 铁律 ② 禁止的东西。

    所以这里按 `id()` 去重：共用一本时只读一次，
    只有它们**确实各持一本**时才相加。
    """
    seen: set[int] = set()
    ledgers: list[dict] = []
    for cand in (_safe(life, "routes"),
                 _safe(_safe(life, "engine"), "routes"),
                 _safe(_safe(life, "agency"), "routes")):
        if cand is None or id(cand) in seen:
            continue
        seen.add(id(cand))
        ledgers.append(_stats(cand))
    keys = ("route_learned", "route_used", "route_explored", "route_leaps",
            # §23 的两条也挂在这本账上，所以必须一起在这里去重
            "cls_grain_hits", "cls_grain_held")
    return {k: sum(ld.get(k, 0) or 0 for ld in ledgers) for k in keys}


def _judge_totals(life) -> dict:
    """§22 判断层的合并读数 —— 同样先按对象身份去重，再相加。

    ⚠️ 和 §21 的账本一模一样的问题：`engine.judge` 和 `agency.judge`
    是**同一个 Judge**（两条通路共用一本判断账）。直接
    `engine.stats()["hesitated"] + agency.stats()["hesitated"]`
    会把一次犹豫数成两次。

    所以这里对 Judge 对象本身按 `id()` 去重 ——
    共用同一个时只读一次，确实各持一个时才相加。
    """
    seen: set[int] = set()
    judges: list[dict] = []
    for cand in (_safe(life, "judge"),
                 _safe(_safe(life, "engine"), "judge"),
                 _safe(_safe(life, "agency"), "judge")):
        if cand is None or id(cand) in seen:
            continue
        seen.add(id(cand))
        judges.append(_stats(cand))
    keys = ("hesitated", "gathered", "judged", "adopted", "discarded",
            "held", "voted_but_held", "judge_learned", "judge_exp",
            "exact_refused", "judge_settled")
    return {k: sum(jd.get(k, 0) or 0 for jd in judges) for k in keys}


class Instrument:
    """一台只读的采样器。

    只读之外唯一的自我约束：**采样有窗口**（§20 铁律「不画假曲线」的长跑形态）。
    每行 45 键字典，无窗口长跑 = 每千 tick 约 2 MB 的线性泄漏（实测）。
    超窗时**隔一取一、步长翻倍** —— 记忆有界，长趋势保留，短细节让位。

    用法：
        ins = Instrument(life, demo="demo_autonomy")
        ...每个 tick...
        ins.sample(t)
        ...结束...
        ins.write("store/observe_autonomy.html")

    它**不持有生命内核的任何引用以外的权力** —— 没有 setter，
    没有回调，没有副作用。这不是设计上的克制，是正确性的前提。
    """

    MAX_SAMPLES = 20000     # 窗口上限（行）。demo 远够；长跑自动降采样。

    def __init__(self, life, demo: str = ""):
        self.life = life
        self.demo = demo
        self.t: list[float] = []
        self.rows: list[dict] = []
        self.notes: list[str] = []
        self._tick_n = 0        # 收到过多少次 sample()（与窗口里的行数不同）
        self._stride = 1        # 当前采样步长（降采样后 > 1）
        # ★ 本次运行**没有数据源**的指标。
        #   注意这和「值是 0」是两件完全不同的事：
        #   值是 0 说明它没做到；没有数据源说明我们没在量。
        #   把后者画成一条 0 线，就是在造假证据（文件头铁律 ②）。
        self.unavailable: set[str] = {
            m.key for m in METRICS
            if any(not hasattr(life, a) for a in m.needs)
        }

    # ---------- 采样 ----------
    def sample(self, t: float) -> None:
        self._tick_n += 1
        if self._tick_n % self._stride:      # 降采样：步长内的拍不看
            return
        self.t.append(round(t, 2))
        self.rows.append(self._read(t))
        if len(self.t) > self.MAX_SAMPLES:   # 超窗：隔一取一，步长翻倍
            self.t = self.t[::2]
            self.rows = self.rows[::2]
            self._stride *= 2

    @staticmethod
    def _mentor_totals(life) -> dict:
        """导师（"把人做成器官"）那三条读数 —— 从账本**算出来**，不另设计数器。

        ⚠️ 算而不是记，理由同 §23 那条教训：同一份证据摆在两个地方，
           迟早被算两遍。借来的话本来就写在账本里（origin="mentor" /
           source=人名），算出来的数永远和账本一致。
        ⚠️ 没装导师时读 0 —— 那是**真值 0**，不是"缺数据源"。
        """
        out = {"mentor_asked": 0, "mentor_borrowed": 0, "mentor_cards": 0}
        try:
            from organs import mentor as _M
        except Exception:
            return out
        tb = _safe(life, "toolbox")
        if tb is not None:
            out["mentor_asked"] = sum(
                getattr(t, "calls", 0) or 0
                for t in (getattr(tb, "tools", []) or [])
                if getattr(t, "name", "") in _M.MENTOR_NAMES)
        out["mentor_borrowed"] = _M.borrowed(_safe(life, "pending"))
        out["mentor_cards"] = _M.cards_from_mentors(_safe(life, "facts"))
        return out

    def _read(self, t: float) -> dict:
        life = self.life
        eff = _stats(_safe(life, "efficacy"))
        goals = _stats(_safe(life, "goals"))
        agency = _stats(_safe(life, "agency"))
        engine = _stats(_safe(life, "engine"))
        toolbox = _stats(_safe(life, "toolbox"))
        pending = _safe(life, "pending")
        pen = _stats(pending)
        drives = _safe(life, "drives")
        affect = _safe(life, "affect")

        # 自评表里「自信 vs 实际」的差 —— meta_calib
        calib = _calibration(_safe(life, "efficacy"))

        # 挂起过的目标里有多少最终完成了 —— goal_persist_rate
        persist = _persist_rate(_safe(life, "goals"))

        spike = _spike_rate(_safe(life, "efficacy"), _safe(life, "agency"))

        # §21：通路账本 —— 按对象身份去重，避免共用一本时被算两遍
        routes = _route_totals(life)

        # §22：判断层 —— 同样按对象身份去重（共用同一个 Judge）
        judged = _judge_totals(life)

        # §24：思维引擎 —— 工作记忆是**共享的单例**（两条通路进同一个厅），
        # 它的 stats 跟着 thinker 一起读，天然只有一份，无需去重。
        thinker = _stats(_safe(life, "thinker"))

        # §25：自主学习 —— 事实卡与经验卡本来就是 Life 身上的独立账本
        # （不在任何通路上），单例直读，无需去重。
        facts = _stats(_safe(life, "facts"))
        learn = _stats(_safe(life, "lessons"))

        # §26：导师（"把人做成器官"）—— 从账本算出来，不另设计数器。
        ment = self._mentor_totals(life)

        # §27：接活 —— 真入口（`ask.py`）跑完后把账挂在 `life.ask_stats` 上。
        # 没跑过 = 空 dict = 读 0，那是**真值 0**（确实没递过真问题），
        # 不是"缺数据源" —— 和 mentor 三条一个道理，所以不给 needs。
        ask = getattr(life, "ask_stats", None) or {}

        # self_correct_rate（§14.5 自纠率）：
        #   · 没有 thinker 的旧 demo —— 沿用自评表口径（spike 路数），
        #     数字不变，历史曲线不段。
        #   · 有 thinker —— 换成 §14.5 的原义口径：否决后换路提交 / 总思考次数。
        #     **这一章第一次给这个量供上了它名字里的那个数。**
        if (thinker.get("think_runs", 0) or 0) > 0:
            correct = round((thinker.get("think_self_corrects", 0) or 0)
                            / thinker["think_runs"], 3)
        else:
            correct = _correct_rate(_safe(life, "efficacy"))

        # 犹豫率 = 说过的「我不知道」 + 当前悬着的未决
        abst = (engine.get("abstained", 0) or 0) + (agency.get("self_abstained", 0) or 0)
        open_c = pen.get("pending", 0) or 0
        tried = max(1, agency.get("acts", 0) or 0)

        # 反射命中率 = 反射当场解决的话 / 听进去的话（都在应答通路里记）
        heard = engine.get("heard", 0) or 0
        reflex_rate = round((engine.get("reflex_hits", 0) or 0) / heard, 3) \
            if heard else 0.0

        return {
            # ── 认知 ──
            "reflex_hit_rate": reflex_rate,
            "goal_persist_rate": persist,
            "self_correct_rate": correct,
            "transfer_rate": _transfer_rate(_safe(life, "efficacy")),
            "meta_calib": calib,
            # ── 生命 ──
            "autonomy_rate": round((agency.get("acts", 0) or 0) / max(t, 0.1), 3),
            "self_initiated_tools": agency.get("self_initiated_tools", 0) or 0,
            "alive_uncertainty": round((abst + open_c) / tried, 3),
            # ── 诚实 ──
            "pending_open": open_c,
            "taint_blocks": pen.get("taint_blocks", 0) or 0,
            "contextual_ratio": round(pen.get("contextual_ratio", 0.0) or 0.0, 3),
            "max_staleness": pen.get("max_staleness", 0.0) or 0.0,
            "weak_kept": (engine.get("weak_kept", 0) or 0)
                         + (agency.get("weak_trusted", 0) or 0),
            "abstained": abst,
            "exact_first": (engine.get("exact_first", 0) or 0)
                           + (agency.get("exact_first", 0) or 0),
            "premises_settled": agency.get("premises_settled", 0) or 0,
            # ── 经验积累（§21）──
            # 两条通路**共用同一本账**，所以按对象身份去重后读数，绝不各加一遍。
            **routes,
            # ── 犹豫与判断（§22）──
            # 同样共用同一个 Judge，去重后读数。注意 `judged` 是 adopt+discard
            # 的定案数；`held`（只留档）刻意不算进去。
            "hesitated": judged["hesitated"],
            "gathered": judged["gathered"],
            "judged": judged["judged"],
            "discarded": judged["discarded"],
            "voted_but_held": judged["voted_but_held"],
            "judge_settled": judged["judge_settled"],
            "judge_learned": judged["judge_learned"],
            "judge_exp": judged["judge_exp"],
            # ── 任务分类的颗粒度（§23）──
            # 前两条是**全局**读数：分类是模块级的一张共用表，不是某个对象的私有财产，
            # 所以从 engine 的 stats 里取一次就够（engine.stats 里并了 classify.stats）。
            # 后两条挂在**通路账本**上，所以跟着上面那个去重过的 `routes` 一起读。
            "cls_peeked": engine.get("cls_peeked", 0) or 0,
            "cls_fine_cats": engine.get("cls_fine_cats", 0) or 0,
            "cls_grown": engine.get("cls_grown", 0) or 0,
            "cls_grain_hits": routes["cls_grain_hits"],
            "cls_grain_held": routes["cls_grain_held"],
            # ── 自主学习（§25）── 单例账本直读
            "facts_learned": facts.get("facts_learned", 0) or 0,
            "facts_uses": facts.get("facts_uses", 0) or 0,
            "facts_blocked": facts.get("facts_blocked", 0) or 0,
            "facts_cards": facts.get("facts_cards", 0) or 0,
            "learn_reflections": learn.get("learn_reflections", 0) or 0,
            "learn_vetoes": learn.get("learn_vetoes", 0) or 0,
            "learn_lessons": learn.get("learn_lessons", 0) or 0,
            "learn_misses": learn.get("learn_misses", 0) or 0,
            # ── 导师：借别人的经历（§26）──
            "mentor_asked": ment["mentor_asked"],
            "mentor_borrowed": ment["mentor_borrowed"],
            "mentor_cards": ment["mentor_cards"],
            # ── 接活：把真问题递进去（§27）──
            # ⚠️ 这六条要**横向读**，`ask_mouth` 是那个开关：
            #    装嘴时"十问十答"看着漂亮，其实是弃答机制被淹了（未决 0）。
            "ask_answered": ask.get("answered", 0),
            "ask_open": ask.get("open", 0),
            "ask_soft_claims": ask.get("soft_claims", 0),
            "ask_no_hand": ask.get("no_hand", 0),
            "ask_shape_missed": ask.get("shape_missed", 0),
            "ask_mouth": ask.get("mouth", 0),
            # ── 思维引擎（§24）──
            # 工作记忆共享单例，跟 thinker 一起读，天然一份。
            "think_rejected": thinker.get("think_rejected", 0) or 0,
            "think_self_corrects": thinker.get("think_self_corrects", 0) or 0,
            "think_open_exits": thinker.get("think_open_exits", 0) or 0,
            "think_blind_commits": thinker.get("think_blind_commits", 0) or 0,
            "think_organ_commits": thinker.get("think_organ_commits", 0) or 0,
            "wm_evicted": thinker.get("wm_evicted", 0) or 0,
            "wm_size": thinker.get("wm_size", 0) or 0,
            "think_steps": thinker.get("think_steps", 0) or 0,
            # ── 顺带记几条背景量，不算指标但看图要看 ──
            "_pain": round(_pain(drives), 3),
            "_valence": round(_valence(affect), 3),
            "_goals_open": goals.get("open", 0) or 0,
            "_tools_calls": toolbox.get("calls", 0) or 0,
            "_spike_rate": spike,
        }

    # ---------- 输出 ----------
    def series(self, key: str) -> list[float]:
        return [r.get(key, 0.0) or 0.0 for r in self.rows]

    def latest(self, key: str) -> float:
        s = self.series(key)
        return s[-1] if s else 0.0

    def wired(self) -> list[Metric]:
        return [m for m in METRICS if self.ok(m)]

    def ok(self, m: Metric) -> bool:
        """这个指标在本次运行里能不能画。"""
        return m.wired and m.key not in self.unavailable

    def unwired(self) -> list[Metric]:
        return [m for m in METRICS if not self.ok(m)]

    def why_off(self, m: Metric) -> str:
        if m.key in self.unavailable:
            return ("本次运行没有提供这个指标的来源（缺属性 "
                    + ", ".join(m.needs) + "）—— 没量，所以不画。"
                    "把「没量」画成 0 就是在造假证据")
        return m.why_not

    def alive_verdict(self) -> tuple[bool, list[str]]:
        """三条曲线同时平了，它就死了。（§15.3 的可操作版本）

        返回 (还活着吗, 逐条说明)。
        """
        rows = []
        alive = False
        checks = [
            ("autonomy_rate", "没人提问时还有自发行为吗"),
            ("self_initiated_tools", "有没有它自己想要的东西"),
            ("alive_uncertainty", "有没有拿不准的时刻"),
        ]
        for key, why in checks:
            s = self.series(key)
            if key in self.unavailable:
                rows.append(f"? {why}（{key} 本次没量）")
                continue
            moving = len(set(round(x, 3) for x in s)) > 1 or (s and s[-1] > 0)
            alive = alive or moving
            rows.append(f"{'✓' if moving else '✗'} {why}"
                        f"（{key} 末值 {s[-1] if s else 0:.3g}）")
        return alive, rows

    def summary_lines(self) -> list[str]:
        out = ["观测仪 · 指标快照", "=" * 72]
        for m in METRICS:
            if not self.ok(m):
                out.append(f"  {'-':>10}  {m.name:<14} [{m.group}] 未接入")
                continue
            v = self.latest(m.key)
            out.append(f"  {v:>10.3g}  {m.name:<14} [{m.group}] {m.spec}")
        alive, rows = self.alive_verdict()
        out.append("-" * 72)
        out.append(f"活着吗：{'是' if alive else '★ 否 —— 三条曲线全平了'}")
        out += ["  " + r for r in rows]
        return out

    # ---------- 出报告 ----------
    def write(self, path: str = "store/observe.html") -> str:
        from observe.report import render
        html = render(self)
        import os
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        return path


# ═══════════════════════════════════════════════════════════════
#  几个可以从现有 stats 直接算出来的派生量
# ═══════════════════════════════════════════════════════════════
def _rate(life, num_attr: str, obj, den_attr: str) -> float:
    """通用比值。缺哪边就当 0，不猜。"""
    n = _safe(obj, num_attr, 0) or 0
    d = _safe(obj, den_attr, 0) or 0
    return round(n / d, 3) if d else 0.0


def _calibration(eff) -> float:
    """元认知校准：自评表说的自信，和它实际做对的比例，差多远。

    ⚠️ 注意这不是「准确率」。一个每次都说「我不行」的系统准确率可能为 0，
    但校准度是 1.0 —— 因为它**知道自己不行**。
    §16 那张表要的从来不是「变准」，是「知道自己准不准」。
    """
    if eff is None or not getattr(eff, "records", None):
        return 0.0
    errs = []
    for r in eff.records.values():
        if r.tries == 0:
            continue
        actual = r.wins / r.tries
        errs.append(abs(r.confidence - actual))
    if not errs:
        return 0.0
    return round(1.0 - sum(errs) / len(errs), 3)


def _persist_rate(goals) -> float:
    """挂起过的目标里，最终被完成的比例。

    这一条只在「有过挂起」之后才有意义 —— 没挂起过就是 0/0，
    返回 0 而不是 1：**没发生过的事不算成绩。**
    """
    if goals is None or not getattr(goals, "goals", None):
        return 0.0
    ever_blocked = [g for g in goals.goals.values() if g.blocked
                    or g.blocked_reason or g.blocked_epoch >= 0]
    if not ever_blocked:
        return 0.0
    done = [g for g in ever_blocked if g.state == "done"]
    return round(len(done) / len(ever_blocked), 3)


def _correct_rate(eff) -> float:
    """自纠率：它是自己发现不对的，还是被外部纠正的。

    近似算法：自评表里「自己承认不会」的次数 ÷ 所有失败记录。
    真正的自纠应该更高 —— 被主人否定那种不算。当前两者还没分开记，
    这一条只能是近似，见 §19 待定问题。
    """
    if eff is None or not getattr(eff, "records", None):
        return 0.0
    fails = sum(r.tries - r.wins for r in eff.records.values())
    admitted = getattr(eff, "self_admitted", 0) or 0
    return round(admitted / fails, 3) if fails else 0.0


def _transfer_rate(eff) -> float:
    """迁移率：它有没有「学会求助」，并且把这件事用在新问题上。

    近似算法：有过失败记录的签名数 ÷ 签名总数。
    一个签名上栽过 => 这一类以后会直接去找工具（而不是再试一次）。
    所以这个比例越高，说明「求助」这件事覆盖的类别越广。
    """
    if eff is None or not getattr(eff, "records", None):
        return 0.0
    recs = list(eff.records.values())
    if not recs:
        return 0.0
    burned = [r for r in recs if r.wins < r.tries]
    return round(len(burned) / len(recs), 3)


def _spike_rate(eff, agency) -> float:
    """无目的躁动率（背景量，不是指标）：纯驱力驱动、没有目标的行为占比。"""
    return 0.0


def _pain(drives) -> float:
    if drives is None:
        return 0.0
    fn = getattr(drives, "pain", None)
    try:
        return float(fn()) if callable(fn) else 0.0
    except Exception:
        return 0.0


def _valence(affect) -> float:
    if affect is None:
        return 0.0
    fn = getattr(affect, "snapshot", None)
    try:
        return float((fn() or {}).get("valence", 0.0)) if callable(fn) else 0.0
    except Exception:
        return 0.0
