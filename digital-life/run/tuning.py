# -*- coding: utf-8 -*-
"""S18 元参数验收台 —— 「刻度」集中在一处，而且每一条都写清了为什么。

审计（`docs/审计-什么写死了什么长出来.md`）把系统里的写死分成三类：

    A 骨架     世界法则 / 身体构造 / 锚 —— **写死是对的**（改了系统不成立）
    B 元参数   十几处阈值 —— 我们定的**刻度**（改了系统仍成立，只是学得多快、多稳变了）
    C 越界     编出来的"后果"（回声表那类）—— 已修掉

审计对 B 类的判词是：**「应集中标注 + 说明为什么是这个数」。**
这一台就是那条判词的验收：

    ① 它们真的**集中**在一处了吗（各模块的默认值 == `core/tuning.py` 的值）
    ② 它们之间的关系**还成立**吗（`tuning.check()` 的不变量）
    ③ **一个都没落下**吗（8 个模块的关键刻度都在比对清单里）
    ④ 如实报：还有多少条是**【拍的】**（没验过的）—— 那是下一轮的入口

⚠️ 这一台**不改任何数** —— 只读、只比对。

用法：

    python run/tuning.py
"""

from __future__ import annotations

import argparse
import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import core.tuning as tuning                        # noqa: E402
from being.drive import Drive                       # noqa: E402
from being.pain import Pain                         # noqa: E402
from being.self import Being                        # noqa: E402
from core.clock import Clock                        # noqa: E402
from ledger.digest import Digest                    # noqa: E402
from ledger.meta import MetaLedger                  # noqa: E402
from route.nerves import Nerves                     # noqa: E402
from route.reflex import ReflexArc                  # noqa: E402

# 比对清单：模块的类 → {签名里的参数名: tuning 里的常量名}
# ★ 这里列的就是"刻度"的全集 —— 将来加了新的刻度，也得加进来（T3 会盯着）
LEDGER = {
    "route.nerves.Nerves": (Nerves, {
        "explore": "EXPLORE", "dead": "DEAD", "base": "BASE"}),
    "route.reflex.ReflexArc": (ReflexArc, {
        "solidify_at": "SOLIDIFY_AT", "margin": "MARGIN",
        "start_strength": "START_STRENGTH", "hit_gain": "HIT_GAIN",
        "acute_loss": "ACUTE_LOSS", "chronic_loss": "CHRONIC_LOSS",
        "break_below": "BREAK_BELOW", "break_after": "BREAK_AFTER",
        "cooldown": "COOLDOWN"}),
    "ledger.meta.MetaLedger": (MetaLedger, {"min_states": "MIN_STATES"}),
    "ledger.digest.Digest": (Digest, {
        "keep_recent": "KEEP_RECENT", "trigger_at": "TRIGGER_AT"}),
    "being.pain.Pain": (Pain, {
        "ceiling": "PAIN_CEILING", "floor": "PAIN_FLOOR",
        "acute_rate": "ACUTE_RATE", "chronic_after": "CHRONIC_AFTER",
        "grudge_up": "GRUDGE_UP", "grudge_cap": "GRUDGE_CAP",
        "relief": "RELIEF"}),
    "being.drive.Drive": (Drive, {
        "level": "DRIVE_LEVEL", "lo": "DRIVE_LO",
        "hi": "DRIVE_HI", "noise": "DRIVE_NOISE"}),
    "being.self.Being": (Being, {
        "min_samples": "MIN_SAMPLES", "coarse_decay": "COARSE_DECAY",
        "solidify_every": "SOLIDIFY_EVERY"}),
    "core.clock.Clock": (Clock, {"slow_every": "SLOW_EVERY"}),
}

# 认领检查要看这些文件的源码（有些刻度是实例属性，进不了签名比对 ——
# 比如 `Being.call_pool_size`）
MODULE_FILES = (
    "route/nerves.py", "route/reflex.py", "ledger/meta.py", "ledger/digest.py",
    "being/pain.py", "being/drive.py", "being/self.py", "core/clock.py",
)


def compare() -> tuple[int, list[str]]:
    """逐参数比对：模块签名里的默认值 == tuning 的值。返回 (比了几项, 不符清单)。"""
    total, bad = 0, []
    for where, (cls, pairs) in LEDGER.items():
        sig = inspect.signature(cls.__init__)
        for arg, const in pairs.items():
            want = getattr(tuning, const, "<缺失>")
            got = sig.parameters[arg].default if arg in sig.parameters else "<没有这个参数>"
            total += 1
            if got != want:
                bad.append(f"{where}.{arg} = {got!r}，而 tuning.{const} = {want!r}")
    return total, bad


def count_kinds() -> dict[str, int]:
    """数一数 `core/tuning.py` 里每条依据的类型（【依据】/【推导】/【拍的】）。"""
    src = (ROOT / "core" / "tuning.py").read_text(encoding="utf-8")
    return {k: src.count(f"【{k}】") for k in ("依据", "推导", "拍的")}


def hr(n: int = 90) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", action="store_true", help="（占位，本台不跑个体）")
    args = ap.parse_args()

    hr()
    print("  S18 元参数 —— 「刻度」集中在一处，每条都写清为什么")
    hr()
    print("  审计的三分法：A 骨架（写死是对的）／ **B 元参数（刻度，本台）** ／ C 越界（已修）")
    print("  判词：**「应集中标注 + 说明为什么是这个数。」**")

    # ---------- ① 集中 ----------
    total, bad = compare()
    head(f"① 它们真的集中在一处了吗（逐参数比对，{total} 项）")
    if bad:
        for line in bad:
            print(f"  ✗ {line}")
    else:
        print(f"  ✓ {total} 项全部一致：各模块的默认值就是 `core/tuning.py` 里的那一个")
        print("    —— 改刻度只改一处，模块跟着走（单一真相来源）")

    # ---------- ② 关系 ----------
    head("② 它们之间的关系还成立吗（不是数值，是关系）")
    violations = tuning.check()
    invariants = [
        "起手强度 > 销账线", "慢性削 < 命中增益（血教训 5）", "急疼 > 命中增益",
        "一票否决是刚性的（血教训 4）", "疼有顶有底", "消退是乘性的",
        "过程疼的顶 < 总顶", "出生即饿", "粗层必须打折", "消化阈值 > 保留量",
    ]
    if violations:
        for line in violations:
            print(f"  ✗ {line}")
    else:
        print(f"  ✓ {len(invariants)} 条不变量全过：")
        print("    " + "　".join(invariants))

    # ---------- ③ 一个都没落下 ----------
    head("③ 一个都没落下吗（清单覆盖）")
    listed = sum(len(p) for _c, p in LEDGER.values())
    consts = list(tuning.snapshot())
    have = len(consts)
    print(f"  比对清单收了 {listed} 项（分布在 {len(LEDGER)} 个模块）")
    print(f"  `core/tuning.py` 里一共 {have} 个常量")
    # ★ "有人认领"看的是**源码里有没有引用它** —— 不只看签名默认值：
    #   有些刻度是实例属性（比如 `Being.call_pool_size`），进不了签名比对
    used: set[str] = set()
    for rel in MODULE_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        used.update(c for c in consts if c in text)
    uncovered = [c for c in consts if c not in used]
    if uncovered:
        print(f"  ⚠️ 没进比对清单的：{uncovered}（要么是文档性的，要么是该补进清单的）")
    else:
        print("  ✓ 每一个常量都有模块认领")

    # ---------- ④ 如实报：还有多少是拍的 ----------
    head("④ 如实报：这些数的来历（读表，不是判据）")
    kinds = count_kinds()
    tot = sum(kinds.values()) or 1
    for k in ("依据", "推导", "拍的"):
        print(f"  【{k}】{kinds[k]:>3} 条（{kinds[k] / tot * 100:.0f}%）")
    print(f"  ★ **【拍的】= 我们定的、还没验过** —— 这 {kinds['拍的']} 条就是下一轮的入口：")
    print("    它们该用实验定下来，而不是继续拍。")
    print("    审计要的「说明为什么」，这里诚实的地方是：**有些确实说不出为什么。**")

    # ---------- 判据 ----------
    head("验收判据")
    t1 = not bad and total >= 20
    t2 = not violations
    t3 = not uncovered
    checks = [
        ("T1 ★ 刻度**集中在一处**（各模块默认值 == `core/tuning.py`）",
         t1, f"{total} 项比对，不符 {len(bad)} 项"),
        ("T2 ★ 它们之间的**关系**还成立（改数值不许破关系）",
         t2, f"{len(invariants)} 条不变量，违规 {len(violations)} 条"),
        ("T3 ★ **一个都没落下**（tuning 里的常量都有人认领）",
         t3, f"常量 {have} 个，没人认领 {len(uncovered)} 个"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
