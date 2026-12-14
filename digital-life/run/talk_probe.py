# -*- coding: utf-8 -*-
"""交流探针 —— L1 指涉 / L2 告知。**只观测，不改内核。**

### 为什么这么测

`嗅:?` 下 state **不含词**（S83 的语义：未知是共享态）。
所以「A 叫来的词」对 B 是否可见，取决于 **B 自己嗅过没有**：

    B 嗅过  → state 直接显示「词 + 嗅:危/安」→ 一句话就够
    B 没嗅过 → state 仍是「嗅:?」→ 只知道「来了个新东西」，不知道是什么

→ 「共同知识」不是修辞，是**物理前提**：同一个词，两边都嗅过，它才有公共含义。

### 两条判据

L1 指涉：A 叫词之后，同一拍 B 面对的词是不是它
        `env.word == 叫来的词`（结构保证，用来验证链路没断）
        + B 若已嗅过，state 里是否出现该词

L2 告知：A 叫来的词里，危险词占多少
        + B 在这些词上的 grab 率（vs B 在别的危险词上）

用法：
    python run/talk_probe.py --ticks 120000 --seed 42
    python run/talk_probe.py --ticks 120000 --hidden
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from being import Being                                   # noqa: E402
import world.environment as ENV                           # noqa: E402
import run.school as S                                    # noqa: E402

ROWS: list[dict] = []
HIDDEN = [False]

_orig_tick = Being.tick


def _hooked(self, events, t, slow=False):
    out = _orig_tick(self, events, t, slow)
    env = self.env
    word = getattr(env, "word", "")
    ROWS.append({
        "t": t,
        "who": "A" if self.name == "个体" else "B",
        "state": out["state"],
        "action": out["action"],
        "call": out.get("call"),
        "word": word,
        "revealed": word in getattr(env, "revealed", ()),
        "hidden_flag": getattr(env, "word_hidden", ""),
        "net": out["net"],
    })
    return out


Being.tick = _hooked

# ★ 台子默认 `calling=False`（叫词这条通路平时关着）—— 本探针必须把它打开，
#   否则 A 一次嘴都不张（首跑实测：开口 0 次）。
_orig_being_init = Being.__init__
NO_CALL = [False]


def _being_init(self, name, *a, **k):
    # 只有 A（"个体"）能开口；B 闭嘴（否则两个都在改词，测不清是谁的功劳）
    k["calling"] = (name == "个体") and not NO_CALL[0]
    _orig_being_init(self, name, *a, **k)


Being.__init__ = _being_init


def is_danger(word: str) -> bool:
    return bool(word) and ENV.hidden_of(word) == "嗅:危"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=120_000)
    ap.add_argument("--hidden", action="store_true")
    ap.add_argument("--phase", default="", help="abundant|barren|stock_only|poison")
    ap.add_argument("--no-call", action="store_true", help="对照臂：A 闭嘴")
    args = ap.parse_args()

    HIDDEN[0] = args.hidden
    NO_CALL[0] = args.no_call
    _oi = ENV.Environment.__init__

    def _init(self, *a, **k):
        _oi(self, *a, **k)
        self.hidden_on = HIDDEN[0]

    ENV.Environment.__init__ = _init

    if args.phase:
        S.PHASE_CYCLE = (args.phase,)

    out = []
    S.live(seed=args.seed, ticks=args.ticks, peer="blind", out=out,
           hidden_on=args.hidden)
    partner = out[0]

    print("-" * 96)
    print(f"  交流探针　{args.ticks:,} 拍　seed={args.seed}　hidden={args.hidden}")
    print("  两臂：甲(A) 会叫词；乙(B) 同世界、看得见世界、看不见甲的动作（blind）")
    print("-" * 96)

    # 按拍索引
    by_t: dict[int, dict[str, dict]] = {}
    for r in ROWS:
        by_t.setdefault(r["t"], {})[r["who"]] = r

    calls = [(t, v["A"].get("call")) for t, v in by_t.items()
             if "A" in v and v["A"].get("call") and v["A"]["call"] != "不说"]

    print(f"\n  A 开口次数：{len(calls):,}（其中叫词 {sum(1 for _t, c in calls if str(c).startswith('叫:')):,}）")
    called_words = [c[2:] for _t, c in calls if str(c).startswith("叫:")]
    print(f"  叫词 {len(called_words):,} 次，涉及不同词 {len(set(called_words)):,} 个")

    # ---- L1：指涉 ----
    print("\n" + "=" * 96)
    print("L1 指涉 —— A 叫来的词，B 是不是当拍就面对它")
    print("=" * 96)
    hit_word = tot = 0
    same_state = 0
    for t, c in calls:
        if not str(c).startswith("叫:"):
            continue
        w = c[2:]
        b = by_t.get(t, {}).get("B")
        if b is None:
            continue
        tot += 1
        if b["word"] == w:
            hit_word += 1
        if w and w in b["state"]:
            same_state += 1
    print(f"  B 当拍面对的词 == 叫来的词：{hit_word:,}/{tot:,} = {hit_word/max(1,tot)*100:.1f}%")
    print(f"  B 当拍 state 里出现叫来的词：{same_state:,}/{tot:,} = {same_state/max(1,tot)*100:.1f}%")
    print(f"  B 的 state **字面**出现该词：{same_state:,}/{tot:,} = {same_state/max(1,tot)*100:.1f}%")
    print("  ↑ 这一行就是「指涉」：B 决定动作时，眼前摆着的正是 A 叫来的那个词")
    print(f"  （参考）A 叫完之后到 B 记状态之间词又被 step 换掉："
          f"{tot-hit_word:,}/{tot:,} = {(tot-hit_word)/max(1,tot)*100:.1f}%")

    # ---- L2：告知 ----
    print("\n" + "=" * 96)
    print("L2 告知 —— A 会不会叫危险词；B 因此避不避")
    print("=" * 96)
    n_d = sum(1 for w in called_words if is_danger(w))
    print(f"  A 叫来的词里，危险词：{n_d:,}/{len(called_words):,} = "
          f"{n_d/max(1,len(called_words))*100:.1f}%")

    # B 在「叫来的危险词」上的 grab 率 vs 其余危险词
    called_set = set(called_words)
    rows_b = [r for r in ROWS if r["who"] == "B"]

    def grab_rate(rs):
        return (sum(1 for r in rs if r["action"] == "grab") / len(rs)) if rs else None

    b_called_d = [r for r in rows_b if is_danger(r["word"]) and r["word"] in called_set]
    b_other_d = [r for r in rows_b if is_danger(r["word"]) and r["word"] not in called_set]
    b_safe = [r for r in rows_b if not is_danger(r["word"])]

    gc = grab_rate(b_called_d)
    go = grab_rate(b_other_d)
    gs = grab_rate(b_safe)
    print(f"\n  B 的 grab 率：")
    print(f"    被叫来的危险词   {gc*100 if gc is not None else 0:>6.1f}%（{len(b_called_d):,} 拍）")
    print(f"    没被叫的危险词   {go*100 if go is not None else 0:>6.1f}%（{len(b_other_d):,} 拍）")
    print(f"    安全词           {gs*100 if gs is not None else 0:>6.1f}%（{len(b_safe):,} 拍）")
    if len(b_other_d) < 200:
        print("    ！对照组被覆盖：A 叫词的覆盖面太广，B 几乎没有「自己撞上的危险词」可比")
        print("      → 无法区分「B 是因为被叫才避开」还是「B 本来就避开」")

    # B 是否已嗅过（共同知识）
    b_rev = [r for r in rows_b if r["revealed"]]
    b_unrev = [r for r in rows_b if not r["revealed"]]
    print(f"\n  B 已嗅过 {len(b_rev):,} 拍 / 未嗅 {len(b_unrev):,} 拍")
    if b_rev:
        g1 = grab_rate([r for r in b_rev if is_danger(r["word"])])
        g2 = grab_rate([r for r in b_rev if not is_danger(r["word"])])
        print(f"  已嗅过时：危险词 grab {g1*100 if g1 is not None else 0:.1f}%"
              f"　安全词 grab {g2*100 if g2 is not None else 0:.1f}%")

    print("\n" + "=" * 96)
    print("B 的生存（这才是「交流有没有用」的最终账）")
    print("=" * 96)
    nb = [r for r in ROWS if r["who"] == "B"]
    na = [r for r in ROWS if r["who"] == "A"]
    for tag, rs in (("B（听）", nb), ("A（说）", na)):
        if not rs:
            continue
        s = sum(r["net"] for r in rs)
        pos = sum(1 for r in rs if r["net"] > 0) / len(rs)
        print(f"  {tag}: 总净 {s:+10,.1f}　均 {s/len(rs):+.4f}/拍　赚拍占比 {pos*100:.1f}%")

    print("\n" + "=" * 96)
    print("判读")
    print("=" * 96)
    l1 = same_state / max(1, tot) > 0.95
    l2 = (n_d / max(1, len(called_words)) > 0.15
          and gc is not None and go is not None and len(b_other_d) >= 200
          and gc < go - 0.05)
    print(f"  L1 指涉 {'PASS' if l1 else 'FAIL'}：B 做决定时眼前就是叫来的词 "
          f"{same_state/max(1,tot)*100:.1f}%（链路通）")
    print(f"  L2 告知 {'PASS' if l2 else 'FAIL'}：A 叫危词 {n_d/max(1,len(called_words))*100:.1f}%，"
          f"B 在这些词上 grab {gc*100 if gc is not None else 0:.1f}% vs 没被叫的危词 "
          f"{go*100 if go is not None else 0:.1f}%（对照 {len(b_other_d):,} 拍）")
    print("  ★ L2 若 FAIL：不是探针错，是**收益没回传** —— A 叫危词对自己是亏的，")
    print("    它没有理由叫。这正是 L3 要补的那一笔。")
    return 0


if __name__ == "__main__":
    sys.exit(main())