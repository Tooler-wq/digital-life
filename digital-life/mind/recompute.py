"""复算闸门 —— §25 的**第三个证人入口**。（§26 · 专业生态位）

═══════════════════════════════════════════════════════════════════
  §25 的铁律不许放宽，但可以**加一个签发者**
═══════════════════════════════════════════════════════════════════

§25 写死了一条：**没有证人的知识绝不成卡**。而 `verified=True` 当时只有
两个签发处：

    ① §18 结案 —— 待核实候选被人 / 精确器官坐实（人点头）
    ② §22 判审定案 —— 锚 = 精确器官

于是长跑给出了那个冷冰冰的结论：**没证人的地方，卡恒为 0。**
孤岛上的生命学不到任何东西。

本模块加第三个签发处，而它**不是**"手册"：

    签发者不是手册，是**复算过程本身**。

    手册说的话仍然是「别人说的」；
    只有内核换一条**独立路径**核过一遍，
    它才从"别人说的"升级成"我验过的"。

═══════════════════════════════════════════════════════════════════
  ⚠️ 什么叫"独立"—— 这是整个设计里唯一容易自欺的地方
═══════════════════════════════════════════════════════════════════

**拿手册的值再去查一遍手册，那不是复算，是自我循环。**

所以本模块的规则表**不复用 `organs/trade.py` 的任何代码与常量**，
自己重新写一遍（载流量区间的上下界、公式表、十进制幂判据）：

    器官给【表】，闸门给【规则】，两边不共享一个字。

这不是重复劳动 —— 共享才是错的：如果闸门调 `trade.ampacity_upper()`，
那么有人改坏了那个函数，复算会**跟着一起错**，闸门就成了橡皮图章。
两份独立的实现才有互相抓住的可能。

三类复算（对应三种知识形状）：

    bound     上界型：手册值必须落在 [下界, 上界] 之内（载流量）
    formula   闭合型：按公式独立算一遍，与声明的值比（I = P/U）
    decimal   十进制型：换算因子必须是 10 的整数次幂（单位换算）

⚠️ 三种都不是"重算同一个数"。重算同一个数只能验证算得对不对，
   验证不了**知识本身**对不对。它们验证的是**关系**：
   手册值合不合理、公式闭不闭合、因子是不是十进制 ——
   这些关系独立于手册存在，所以能当证人。
"""
from __future__ import annotations

import math
from dataclasses import dataclass

# ═══════════════════ 规则表（闸门自己的一份，不与器官共享） ═══════════════════

# 铜线载流量：每平方毫米的物理区间。
# ⚠️ 这不是"更准的数"，是一个**松的区间** —— 手册值落在里面，
#    说明它没离谱。下界防"写了个 1A 也算保守"，上界防"写了个 60A"。
LOWER_PER_MM2 = 4.0
UPPER_PER_MM2 = 11.0

# 闭合型复算的容差（浮点与四舍五入）
TOL = 0.01

# 独立公式表 —— 闸门自己实现，按 src 认领
_FORMULAS = {
    "I=P/U": lambda a: a["power_w"] / a["voltage_v"],
}


@dataclass
class Verdict:
    ok: bool
    why: str
    derived: float | None = None


class RecomputeGate:
    """复算闸门。**它是本模块唯一写卡的入口** —— 所以"漏网的卡"结构上不存在。

    `attached` 是拔掉开关（§15.2）：拔掉后所有复算一律不通过，
    于是 §25 的铁律原样生效 —— 退回"没有证人"，卡不再新增。
    ⚠️ 拔掉**不影响**已经写在账本上的卡：记忆不依赖核实它的人还在。
    """

    def __init__(self, attached: bool = True):
        self.attached = attached
        # ---- 观测 ----
        self.verified = 0       # ★ 复算通过（= 专业卡的新增来源）
        self.conflicts = 0      # ★ 复算不一致被拦下（表里有错数据就该 > 0）
        self.dim_fails = 0      # ★ 量纲不自洽被拦下
        self.uncheckable = 0    # 查到了但复算不了（说不出来路，诚实拒收）
        self.written = 0        # 经本闸门写出的卡数
        # 闸门**签发过**的卡键 —— 给 audit() 当对账基准用。
        self.written_keys: set[str] = set()

    # ---------------- 拔掉开关 ----------------
    def detach(self) -> None:
        self.attached = False

    def attach(self) -> None:
        self.attached = True

    # ---------------- 复算 ----------------
    def check(self, out: dict) -> Verdict:
        """核一份器官产出。⚠️ 只看它交出来的 (值, 参数, 形状)，不调它任何代码。"""
        if not self.attached:
            return Verdict(False, "复算被拔掉")
        if not isinstance(out, dict) or not out.get("ok"):
            return Verdict(False, "器官没给出结论")
        kind = str(out.get("kind") or "")
        val = out.get("value")
        args = out.get("args") or {}
        if not isinstance(val, (int, float)) or isinstance(val, bool):
            return Verdict(False, "结论不是数值，复算不了")

        if kind == "bound":
            return self._bound(float(val), args)
        if kind == "formula":
            return self._formula(float(val), args, str(out.get("src") or ""))
        if kind == "decimal":
            return self._decimal(float(val), args)
        self.uncheckable += 1
        return Verdict(False, f"没有可用于复算的独立路径（kind={kind or '空'}）")

    def _bound(self, val: float, args: dict) -> Verdict:
        s = args.get("section")
        if not isinstance(s, (int, float)) or s <= 0:
            self.uncheckable += 1
            return Verdict(False, "缺截面，算不出该在什么区间")
        fold = 1.0 if args.get("material", "铜") == "铜" else 0.78
        lo = s * LOWER_PER_MM2 * fold
        hi = s * UPPER_PER_MM2 * fold
        if lo <= val <= hi:
            return Verdict(True, f"{val / s:.1f} A/mm² ∈ [{LOWER_PER_MM2:g}, {UPPER_PER_MM2:g}]",
                           derived=val / s)
        self.conflicts += 1
        return Verdict(False, f"越界：{val / s:.1f} A/mm² 不在 "
                              f"[{LOWER_PER_MM2:g}, {UPPER_PER_MM2:g}] 内")

    def _formula(self, val: float, args: dict, src: str) -> Verdict:
        fn = _FORMULAS.get(src)
        if fn is None:
            self.uncheckable += 1
            return Verdict(False, f"闸门不认识这条公式：{src or '空'}")
        try:
            d = float(fn(args))
        except Exception as exc:
            self.uncheckable += 1
            return Verdict(False, f"公式代不进去：{exc}")
        if abs(d) <= 1e-12:
            self.uncheckable += 1
            return Verdict(False, "公式结果为零，没法比")
        gap = abs(val - d) / abs(d)
        if gap <= TOL:
            return Verdict(True, f"独立算出 {d:.2f}，与声明一致", derived=d)
        self.conflicts += 1
        return Verdict(False, f"不一致：声明 {val:.2f}，独立算出 {d:.2f}")

    def _decimal(self, val: float, args: dict) -> Verdict:
        """换算因子必须是 10 的整数次幂。

        这是**结构性**判据：单位换算的所有因子（1000 / 1e-3 / 1e-6…）
        都由十进制前缀决定，天生是 10^k。所以"3 kW = 42 W"不用查表
        就能当场识破 —— 42/3 = 14 不是 10 的幂。
        """
        try:
            a, b = float(args["value"]), val
        except Exception:
            self.uncheckable += 1
            return Verdict(False, "缺原始值，算不出因子")
        if a == 0:
            self.uncheckable += 1
            return Verdict(False, "原始值为零")
        f = abs(b / a)
        k = round(math.log10(f))
        if abs(f / (10.0 ** k) - 1.0) <= TOL:
            return Verdict(True, f"因子 10^{k}", derived=f)
        self.dim_fails += 1
        return Verdict(False, f"因子 {f:g} 不是 10 的整数次幂")

    # ---------------- 唯一写卡入口 ----------------
    def verified_card(self, facts, query: str, sig: str, out: dict,
                      now: float = 0.0) -> bool:
        """复算通过 → 才写卡。**这是本模块写卡的唯一入口。**

        ⚠️ 结构性保证：想让一张没复算过的卡进账本，必须先绕过这个方法。
        那会在 diff 里留下痕迹 —— 和 `classify.peeks() == 0` 是同一个机制：
        **不是承诺，是够不着。**
        """
        v = self.check(out)
        if not v.ok:
            return False
        ok = facts.learn(str(query), sig, str(out.get("shown", "")),
                         source=str(out.get("src", "")), verified=True,
                         witness=f"复算（{v.why}）", now=now)
        if ok:
            from mind.facts import normalize
            self.verified += 1
            self.written += 1
            self.written_keys.add(normalize(query))
        return ok

    # ---------------- 审计 ----------------
    def audit(self, facts) -> int:
        """账本里挂着**复算凭据**、但闸门账上没有记录的卡数 —— 结构上恒 0。

        ⚠️ 它检测的是"有没有人绕过闸门造假卡"。恒 0 不是"还没接上"，
        是"带复算凭据的卡只有一条路能写出来"——
        和 `classify.peeks() == 0` 同一个机制：**不是承诺，是够不着。**
        """
        n = 0
        for key, c in facts.cards.items():
            w = str(getattr(c, "witness", ""))
            if w.startswith("复算") and key not in self.written_keys:
                n += 1
        return n

    def stats(self) -> dict:
        return {
            "trade_verified": self.verified,      # ★ 复算通过的次数
            "trade_conflicts": self.conflicts,    # ★ 复算判不一致
            "trade_dim_fails": self.dim_fails,    # ★ 十进制/量纲判不对
            "trade_uncheckable": self.uncheckable,  # 核不了（诚实拒收）
        }
