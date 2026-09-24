"""行业规范器 —— 把「专业」接进来。（§26 实验稿：电工生态位）

═══════════════════════════════════════════════════════════════════
  先问清楚：这一章补的是哪个缺口
═══════════════════════════════════════════════════════════════════

§25 的长跑给出了一个冷冰冰的结论：

    有证人 → 卡能长（1 张卡省了 8 次外呼）
    没证人 → 卡恒为 0

也就是说：**孤岛上的生命，学不到任何东西。**

可现实里有一大类知识根本不是"某个人说的" —— 它是**可复算**的：

    载流量、导线面积、电压降、功率电流换算、单位换算……
    这些知识的核实方式不是"问人点头"，是**自己再核一遍对得上**。

所以这一章不是给记忆灌数据（那是外购），而是把**可复算的权威来源**
接成器官，让 §25 那条闭环在一个专业领域里真正跑起来。

═══════════════════════════════════════════════════════════════════
  边界一：器官只许「查得到」，不许「想得出来」
═══════════════════════════════════════════════════════════════════

本模块每个函数都是**纯查表 / 纯代入**：给定参数 → 唯一输出。
没有「我觉得」，没有「建议选」，没有「通常最好」。

签名里也没有自由文本的问题 —— 参数是从题面里**抠**出来的数字与词
（一次正则，不是一次推理，和 `toolbox._extract_expr` 同源）。

为什么这么苛刻？因为一旦它开始给建议，它就从**器材**变成了**专家**：

    公理 7 说能力可外挂 —— 手册可以外挂。
    但"替你判断该选哪根线"如果是外购来的，
    这个系统就只是别人的壳。

═══════════════════════════════════════════════════════════════════
  边界二（实现在 mind/recompute.py）：只有**复算得过**的产出才配当证人
═══════════════════════════════════════════════════════════════════

手册在项目里**不是**证人 —— 那还是「别人说的」。
证人是**复算**：换一条独立路径再核一遍。

两条边界是**咬合**的，不是并列的：

    正因为这里只查表、只代入公式（边界一），
    它的输出才可能被另一条独立路径复算（边界二）。
    如果它会推理，就没有第二条路可核 ——
    它说的话就只能"信"，而"信"正是 §18.3 要防的那个洞。

⚠️ 所以器官的返回值里**必须带着它用的参数**（`args`）：
   光给结论，内核就没法复算，那条独立路径就被切断了。
   这是 §23 那条教训的又一次应用 —— 让产出方把
   (结果, 出处) 一起交出来，别让调用方去反推。
"""
from __future__ import annotations

import re

# ═══════════════════ 规范表（手写，明敷铜线经验值） ═══════════════════
#
# ⚠️ 这不是一份标准，是**最小的可实验样本**：条目少、来源单一、
#    每条都写清了出处。真接进来的时候，它应该变成一份可版本化的
#    数据文件（谁的规范、哪一版、哪一条），而不是代码里的字典。
#
# ⚠️ 这里刻意**只放正确的数据**。错数据由探针注入（monkeypatch），
#    用来验证"复算闸门拦不拦得住" —— 演示用的假数据不许混进产品表。

# 截面(mm²) → 载流量(A)，出处=明敷经验值
AMPACITY: dict[float, float] = {
    1.5: 14.0,
    2.5: 20.0,
    4.0: 27.0,
    6.0: 36.0,
    10.0: 50.0,
}
AMPACITY_SRC = "明敷经验值"

# 理论上界 —— ⚠️ **故意不放在这里**。
#
# 复算用的区间（每平方多少安）归闸门（`mind/recompute.py`）自己写一份。
# 器官只管"表里写的是什么"，闸门只管"这事合不合理"，两边不共享一个字。
# 共享的话，有人改坏了这边的系数，复算会跟着一起错 —— 闸门就成了橡皮图章。

# 材质折减
MATERIAL_FOLD: dict[str, float] = {"铜": 1.0, "铝": 0.78}

# 单位 → (量纲, 折基准系数)
UNITS: dict[str, tuple[str, float]] = {
    "A": ("电流", 1.0), "mA": ("电流", 0.001),
    "V": ("电压", 1.0), "kV": ("电压", 1000.0),
    "W": ("功率", 1.0), "kW": ("功率", 1000.0),
    "mm2": ("面积", 1.0), "m2": ("面积", 1e6),
}

# ═══════════════════ 领域词表（交给 §26 的**独立标注层**） ═══════════════════
#
# ⚠️ §26 F3 修过一次 —— 第一版把这张表用 `classify.grow()` 注册成了
#    **分类桶**「用电规范」，结果 8 道陷阱题 7 道被吸进来
#    （「3 的平方是多少」因为带个"平方"字）。
#
#    根因不是词表太宽，是**维度错了**：
#        分类 = 任务形状（算术 / 事实查询 / 闲聊）
#        领域 = 题材    （电工 / 烹饪 / 天文）
#    两者正交。硬塞进同一维，词表就既想描述题材、又被当成了形状判据。
#
#    现在领域归 `mind/domain.py` 独立标注，本模块只提供两张词表。
#    器官上场靠"题面**标了**用电规范"，不靠"题面**改名**叫用电规范"。
#
# ⚠️ 词表分两档，是为了让**标注自己**也不贪心（详见 domain.py 文件头）：
DOMAIN_BUCKET = "用电规范"

# 锚词 —— 几乎只出现在电工语境，命中一个就够
DOMAIN_ANCHOR = ("载流量", "线径", "断路器", "跳闸", "零线", "火线",
                 "熔断", "电压降", "配线", "空开", "导线", "电缆",
                 "铜线", "铝线", "接线", "配电", "电线")

# 弱词 —— 单独出现太容易是别的意思（"3 的平方"、"接地气"、"回路=死循环"），
#         要**锚词 ≥1 或 弱词 ≥2** 才认。这条门槛就是陷阱题的护栏。
DOMAIN_WEAK = ("平方", "截面", "回路", "接地", "漏电", "插座",
               "电流", "电压")

DOMAIN_TERMS = DOMAIN_ANCHOR + DOMAIN_WEAK     # 全量（观测 / 兼容旧引用）

# ═══════════════════ 题面参数抽取（一次正则，不是一次推理） ═══════════════════

_SEC = re.compile(r"(\d+(?:\.\d+)?)\s*(?:平方毫米|平方|mm2|mm²|方)")
_MAT = re.compile(r"(铜|铝)")
_PWR = re.compile(r"(\d+(?:\.\d+)?)\s*(kW|千瓦|W|瓦)", re.I)
_VOLT = re.compile(r"(\d+(?:\.\d+)?)\s*(kV|千伏|V|伏)", re.I)
_CONV = re.compile(
    r"(\d+(?:\.\d+)?)\s*(kW|千瓦|W|瓦|mA|毫安|A|安|kV|千伏|V|伏|mm2|平方毫米|m2|平方米)"
    r"\s*(?:换算成|换成|等于|是多少|=|→)\s*"
    r"(kW|瓦千|W|瓦|mA|毫安|A|安|kV|千伏|V|伏|mm2|平方毫米|m2|平方米)",
    re.I)

_ALIAS = {"千瓦": "kW", "瓦": "W", "毫安": "mA", "安": "A",
          "千伏": "kV", "伏": "V", "平方毫米": "mm2", "平方米": "m2",
          "瓦千": "kW"}


def _unit(u: str) -> str:
    u = u.strip()
    return _ALIAS.get(u, u if u in UNITS else u)


# ═══════════════════ ① 载流量（查表） ═══════════════════

def ampacity(section: float, material: str = "铜") -> dict:
    """查表。**表里没有就是没有** —— 不许插值、不许外推。

    ⚠️ 插值看着无害，实则是在替人做判断：把 1.5 和 2.5 之间"算"出一个 1.8
    平方的载流量，等于**凭空造了一条规范**。宁可说「这一档我没有」。

    ⚠️ 返回值里的 `args` 是给**闸门**复算用的（§26 边界二）：
    光给结论，内核就没法走独立路径核它 —— 那条路一断，手册就又变回
    "别人说的"，成了 §18.3 的污染源。
    """
    s = float(section)
    v = AMPACITY.get(s)
    if v is None:
        return {"ok": False, "err": f"表里没有 {s} mm² 这一档（不插值、不外推）"}
    fold = MATERIAL_FOLD.get(material, 1.0)
    return {"ok": True, "value": v * fold, "unit": "A", "dim": "电流",
            "kind": "bound", "src": AMPACITY_SRC,
            "args": {"section": s, "material": material},
            "shown": f"{s} mm² {material}线 {AMPACITY_SRC}载流量 "
                     f"{v * fold:g} A（出处：{AMPACITY_SRC}）"}


def wire_tool(args: dict) -> dict:
    q = str(args.get("query", ""))
    m = _SEC.search(q)
    if not m:
        return {"ok": False, "err": "没找到截面（如「2.5 平方」）"}
    mat = _MAT.search(q)
    return ampacity(float(m.group(1)), mat.group(1) if mat else "铜")


# ═══════════════════ ② 单位换算（纯系数） ═══════════════════

def convert(value: float, frm: str, to: str) -> dict:
    frm, to = _unit(frm), _unit(to)
    if frm not in UNITS or to not in UNITS:
        return {"ok": False, "err": f"不认识的单位：{frm}/{to}"}
    d1, k1 = UNITS[frm]
    d2, k2 = UNITS[to]
    if d1 != d2:
        # ⚠️ 跨量纲换算必须**报错**，不许"尽力而为"。
        #    3 kW 换不成 3 A —— 中间还差一个电压，那是另一个问题。
        return {"ok": False, "err": f"量纲不同（{d1} vs {d2}），换不了"}
    out = float(value) * k1 / k2
    return {"ok": True, "value": out, "unit": to, "dim": d2,
            "kind": "decimal", "src": "单位定义",
            "args": {"value": float(value), "frm": frm, "to": to},
            "shown": f"{value:g} {frm} = {out:g} {to}（出处：单位定义）"}


def unit_tool(args: dict) -> dict:
    q = str(args.get("query", ""))
    m = _CONV.search(q)
    if not m:
        return {"ok": False, "err": "没看懂要换什么（如「3 kW 换算成 W」）"}
    return convert(float(m.group(1)), m.group(2), m.group(3))


# ═══════════════════ ③ 欧姆/功率公式（纯代入） ═══════════════════

def current(power_w: float, voltage_v: float) -> dict:
    """I = P / U。纯代入 —— 公式不是我说的，是定义的。"""
    if voltage_v == 0:
        return {"ok": False, "err": "电压为 0，算不了"}
    i = float(power_w) / float(voltage_v)
    return {"ok": True, "value": i, "unit": "A", "dim": "电流",
            "kind": "formula", "src": "I=P/U",
            "args": {"power_w": float(power_w), "voltage_v": float(voltage_v)},
            "shown": f"P={power_w:g}W, U={voltage_v:g}V → I={i:.2f}A（出处：I=P/U）"}


def ohm_tool(args: dict) -> dict:
    q = str(args.get("query", ""))
    pm = _PWR.search(q)
    vm = _VOLT.search(q)
    if not pm or not vm:
        return {"ok": False, "err": "要同时给出功率和电压"}
    pw, pu = float(pm.group(1)), _unit(pm.group(2))
    vv, vu = float(vm.group(1)), _unit(vm.group(2))
    pw *= UNITS.get(pu, ("", 1.0))[1]
    vv *= UNITS.get(vu, ("", 1.0))[1]
    return current(pw, vv)


# ═══════════════════ 组装成器官 ═══════════════════

def make_tools():
    """返回 (name, capability, triggers, cost_ms, fn, exact, domains) 列表。

    ⚠️ `triggers` 匹配的是**任务形状**（类别签名），`domains` 匹配的是
    **题材**（§26 F3 的两维正交匹配，见 toolbox._fits）：

        triggers  「这个形状我碰不碰」  数字问题 / 事实查询
        domains   「这个题材我碰不碰」  空 = 通用，非空 = 只在这个领域上场

    载流量表**只对电工题**有意义 —— 它是领域器官（挑题材）。
    单位换算和 I=P/U 是通用物理常识，碰巧长在这个生态位里，
    所以它们**不挑题材**（`domains=()`），判据仍然是"这是个数字问题"。
    """
    from organs.toolbox import Tool
    spec = [
        # name, 能做什么, 形状触发, 成本, 函数, 精确, 题材
        ("wire", "载流量查表", ("含数字的其他问题",), 3, wire_tool, True,
         (DOMAIN_BUCKET,)),
        ("units", "单位换算", ("含数字的其他问题",), 3, unit_tool, True, ()),
        ("ohm", "功率电流公式", ("含数字的其他问题",), 3, ohm_tool, True, ()),
    ]
    return [Tool(n, c, t, m, f, exact=e, domains=d)
            for n, c, t, m, f, e, d in spec]


def register_domain() -> str:
    """把领域词表登记进 §26 的独立标注层。返回领域名；已存在则返回空串。

    ⚠️ §26 F3 之后这里**不再调 `classify.grow()`** ——
    领域不是分类桶，是另一个维度的标注。`domain.register()` 会顺手
    在分类层把这个名字钉成**保留名**，于是它俩再也不可能混在一起。
    """
    from mind import domain
    if not domain.register(DOMAIN_BUCKET,
                           anchor=DOMAIN_ANCHOR, weak=DOMAIN_WEAK):
        return ""
    return DOMAIN_BUCKET


def term_hits(text: str) -> list[str]:
    """题面命中了哪些领域词（只读，给 demo / 观测用）。"""
    return [t for t in DOMAIN_TERMS if t in str(text or "")]
