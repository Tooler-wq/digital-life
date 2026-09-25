# -*- coding: utf-8 -*-
"""S19 定参台 —— 把 `core/tuning.py` 里那些**【拍的】**刻度，用实验定下来。

★★ 先说清楚这一台**不做什么**（这是它最要紧的一条边界）：

    它**不找"最优"**。项目里没有目标函数（不引 loss / reward），
    所以"哪个值更好"这个问题**在本项目里没有定义**。

    它找的是**可行区间**：哪些取值能让那些台子的判据**全过**。
    而台子的判据本来就是"**机制成不成立**"的定义 ——
    所以这一步不引入任何外部标准，只是把"刻度"从**拍的**变成**验过的**。

★ 三种结局，都如实报：

    现值在区间内        → **不改值**，只把标注从【拍的】升级成【区间：…】
                          （多半是这种 —— 那正是最保守的结果：行为一个字不用变）
    现值不在区间内      → **必须报告**（现值踩在机制失效的地方，那是真问题）
    区间是全域          → 这个刻度**机制不依赖它**（自由的刻度，也是有用的结论）

★ 为什么这一轮才第一次做得成：S18 把刻度**集中到了一处** ——
  改 `tuning.py` 一行，全系统跟着变。分散在八个文件里的时候，这事没法干净地做。

⚠️ 做法是"改文件 → 跑台子 → 还原"，全程 `try/finally` 兜住；
   收尾还会核对 `tuning.py` **逐字还原**（C3 就是盯这个的）。

用法：

    python run/calibrate.py
    python run/calibrate.py --only SOLIDIFY_AT,COARSE_DECAY
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import core.tuning as tuning                       # noqa: E402

TUNING = ROOT / "core" / "tuning.py"

# ---------------------------------------------------------------------------
# 扫描表：刻度 → (候选值, 用哪些台子当判据)
#   ★ 挑台子的原则：挑**最贴近这个刻度**的，而且**跑得动**（school 67 秒就只留给真要它的）
#   ★ 候选值都围绕现值的量级取（粗扫，目的是划出区间，不是精调）
# ---------------------------------------------------------------------------
SWEEPS: dict[str, tuple[list, tuple[str, ...]]] = {
    # —— 通路权重（对照台的四臂最看这个）——
    "EXPLORE": ([0.1, 0.3, 0.6, 1.2, 2.4], ("control",)),
    "BASE": ([0.1, 0.3, 0.6, 1.2, 2.4], ("control",)),
    # —— 反射动力学（S3 那台就是为它写的）——
    "SOLIDIFY_AT": ([2, 4, 8, 16, 32], ("reflex",)),
    "MARGIN": ([0.0, 0.5, 1.0, 2.0, 4.0], ("reflex",)),
    "START_STRENGTH": ([1.2, 2.0, 4.0, 8.0], ("reflex",)),
    "HIT_GAIN": ([0.1, 0.2, 0.3, 0.45], ("reflex",)),
    "ACUTE_LOSS": ([0.4, 0.6, 1.2, 2.4], ("reflex",)),
    "CHRONIC_LOSS": ([0.02, 0.08, 0.15, 0.25], ("reflex",)),
    "BREAK_BELOW": ([0.4, 0.7, 1.0, 1.5], ("reflex",)),
    "BREAK_AFTER": ([2, 4, 6, 12, 24], ("reflex",)),
    "COOLDOWN": ([0, 10, 30, 100, 300], ("reflex",)),
    "SLOW_EVERY": ([5, 10, 20, 50], ("reflex",)),
    # —— 消化（S8 那台）——
    "KEEP_RECENT": ([8, 32, 64, 256], ("digest",)),
    "TRIGGER_AT": ([64, 128, 256, 512, 1024], ("digest",)),
    # —— 疼（前置那台 pain.py）——
    "ACUTE_RATE": ([1.0, 2.0, 3.0, 6.0, 12.0], ("pain",)),
    "CHRONIC_AFTER": ([2, 4, 8, 16, 32], ("pain",)),
    "GRUDGE_UP": ([0.4, 0.8, 1.5, 3.0, 6.0], ("pain",)),
    "GRUDGE_CAP": ([3.0, 6.0, 12.0, 24.0], ("pain",)),
    # —— 层级（S12 那台）——
    "MIN_SAMPLES": ([1, 2, 4, 8, 16], ("hierarchy",)),
    "COARSE_DECAY": ([0.5, 0.7, 0.85, 0.95, 0.99], ("hierarchy",)),
    # —— 叫词池（S14 那台）——
    "CALL_POOL_SIZE": ([1, 2, 4, 8], ("calling",)),
    # —— 驱力（S1 那台 + 疼）——
    "DRIVE_HI": ([35.0, 60.0, 120.0], ("infant", "pain")),
    "DRIVE_NOISE": ([0.0, 0.2, 0.6, 1.2, 2.4], ("infant",)),
}

# ⚠️ 不扫的（如实写清为什么）
NOT_SCANNED = {
    "PAIN_FLOOR": "它是**原则**不是刻度（「疼不欠着」）—— 没有可扫的余地",
    "MIN_STATES": "【推导】出来的（一个情境不叫条件），不是拍的",
    "DEAD": "【依据】钉死的（一票否决必须刚性）",
    "DRIVE_LO": "半骨架 —— 它定义「什么叫不够」，动它要当机制改动",
    "DRIVE_LEVEL": "【依据】钉死的（出生即饿）",
    "PAIN_CEILING": "【依据】钉死的（防 PTSD 的上顶）",
    "RELIEF": "【依据】钉死的（乘性消退的形态）",
    "SOLIDIFY_EVERY": "【依据】钉死的（500 会挂判据，100 不影响）",
    "SOLIDIFY_AT_note": "",
}


def poke(const: str, value) -> bytes:
    """把 `tuning.py` 里那个常量改成新值，返回**改动前的整份原始字节**（供还原）。

    ★ 读写走**字节**（保留换行原样），中间用**字符串**处理（正则方便）——
      这个组合两头都对：`Path.read_text()` 会把 `\\r\\n` 归一成 `\\n`，
      写回就把整份文件的换行改掉了（这个仓库工作区是 CRLF），
      于是 `git status` 多出一个"看不懂的改动"。实测踩过两次。
    ⚠️ 只替换数值那一段（`CONST = 旧值` 的"旧值"），**注释原样留着** ——
       万一中途出事，文件也不至于被改花。
    """
    raw = TUNING.read_bytes()
    text = raw.decode("utf-8")
    pattern = rf"^({re.escape(const)} = )[^\s#]+"
    new, n = re.subn(pattern, lambda m: m.group(1) + repr(value), text, count=1, flags=re.M)
    if n != 1:
        raise RuntimeError(f"没能在 tuning.py 里定位到 {const}")
    TUNING.write_bytes(new.encode("utf-8"))
    return raw


def restore(raw: bytes) -> None:
    TUNING.write_bytes(raw)


def run_tab(name: str, timeout: int = 600) -> bool:
    """跑一个台子，判据全过 → True（台子的退出码就是它的判据结论）。"""
    p = subprocess.run([sys.executable, str(ROOT / "run" / f"{name}.py")],
                       capture_output=True, text=True, timeout=timeout, cwd=str(ROOT))
    return p.returncode == 0


def hr(n: int = 96) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None, help="只扫这些刻度（逗号分隔）")
    args = ap.parse_args()

    consts = list(SWEEPS) if not args.only else [c.strip() for c in args.only.split(",")]

    hr()
    print("  S19 定参 —— 把【拍的】刻度用实验划出**可行区间**")
    hr()
    print("  ★ 这一台**不找最优**（项目没有目标函数）：只问")
    print("    「哪些取值能让那些台子的判据全过」—— 判据就是「机制成不成立」的定义")
    print("  ★ 三种结局都会如实报：现值在区间内（不改值）/ 不在（真问题）/ 区间是全域（刻度自由）")
    print(f"  ★ 做法：改 `core/tuning.py` 一行 → 跑相关台子 → 还原（全程 try/finally）")

    before_bytes = TUNING.read_bytes()
    before_hash = hashlib.sha256(before_bytes).hexdigest()[:16]
    head(f"① 扫描（{len(consts)} 个刻度）")
    print(f"  {'刻度':<16}{'现值':>8}  {'候选值':<34}{'台子':<18}可行")
    results: list[tuple[str, list, list, tuple[str, ...]]] = []
    try:
        for const in consts:
            cands, tabs = SWEEPS[const]
            now = getattr(tuning, const)
            ok_vals: list = []
            marks: list[str] = []
            for v in cands:
                original = poke(const, v)
                try:
                    good = all(run_tab(t) for t in tabs)
                finally:
                    restore(original)
                marks.append(f"{v}{'✓' if good else '✗'}")
                if good:
                    ok_vals.append(v)
            results.append((const, cands, ok_vals, tabs))
            span = ("全域" if len(ok_vals) == len(cands)
                    else ("无" if not ok_vals else f"[{min(ok_vals)}, {max(ok_vals)}]"))
            print(f"  {const:<16}{str(now):>8}  {' '.join(marks):<34}{'+'.join(tabs):<18}{span}")
    finally:
        restore(before_bytes)                 # ★ 无论发生什么，都要还原

    # ★ 逐字还原要比**字节**，不是比"读回来的文本"——
    #   文本读取会把 \r\n 归一成 \n，换行被改了也看不出来（实测踩过一次）
    after_bytes = TUNING.read_bytes()
    after_hash = hashlib.sha256(after_bytes).hexdigest()[:16]
    restored = after_bytes == before_bytes

    # ---------- ② 结论 ----------
    head("② 结论（每个刻度的可行区间）")
    in_range, out_range, free, dead = [], [], [], []
    for const, cands, ok_vals, tabs in results:
        now = getattr(tuning, const)
        if not ok_vals:
            dead.append(const)
        elif len(ok_vals) == len(cands):
            free.append(const)
        elif min(ok_vals) <= now <= max(ok_vals):
            in_range.append(const)
        else:
            out_range.append(const)
    print(f"  ✓ 现值落在可行区间内：{len(in_range)} 个 —— 不用改值，只需把标注升级")
    if in_range:
        print(f"      {in_range}")
    print(f"  ★ 区间是全域（机制不依赖它）：{len(free)} 个")
    if free:
        print(f"      {free}")
    print(f"  ⚠️ 一个可行值都没有（机制太脆）：{len(dead)} 个")
    if dead:
        print(f"      {dead}")
    print(f"  ✗ ✗ 现值**不在**可行区间内（真问题）：{len(out_range)} 个")
    if out_range:
        print(f"      {out_range}")

    # ---------- ③ 没扫的，也如实交代 ----------
    head("③ 没扫的刻度（如实交代为什么）")
    for const, why in NOT_SCANNED.items():
        if why:
            print(f"  {const:<16}{why}")

    # ---------- 判据 ----------
    head("验收判据")
    c1 = restored
    c2 = not dead
    c3 = not out_range
    checks = [
        ("C1 ★★ `tuning.py` **逐字还原**（扫描完不许留下任何改动）",
         c1, f"字节级：{before_hash} == {after_hash}"),
        ("C2 每个刻度至少有一个可行值（机制不该脆到无处可站）",
         c2, f"全不可行的：{dead or '无'}"),
        ("C3 ★ 现值都在可行区间内（若不在，就是现值踩在机制失效处）",
         c3, f"跑到区间外的：{out_range or '无'}"),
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
