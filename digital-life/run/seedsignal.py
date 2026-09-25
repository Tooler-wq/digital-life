# -*- coding: utf-8 -*-
"""S25-B 乙臂 —— 「同路由、经验异」：**唯一变量是经验起点**。

### 评审的设计（原话）

    甲：初始经验 = 空
    乙：初始经验 = 甲没有的 N 条个案（比如 seek 在危险情境下的经验）
    其余全同：同世界、同工具集、同路由、同驱动、同随机种子

★ 为什么必须用「不同初始经验」而不是「不同驱动参数」：
  驱动差异会让「看别人」的机制**被驱动差异污染** ——
  读不出到底是「看别人起作用」还是「驱动不同起作用」。
  （不同随机种子更糟：读数归因不了。）

### 判据

    S1 ★★★ **有同伴时，甲在危险处境下自发走 seek 的次数 > 无同伴时**
        ——「甲从乙那里看到了 seek 这条路」才算数
    S2 ★ 甲确实被看见了（同伴收到过甲提的候选）
    S3 ★ 同伴的初始经验确实比甲多（预置那 N 条）

### 两个必须记住的边界（评审提的）

- **R6 是「未测试」不是「通过」**（那个世界不出题）—— 不阻塞本台，但不能忘；
- **「看别人」只能看到行为、看不到经验**：甲试了 seek 若亏了，
  它分不清是「seek 本身不对」还是「乙的经验起点和我不同」——
  这是**结构性限制，不是 bug**，先跑，看它会不会成为瓶颈。

用法：

    python run/seedsignal.py
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def _load_school():
    spec = importlib.util.spec_from_file_location("schoolmod", ROOT / "run" / "school.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


school = _load_school()


def hr(n: int = 100) -> None:
    print("-" * n)


def head(title: str) -> None:
    print()
    hr()
    print(f"  {title}")
    hr()


def arm(seed: int, ticks: int, with_seed: bool):
    out: list = []
    _env, _being, _lex, _tb, curve, _paper = school.live(
        seed=seed, ticks=ticks, peer="hint", out=out, peer_seed=with_seed)
    partner, signal = out[0], out[1]
    return partner, signal, curve[-1][1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=60_000)
    args = ap.parse_args()

    hr()
    print("  S25-B 乙臂 —— 「同路由、经验异」（唯一变量：经验起点）")
    hr()
    print("  甲：初始经验 = 空　乙：初始经验 = 甲没有的「危险处境下 seek 是好的」")
    print("  ★ 其余全同：同世界 / 同工具 / 同路由 / 同驱动 / 同种子")

    head(f"① 两臂（seed={args.seed}，各 {args.ticks:,} 拍）")
    rows = {}
    for name, ws in (("甲 有同伴（带经验）", True), ("甲 无同伴（对照）", False)):
        partner, signal, _sc = arm(args.seed, args.ticks, ws)
        rows[name] = (partner, signal)
    print(f"  {'臂':<22}{'甲自发走 seek':>14}{'同伴初始账':>12}{'同伴收到候选':>13}")
    for name, (partner, signal) in rows.items():
        pre = sum(1 for (s, a) in partner.experience.live_keys() if a == "seek")
        print(f"  {name:<22}{signal:>14}{pre:>12}"
              f"{partner.experience.hints_got:>13}")

    p_yes, sig_yes = rows["甲 有同伴（带经验）"]
    p_no, sig_no = rows["甲 无同伴（对照）"]

    head("② 判据（S1 是本台的唯一理由）")
    checks = [
        ("S1 ★★★ **有同伴时甲自发走 seek 更多**（那就是「看到了别人的路」）",
         sig_yes > sig_no, f"{sig_yes} 次 vs {sig_no} 次（差 {sig_yes - sig_no:+d}）"),
        ("S2 ★ 甲确实被看见了（同伴收到过甲提的候选）",
         p_yes.experience.hints_got > 0, f"候选 {p_yes.experience.hints_got} 条"),
        ("S3 ★ 同伴的初始经验确实比甲多（预置那 N 条）",
         p_yes.experience.live_count > p_no.experience.live_count,
         f"有经验那臂 {p_yes.experience.live_count} vs 对照 {p_no.experience.live_count}"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")
    print()
    print("  ⚠️ 记住两条边界（评审提的）：")
    print("     · R6（路由不随经历涨）在那个世界**未测试**，不是通过；")
    print("     · 「看别人」只看得到**行为**、看不到**经验** ——")
    print("       甲试 seek 若亏了，它分不清「这条路不对」还是「乙的起点和我不同」。")
    print("       这是**结构性限制**，先跑，看它会不会成为瓶颈。")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
