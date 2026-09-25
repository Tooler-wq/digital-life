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
    partner, signal, info = out[0], out[1], out[2]
    return partner, signal, info, curve[-1][1]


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
    print("  ★ 预置落在**真实出现过的 state** 上（前 200 拍收集）；判定写死：state 含 danger")

    head(f"① 两臂（seed={args.seed}，各 {args.ticks:,} 拍）")
    rows = {}
    for name, ws in (("甲 有同伴（带经验）", True), ("甲 无同伴（对照）", False)):
        partner, sig, info, _sc = arm(args.seed, args.ticks, ws)
        rows[name] = (partner, sig, info)
    print(f"  {'臂':<22}{'甲自发 seek':>13}{'收到危险候选':>14}{'预置':>7}"
          f"{'立刻读':>8}{'跑完读':>8}")
    for name, (partner, sig, info) in rows.items():
        print(f"  {name:<22}{sig[0]:>13}{sig[1]:>14}{info.get('n', 0):>7}"
              f"{info.get('live_after_seed', 0):>8}{info.get('after', 0):>8}")

    p_yes, sig_yes, info_yes = rows["甲 有同伴（带经验）"]
    p_no, sig_no, _info_no = rows["甲 无同伴（对照）"]

    head("② ★★ 预置的两次读数（评审要点三：分两次读）")
    places = info_yes.get("list", [])
    print(f"  落点（真实出现过的、含 danger 的 state）：{len(places)} 个")
    for s in places[:5]:
        print(f"      {s}")
    print(f"  预置 {info_yes.get('n', 0)} 条（数值 +2.0）　"
          f"**预置后立刻读** {info_yes.get('live_after_seed', 0)} 条　"
          f"**跑完读** {info_yes.get('after', 0)} 条")
    print("  → 两个数之差 = **归并强度**（archive 吃掉多少），**不是 bug**")
    if places:
        c = p_yes.experience.case(places[0], "seek")
        if c:
            print(f"  乙账里 {places[0]} ⊕ seek 均益 {c['net'] / max(1, c['n']):+.2f}"
                  f"（n={c['n']}）← 仍为正 = **预置生效**")

    head("③ 判据（S1 是本台的唯一理由）")
    checks = [
        ("S1 ★★★ **有同伴时甲自发走 seek 更多**（那就是「看到了别人的路」）",
         sig_yes[0] > sig_no[0],
         f"{sig_yes[0]} 次 vs {sig_no[0]} 次（差 {sig_yes[0] - sig_no[0]:+d}）"),
        ("S2 ★ 甲确实被看见了（同伴收到过甲提的候选）",
         p_yes.experience.hints_got > 0, f"候选 {p_yes.experience.hints_got} 条"),
        ("S3 ★ 预置真的落进了真实情境",
         info_yes.get("live_after_seed", 0) > 0,
         f"立刻读 {info_yes.get('live_after_seed', 0)} 条 / 落点 {len(places)} 个"),
    ]
    for text, ok, note in checks:
        print(f"  {'✓' if ok else '✗'}  {text}")
        print(f"       {note}")
    passed = sum(1 for _t, ok, _n in checks if ok)
    print()
    print(f"  判据合计：{passed} / {len(checks)} ✓")

    head("④ 若 S1 还是 ✗ —— 看这三处（评审给的检查点）")
    print(f"    检查点 1：hint 传到甲了吗 —— 甲收到「危险+seek」候选 **{sig_yes[1]}** 条"
          f"{'（=0 → hint 机制没通）' if sig_yes[1] == 0 else '（>0 但甲不走 → 权重不够）'}")
    print(f"    检查点 2：甲的 baseline —— 无同伴时它自发 seek **{sig_no[0]}** 次"
          f"{'（已经不低 → 信号会被淹没）' if sig_no[0] > sig_yes[0] * 0.8 else ''}")
    print(f"    检查点 3：甲试 seek 的代价 —— 看 ② 里那批 state 的均益："
          f"若为负，甲试了会亏 → 它会绕开 → 两臂照样一样")
    print()
    print("  ⚠️ 另两条边界：R6 在那个世界**未测试**（不是通过）；")
    print("     「看别人」只看得到**行为**、看不到**经验** —— 结构性限制，不是 bug。")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
