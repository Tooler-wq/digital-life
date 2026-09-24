"""领域标注层 —— 「题材」和「任务形状」是两件事。（§26 · F3 修复）

═══════════════════════════════════════════════════════════════════
  为什么领域**不能**是 §23 的一个桶
═══════════════════════════════════════════════════════════════════

§26 实验稿最初把领域词表用 `classify.grow()` 注册成分类桶「用电规范」，
挂在「事实查询」下。它看起来和"复盘长出来的桶"一模一样，但实测撞了墙：

规模测试里 **8 道陷阱题有 7 道被吸进「用电规范」** ——

    「3 的平方是多少」      ← 平方   → 用电规范 ✗
    「回路和死循环的区别」  ← 回路   → 用电规范 ✗
    「说点接地气的话」      ← 接地   → 用电规范 ✗
    「漏电一样的比喻」      ← 漏电   → 用电规范 ✗

问题不在"词表该收窄"。问题在于：**这两个问题本来就不是一个维度。**

    分类（§23）回答的是  **算术 / 事实查询 / 闲聊**   —— 任务形状
    领域        回答的是  **电工 / 烹饪 / 天文**     —— 题材

「3 的平方是多少」和「2.5 平方的铜线能带多少安」**形状相同**
（都是「含数字的其他问题」），**题材不同**（数学 vs 电工）。
硬塞进同一维，必然互相扭曲 —— 词表本来只想描述题材，
却被当成了形状判断的依据。

═══════════════════════════════════════════════════════════════════
  所以：领域是**独立的第二个维度**，而且它只做一件事
═══════════════════════════════════════════════════════════════════

    domain_of(text)  →  领域名 / 空串

它**不参与** `classify.signature()` —— 分类结果一个字都不受影响。
它只用来**收窄器官的候选**：标了「用电规范」的问题，才让载流量器官上场。

这一改，四条边界原样成立，而且比原来更干净：

    边界一（只看题面）  `domain_of(text)` 的入参同样**只有 text**
    边界二（细→粗）     领域没有阶梯，它只有"是 / 不是"
    记账隔离            ⚠️ 领域**不再**隔离 route 账 —— 形状分类本来
                        就是正确的记账粒度（专业题的形状就是"数字问题"）
    器官触发            从"抢桶名"变成"候选收窄"：
                        装载流量器官的条件是 `domain == 用电规范`，
                        而不是把这道题**改名**成「用电规范」

═══════════════════════════════════════════════════════════════════
  ⚠️ 领域标注自己也要防贪心 —— 锚词 / 弱词两档
═══════════════════════════════════════════════════════════════════

领域标注动摇不了记账（它只影响候选），所以误标的代价比"抢桶"小得多。
但它会**浪费一次器官调用**，还可能把「3 的平方」喂给载流量表。
所以标注本身也必须有证据门槛：

    锚词（自成证据）  载流量 / 线径 / 铜线 / 断路器 / 跳闸 / 接地线 ……
                      命中一个就够 —— 这些词几乎只出现在电工语境
    弱词（需佐证）    平方 / 截面 / 回路 / 接地 / 漏电 / 插座 / 电流 ……
                      单独出现太容易是别的意思（"3 的平方"、"接地气"）
                      要 **锚词 ≥ 1 或 弱词 ≥ 2** 才认

于是四个陷阱词（平方 / 回路 / 接地 / 漏电）**单独出现时全部落空**，
而"平方 + 铜线"、"平方 + 载流量"照旧认得出来。

⚠️ 这张表是**人写的骨头**，性质和 §23 的 `_SPLIT` 一模一样，不是学习。
   它不进存档 —— 重装即可复现（学出来的东西才需要跨世代）。
"""
from __future__ import annotations

# ═══════════════════ 保留桶名（领域名不许当分类桶） ═══════════════════

# 登记过的领域名会通过 `classify.reserve()` 钉进分类层的保留集，
# 于是 `classify.grow()` 永远长不出同名的分类桶 —— 这是 F3 的结构性保证：
#   旧版把领域注册成桶（代码路径已删），旧存档里若残留同名桶也会被拒收。
# 单向依赖：domain → classify（classify 不认识 domain，没有循环）。

# ═══════════════════ 领域登记表 ═══════════════════

# 领域名 → {"anchor": 锚词, "weak": 弱词}
_REGISTRY: dict[str, dict] = {}

# 拔掉开关（§15.2）—— 拔掉后 domain_of 一律返回空，
# 于是领域器官再也不上场（退回"这只是一道普通的数字题"）。
_attached = True


def _norm(terms) -> tuple[str, ...]:
    return tuple(dict.fromkeys(str(x).strip() for x in (terms or ())
                               if str(x).strip()))


def register(name: str, anchor=(), weak=()) -> bool:
    """登记一个领域。已存在 / 没词 → False。（**人写的骨头**，不是学习）

    ⚠️ 顺带做 F3 迁移：把旧版注册成 §23 分类桶的那个名字清掉，
    并在分类层把它钉成**保留名** —— 从此它俩再也不可能混在一起。
    """
    n = str(name or "").strip()
    if not n or n in _REGISTRY:
        return False
    a, w = _norm(anchor), _norm(weak)
    if not a and not w:
        return False
    _REGISTRY[n] = {"anchor": a, "weak": w}
    from mind import classify
    classify.reserve(n, a + w)
    return True


def domains() -> tuple[str, ...]:
    return tuple(_REGISTRY)


def terms(name: str) -> tuple[str, ...]:
    """一个领域的全部词（锚 + 弱），只读。给 demo / 观测用。"""
    spec = _REGISTRY.get(name)
    return (spec["anchor"] + spec["weak"]) if spec else ()


# ═══════════════════ 拔掉开关 ═══════════════════

def detach() -> None:
    global _attached
    _attached = False


def attach() -> None:
    global _attached
    _attached = True


def attached() -> bool:
    return _attached


# ═══════════════════ 标注 ═══════════════════

def domain_of(text: str) -> str:
    """这道题属于哪个领域。不属于任何登记过的领域 → 空串。

    ⚠️ 入参**只有 text** —— 和 `classify.signature_at` 同一条边界一：
       想让它看一眼结果，得先改这个签名（会在 diff 里留痕）。

    ⚠️ 这是个**纯函数**：不写任何账本、不计数。观测要计数的话，
       另设只读接口（`label_hits`），别让"看一眼"就产生副作用 ——
       那会让探针自己污染读数。
    """
    if not _attached:
        return ""
    t = str(text or "")
    if not t:
        return ""
    for name, spec in _REGISTRY.items():
        if any(k in t for k in spec["anchor"]):
            return name
        if sum(1 for k in spec["weak"] if k in t) >= 2:
            return name
    return ""


def label_hits(text: str) -> list[str]:
    """题面命中了哪些领域词（只读，给 demo / 观测用）。"""
    t = str(text or "")
    return [k for spec in _REGISTRY.values()
            for k in (spec["anchor"] + spec["weak"]) if k in t]


# ═══════════════════ 只读观测 ═══════════════════

def peeks() -> int:
    """「领域标注偷看过结果的次数」。

    ⚠️ 恒为 0，而且和 `classify.peeks()` 是同一个机制 ——
        `domain_of()` 的入参只有 text，结果根本没有通道能进来。
        **不是承诺，是够不着。**
    """
    return 0


def stats() -> dict:
    return {
        "domain_registered": len(_REGISTRY) if _attached else 0,
        "domain_terms": (sum(len(v["anchor"]) + len(v["weak"])
                             for v in _REGISTRY.values()) if _attached else 0),
        "domain_peeked": peeks(),          # ★ 恒为 0
    }
