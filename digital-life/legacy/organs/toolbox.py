"""工具箱 —— 能力器官。（规格 §16.1）

工具就是"外挂的能力"，和 0.5B / 3B / 云端是同一种东西，只是更小、更便宜、更专。
所以它们统一放在器官层，统一有拔掉开关。

关键：**工具是器官，不是内核。**
    拔掉工具箱，内核不该崩溃 —— 它该难受，然后去问人。
    （§15.2 拔掉测试在这里的具体体现）

成本阶梯（§16.4）：数字越小越便宜，升档时先用便宜的，命中即停。

⚠️ §18.2 在这条阶梯上加了一条例外 —— **并且这条例外是整章最实用的一句：**

    成本升档只在**可信**的器官之间成立。

    一个历史上有过失手、可靠度掉到 LOW_TRUST 以下的器官，会被挪到队尾：
    还能用，但**排在所有可靠器官后面**。没别的可选时还得靠它。

    为什么必须有这一条？因为"最便宜的优先"和"最不可靠的最便宜"这两个
    性质天然重合 —— 小模型永远比大模型便宜，瞎猜永远比查证便宜。
    照成本排序的话，系统会**稳定地优先选择最不可靠的那条路**，
    而且因为结果看起来正常，你永远发现不了。

═══════════════════════════════════════════════════════════════════
  §19 又加了一层：**exact（精确）** —— 它和"可靠"是两件事
═══════════════════════════════════════════════════════════════════

    可靠    = 这器官过去不太出错        （统计性质，会随经历变化）
    精确    = 这条路**原理上**能给出唯一正确答案（逻辑性质，不随经历变）

    calc 算 546×852  → 精确。它要么对，要么报错，不存在"差不多"。
    lookup 查事实     → 精确。有就是有，没有就是没有。
    clock 报时间      → 精确。
    cloud / 3B / 直觉 → **不精确**。它们给的是"一个说法"，
                        哪怕语气很确定，也没法保证是唯一正确的那个。

    这个区分解决了一个很实际的问题：

        它打算用直觉去算 546×852（自评表说"未知区，先试试"），
        而旁边就摆着一个计算器。

        这不是"两个选择里挑一个"，这是**唯一正确的那条路 vs 一条
        原理上不可能对的路**。本地直觉在算术上只能给量级估计
        （首位相乘），它答对的唯一方式是碰巧。

        **有精确器官的时候用直觉，不是省，是浪费。**
        现实里也没人会为了"测试自己的心算能力"而拒绝用计算器。

    所以顺序是：精确器官 → 本地有把握的路 → 可靠器官 → 猜 → 说不知道。

═══════════════════════════════════════════════════════════════════
  §21 接着往下补了一格：**「这一类该走这条路」是可以学的**
═══════════════════════════════════════════════════════════════════

    上面那两个排序键（不可靠 / 成本）都是**静态**的 —— 它们由工具怎么
    被登记决定，不随经历变。于是「哪条路对哪一类问题好使」这件事，
    只能靠人在 `triggers` 里手填。

    填漏了会怎样？看这一格：

        「多位数乘法」 含「乘法」        → 命中 calc ✓
        「含数字的其他问题」一个词都不含  → 不命中 ✗ → 直接弃答

    而后一类问题（「400 的十分之一是多少」）计算器明明能做，
    它刚刚还在同一个族（算术）的问题上用过它。

    §21 的 `RouteLedger` 就是补这一格。它在排序里只做一件事：

        **在同一档可靠度内部，把走过的路提前。**

    ⚠️ 注意「同一档可靠度内部」这半句 —— 它是硬约束，不是措辞：
    经验**没有权力**把一个不可靠的器官提到可靠器官前面。
    §18.2 那条「失手过的排到队尾」是安全规则，经验不许取消它。
    **经验只调顺序，不改信任。**

═══════════════════════════════════════════════════════════════════
  §26 F3：候选匹配从**一个维度**变成**两个正交维度**
═══════════════════════════════════════════════════════════════════

原先匹配只看一件事：`triggers` 里的词有没有出现在类别签名里。

于是"专业器官"最初是靠**改名**上场的 —— 给题面盖一个「用电规范」
的分类桶戳，器官认这个桶名。结果 8 道陷阱题 7 道被抢进那个桶
（「3 的平方是多少」因为带个"平方"字）。

修法：把两个维度拆开，各管各的 ——

    triggers  「这个**形状**我碰不碰」   算术 / 事实查询 / 含数字…（§16.1）
    domains   「这个**题材**我碰不碰」   电工 / 烹饪 / 天文（空 = 通用）

匹配 = **两个都命中**。载流量器官要求 `domains=("用电规范",)`，
于是它上场靠的是"这道题**标了**用电规范"，而不是"这道题**改名**叫用电规范"。

⚠️ 全模块只有一处例外：`kin_route`（族借路）**故意不查形状** ——
   它的前提就是"配置里没有器官能碰这一类"，查了形状它永远不命中。
   题材过滤照旧。详见 `kin_route` 的注。

⚠️ 不传 domain 时（默认 `""`），挑题材的器官一律不上场 ——
   领域器官必须由题面**显式标注**才激活。这正是不让它抢桶的意思。

═══════════════════════════════════════════════════════════════════
  §26 导师：把**一个人**做成器官 —— 两个字段，一条边界
═══════════════════════════════════════════════════════════════════

    any_shape = True    人的签名不是任务形状。他什么都能问，
                        所以形状那一维对他不成立（题材那维照旧）。
    hearsay   = True    他说的是**别人的话**，不是查证结果。
                        → 产出只准进**待核实**（§18），绝不当事实。

⚠️ 这两个字段不是"为了让演示跑通"，而是把两件事说清楚：

    ① **人不是全知的器官，也不是全无用的器官** ——
       他就是"可以问的人"。所以他在候选阶梯里按成本排队，
       和别的器官一样被 §18.2 记战绩、被 §25.3 复盘否决。
    ② **借来的是话，不是判断。** `hearsay=True` 让他的产出
       结构上只能当候选（`exact=False` 又堵死了写卡的那条路）——
       于是"把别人变成器官"永远变不成"把别人的账本搬过来"。

对照：搬账本 = 把结论塞进记忆（跳过这个人）；把这个人做成器官 =
结论每次都得**当场问他、并且按次付费**。前者免费且永久，后者
有成本、可拔掉、会被记恨（否决）。**这就是"借经历"和"抄经历"的区别。**
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Callable

# 可靠度低于此 + 历史上失过手 → 产出只算待核实，且排到队尾（§18.2）
LOW_TRUST = 0.45


@dataclass
class Tool:
    name: str
    capability: str                 # 能做什么（给人看的）
    triggers: tuple[str, ...]       # 任务**形状**（类别签名）里出现这些词就命中
    cost_ms: int                    # 成本，升档排序用
    fn: Callable[[dict], dict]
    exact: bool = False             # §19：原理上能给出唯一正确答案（与"可靠"不同）
    domains: tuple[str, ...] = ()   # §26 F3：**题材**维。空 = 通用，不挑题材
    any_shape: bool = False         # §26 导师：什么**形状**都能问他（人的签名不是任务形状）
    hearsay: bool = False           # §26 导师：他说的是**别人的话** → 产出只进待核实
    # §28 P0：这个器官会不会对外部世界**动手**（读文件 / 跑命令 / 改状态）。
    #   默认 False —— calc/clock/lookup/cloud/llm/搜索/导师全是「说」，不是「做」。
    #   只有将来 `organs/hands.py` 的手才标 True。这是「有没有手」的原料，
    #   不是词表 —— 器官自报，符合公理 7「能力可外挂」。
    acts_on_world: bool = False
    calls: int = 0
    fails: int = 0

    @property
    def reliability(self) -> float:
        """工具自己的可靠度。注意：这个不写进内核的能力自评表。"""
        return (self.calls - self.fails + 1) / (self.calls + 2)

    def summary(self) -> str:
        ok = self.calls - self.fails
        rate = "--" if not self.calls else f"{ok}/{self.calls}"
        flag = "  ⚠不可靠" if self.unreliable else ""
        kind = "精确" if self.exact else "估计"
        return (f"{self.name:<7} cost={self.cost_ms:>4}ms [{kind}] 被用={self.calls:<2} "
                f"成功={rate:<4} 可靠度={self.reliability:>4.0%}  "
                f"{self.capability}{flag}")

    @property
    def unreliable(self) -> bool:
        """已经失过手、且可靠度掉到线下 —— §18.2

        ⚠️ §26：`hearsay` 器官（人）**不进这个判据** —— 这一条是被长跑逼出来的。

        理由不是"网开一面"，是这条规则在他身上**没有要保护的东西**：
        §18.2 防的是"不可靠的产出混进事实"，而人的产出永远走待核实
        （`hearsay=True`），根本到不了事实那一层。

        而把他算进来，会得到一个荒唐的后果（长跑实锤，读数就在那儿）：

            问了他两件他不知道的事 → 可靠度 40% → 判为不可靠
            → `best_reliable()` 从此跳过它 → **一个人就站在旁边，
              系统之后每一句都说"我不知道"。**

        而且"问错"的责任本来就不在他 —— 一个人答不上来，往往是
        **问的人还没学会该问谁**。所以：

            §18.2（可靠度）  管**事实安全**  → 对他不适用
            §25.3（复盘否决）管**值不值得问** → 对他照旧生效
                              （连问两次都白问 → 这一类就别问了）

        两件事各归各管，谁也别越界 —— 这正是 §21「经验只调顺序、
        不改信任」那条铁律的另一种写法。
        """
        if self.hearsay:
            return False
        return self.fails > 0 and self.reliability < LOW_TRUST

    def note_overturned(self) -> None:
        """它的产出被更可靠的来源推翻了。记在**它自己**的账上。

        ⚠️ 不写内核的能力自评表（§16.2）：器官错了是器官的问题，不是我的。
        """
        self.fails += 1


# ═══════════════════ 内置工具（纯标准库，无网络） ═══════════════════

_SAFE = re.compile(r"^[0-9+\-*/(). ]+$")

_CN_OPS = (("的一半", "/2"), ("的两倍", "*2"), ("的十分之一", "/10"),
           ("乘以", "*"), ("乘", "*"), ("×", "*"), ("x", "*"),
           ("加上", "+"), ("加", "+"),
           ("减去", "-"), ("减", "-"),
           ("除以", "/"), ("除", "/"), ("÷", "/"))


def _extract_expr(text: str) -> str:
    """把自然语言里的算式抠出来。这是最廉价的特征抽取 —— 一次正则，不是一次推理。

    注意 `的一半` 这类说法也要认 —— 不然「400000 的一半是多少」会被抠成
    光秃秃的 `400000`，然后"算"出一个等于它自己的答案，看着还挺像回事。
    **一个悄悄算错的工具比一个报错的工具危险得多。**
    """
    s = text
    for a, b in _CN_OPS:
        s = s.replace(a, b)
    m = re.search(r"([0-9][0-9+\-*/(). ]*[0-9])", s)
    if not m:
        return ""
    expr = m.group(1).strip()
    # 抠出来的如果只是个孤零零的数（没运算符），那它不构成一个算式 ——
    # 宁可报错，也不要返回一个"看起来算过了"的值
    return expr if re.search(r"[+\-*/]", expr) else ""


def calc(args: dict) -> dict:
    """精确算术。这是 546×852 唯一可靠的解法 —— 本地直觉永远算不对。"""
    expr = _extract_expr(str(args.get("query", "")))
    if not expr:
        return {"ok": False, "err": "没找到可计算的算式"}
    if not _SAFE.match(expr):
        return {"ok": False, "err": "表达式含不安全字符"}
    try:
        val = eval(expr, {"__builtins__": {}}, {})      # 已过白名单正则
    except Exception as exc:
        return {"ok": False, "err": f"算不出来：{exc}"}
    shown = str(int(val)) if isinstance(val, float) and val.is_integer() else str(val)
    return {"ok": True, "value": val, "shown": f"{expr} = {shown}"}


def clock(args: dict) -> dict:
    now = time.localtime()
    return {"ok": True, "value": time.strftime("%H:%M", now),
            "shown": time.strftime("现在是 %H点%M分", now)}


def make_lookup(store: dict) -> Callable[[dict], dict]:
    """查已知事实。store 是注入的只读字典 —— 模拟长期语义记忆。"""
    def fn(args: dict) -> dict:
        q = str(args.get("query", "")).strip()
        for k, v in store.items():
            if k and k in q:
                return {"ok": True, "value": v, "shown": f"{k}：{v}"}
        return {"ok": False, "err": "记忆里没有这件事"}
    return fn


def cloud(args: dict) -> dict:
    """最贵的一档。真实现里就是 L4。这里只占位，用来说明成本阶梯。"""
    return {"ok": True, "value": None,
            "shown": "（云端返回 —— 这一档很贵，希望用不到）"}


# ═══════════════════ 工具箱 ═══════════════════

class Toolbox:
    """能力器官的注册表 + 拔掉开关。

    注意 candidates() 里那句 `if not self.attached` —— 这就是拔掉测试的开关。
    拔掉后不是"返回错误"，而是"什么都不返回"，让上层自己难受。
    """

    def __init__(self, store: dict | None = None, attached: bool = True,
                 auto: bool = True):
        self.tools: list[Tool] = []
        self.attached = attached
        self.blocked = 0            # 因为器官缺失而被挡下的调用次数
        # 器官纪元 —— **只在能力增加或恢复时前进。**
        #
        # ⚠️ 这个数解决了两个看起来无关、其实是同一个问题的问题：
        #
        #   ① 撞墙的目标要不要重试？    —— "器官没变，重试也是白撞"（§17）
        #   ② 有候选的目标要不要重推？  —— "手段没变，再猜一次只是多一个候选"（§18）
        #
        # 两者的正确答案是同一条：**条件没变就别重复劳动，条件变了才值得重开。**
        # 用一个纪元号统一表达，比写两套判断清楚得多。
        #
        # ⚠️ 但"条件变了"必须是**变好**，不能只是"变了"。这个区别是踩过的坑：
        #
        #     一开始让 detach() 也 +1，结果出现一种荒唐的行为 ——
        #     工具箱被拔掉的瞬间，所有旧账同时"变得值得重开"，
        #     它跑去做一件**比刚才更没希望**的事，然后全部撞墙。
        #
        #     丢了一个器官不会让老问题变得更可解。所以：
        #         能力增加（register / attach）→ epoch + 1
        #         能力减少（detach）           → epoch 不动
        self.epoch = 1
        if auto:
            self._install(store or {})

    def _install(self, store: dict) -> None:
        # 唯一的器官清单在 install_builtin 里 —— 这里只是"开机全装"。
        self.install_builtin(store)

    def register(self, tool: Tool) -> None:
        self.tools.append(tool)
        self.epoch += 1

    # ---------- 拔掉开关 ----------
    def detach(self) -> None:
        """拔掉。⚠️ **不动 epoch** —— 丢器官不等于条件变好，见 __init__ 的注释。"""
        self.attached = False

    def attach(self) -> None:
        """插回 → epoch + 1。能力恢复本身就是一个值得重开旧账的新条件。"""
        self.attached = True
        self.epoch += 1

    # ---------- 选工具 ----------
    @staticmethod
    def _fits(t: Tool, sig: str, domain: str) -> bool:
        """这个器官该不该为 (形状, 题材) 上场。（§26 F3）

            triggers  「这个形状我碰不碰」
            domains   「这个题材我碰不碰」（空 = 通用器官，不挑题材）

        两个维度正交，**都命中**才上场。见文件头 §26 F3 那段：
        领域器官靠"题面标了领域"上场，不靠"题面改名成领域"。

        ⚠️ §26 导师：`any_shape=True` 的器官跳过形状那一维 ——
        **人的签名不是任务形状**，他什么都能问。题材那一维照旧生效
        （你不会拿电路问题去问一个牙医）。
        """
        if not (t.any_shape or any(k in sig for k in t.triggers)):
            return False
        return (not t.domains) or (domain in t.domains)

    @staticmethod
    def _bias(route, sig: str, tool: Tool) -> float:
        """经验给的优先度。没账本 / 账本被拔掉 / 没记录 → 0（退回老排序）。"""
        if route is None:
            return 0.0
        return route.bias(sig, tool.name)[0]

    def candidates(self, sig: str, route=None, domain: str = "") -> list[Tool]:
        """按 (任务签名, 领域) 挑候选，便宜的先来 —— 和 §14.2 的候选升档是同一套逻辑。

        ⚠️ 但排序键是 (是否不可靠, 是否被复盘否决, 经验的优先度, 成本)，
        不是单纯的成本。
        见文件头那段：照成本单独排，系统会稳定地优先走最不可靠的那条路。

        ⚠️ 顺序也不能反 —— `t.unreliable` 必须留在**最前面**。
        §21 的经验只许在同一档可靠度内部调顺序（见文件头 §21 那段）。
        把 route 的权重提到 unreliable 前面，就等于允许经验取消安全规则。

        §25.3：第三格里插进了**复盘否决**（route.vetoed）——
        一条连试零通的路被复盘拉黑后，排到同档最后。
        ⚠️ 否决不等于器官坏了：它只是"这条路在这一类上没走通过"，
        所以被否决的器官**还能被试到**（没别的可选时），只是不再
        白撞在最前面 —— 这是 §23 待定问题里"一次就关门 vs 借到底"
        的折中：**关门，但门后留一条缝。**

        §26 F3：匹配改成 (形状, 题材) 两维都在 `_fits` 里判。
        """
        if not self.attached:
            self.blocked += 1
            return []
        hit = [t for t in self.tools if self._fits(t, sig, domain)]
        hit.sort(key=lambda t: (t.unreliable,
                                1 if (route is not None
                                      and route.vetoed(sig, t.name)) else 0,
                                -self._bias(route, sig, t),
                                t.cost_ms))
        return hit

    def best_exact(self, sig: str, route=None, domain: str = "") -> Tool | None:
        """这一类问题，有没有一个**原理上能给出正确答案**的家伙。

        §19 用。它和 candidates()[0] 不一样：它只认 exact，而且必须在可靠区间内。

        为什么这一步要排在"先自己试一次"**之前**？
        因为两者根本不是并列选项 —— 见文件头那段。有计算器的时候
        自己心算不是"另一种选择"，是走一条原理上不可能对的路。

        §21：多个精确器官都能碰的时候（罕见），用经验分先后。
        """
        if not self.attached:
            return None
        ok = [t for t in self.tools
              if t.exact and not t.unreliable and self._fits(t, sig, domain)]
        if not ok:
            return None
        ok.sort(key=lambda t: (-self._bias(route, sig, t), t.cost_ms))
        return ok[0]

    def best_reliable(self, sig: str, route=None, domain: str = "") -> Tool | None:
        """第一个还信得过的候选（不要求精确）。没有就返回 None。

        用途是"别靠着直觉硬来，先问问最靠谱的那个家伙"。
        """
        cands = self.candidates(sig, route, domain)
        return cands[0] if cands and not cands[0].unreliable else None

    def kin_candidate(self, sig: str, route, exclude=(), domain: str = "") -> Tool | None:
        """配置里没有任何器官能碰这一类，但**经验**说族里有一条路可以试。

        这是整章唯一一处「经验能扩大能力边界」的地方，所以约束写死在这儿：

          · **只在候选为空时才调它。** 配置优先，经验兜底 —— 反过来的话
            经验就变成在推翻配置了。
          · **只返回一条**，不返回一串。这里本来就没有任何依据，只是
            「同族里碰响过」；挨个试等于把猜的成本翻几倍。
          · **不可靠的器官不给走。** 见 `candidates` 的注：经验不许取消
            §18.2 的安全排序。
          · **形状不管，题材管。** (§26 F3) 借路不查形状（查了就不叫借路了），
            但挑题材的器官不该被借到别的题材上。
          · 调用方拿到它只许**试**，不许**信**。信不信仍然走 §18.2 的闸门 ——
            本方法回答的是「能不能碰」，不是「碰了可不可信」。

        返回 None 表示「经验也说没辙」，此时该说的话是「我不知道」。
        """
        return self.kin_route(sig, route, exclude=exclude, domain=domain)[0]

    def kin_route(self, sig: str, route, exclude=(), domain: str = "") -> tuple[Tool | None, str]:
        """同 `kin_candidate`，但**把出处一起交出来** —— (器官, 出处)。（§23）

        ⚠️ 为什么非要把出处单独交出来，不能让调用方自己反推？

            `bias()` 回答的是「**这条路有多硬**」，
            而这里要回答的是「**这条路是从哪儿借来的**」—— 两个不同的问题。

            §23 实锤踩过：一个细桶自己已经有一条**走失败过**的记录时，
            `bias()` 会如实回报「direct」（它确实有直接记录，只是很难看），
            于是调用方把「退粗桶借来的路」说成了「同族的路」——
            弃答理由当场撒谎，而且撒得一字不差。

        出处取值：`direct` / `grain:<粗桶>` / `kin:<族>`，交给 `routes.via_of()`
        和 `routes.borrow_where()` 去翻成人话。
        """
        if route is None or not self.attached:
            return None, ""
        for name, _w, src in route.kin_options(sig):
            if name in exclude:
                continue
            t = self.get(name)
            if t is None or t.unreliable:
                continue
            # ⚠️ 这里**故意不查 triggers** —— kin 借路的前提就是"配置里没有
            #    任何器官能碰这一类"（candidates 为空）。再查一遍形状，
            #    等于"只有本来就命中的才能借"，那这条路永远走不通。
            #    §26 F3 只加**题材**这一道过滤：挑题材的器官不该被借到
            #    别的题材上去（它是"电工专用"，不是"哪儿都能试"）。
            if t.domains and domain not in t.domains:
                continue
            return t, src
        return None, ""

    def get(self, name: str) -> Tool | None:
        for t in self.tools:
            if t.name == name:
                return t
        return None

    def has_hand(self) -> bool:
        """身体里有没有一只能对外部世界**动手**的器官。（§28 P0）

        「动手」= 读文件 / 跑命令 / 改外部状态 —— 和「说话」是两回事。
        嘴（llm）会说话不等于有手：Q6 问「跑一下 demo_think.py」，嘴张口就是
        「看过了」，可它**没有手**。这个判据读的是器官自报的 `acts_on_world`，
        不是问句里的词 —— 词表会把 P3 要治的病（trigger 子串太窄）提前埋进来。
        """
        return any(t.acts_on_world for t in self.tools)

    def can_serve(self, sig: str, domain: str = "") -> bool:
        """这一类问题，现在有没有任何器官能碰。

        和"器官都在但都失败了"是两回事：
            没有器官能碰   → 挂起（我拿不到，但我会一直惦记）
            有器官但都失败 → 换个人问（§16.4 的最后一格）
        程序会把两者都标成 error，这是它分不清"缺能力"和"缺运气"。
        """
        return self.attached and any(self._fits(t, sig, domain)
                                     for t in self.tools)

    def demote(self, name: str) -> None:
        """把一个器官整体降级（它的产出被更可靠的来源推翻了）。

        ⚠️ 记在器官自己的账上，**不写内核的能力自评表**（§16.2）。
        """
        t = self.get(name)
        if t:
            t.note_overturned()

    def install_builtin(self, store: dict | None = None) -> list[str]:
        """接入标准器官组（calc / clock / lookup / cloud）—— **缺哪个补哪个。**

        单独一个方法，是为了让"器官分批接入"变成一件自然的操作。

        §18 / §19 的演示里它一开始只有不太靠谱的器官，可靠的查证器官
        是后来才接上的 —— 现实里也是这样：**你脑子里随时有猜测，
        但查证能力要看条件**（手边有没有计算器）。

        返回这次新接上来的器官名。注意它**不覆盖**已有的 ——
        所以可以反复调用，也可以只留一个 lookup 起步、之后再补齐。
        """
        spec = [
            ("calc",   "精确算术",     ("算术", "乘法", "加法", "除法"), 1,
             calc, True),
            ("clock",  "现在几点",     ("时间",), 1,
             clock, True),
            ("lookup", "查已知事实",   ("事实",), 8,
             make_lookup(store or {}), True),
            ("cloud",  "从未见过的问题", ("未知",), 900,
             cloud, False),
        ]
        have = {t.name for t in self.tools}
        added: list[str] = []
        for name, cap, trig, cost, fn, exact in spec:
            if name not in have:
                self.register(Tool(name, cap, trig, cost, fn, exact=exact))
                added.append(name)
        return added

    def invoke(self, tool: Tool, query: str) -> dict:
        tool.calls += 1
        try:
            out = tool.fn({"query": query})
        except Exception as exc:                       # 工具炸了也不能拖垮内核
            out = {"ok": False, "err": f"工具异常：{exc}"}
        if not out.get("ok"):
            tool.fails += 1
        return out

    # ---------- 观测 ----------
    def stats(self) -> dict:
        return {
            "attached": self.attached,
            "tools": len(self.tools),
            "calls": sum(t.calls for t in self.tools),
            "blocked": self.blocked,
        }

    def dump(self) -> list[str]:
        return [t.summary() for t in self.tools]
