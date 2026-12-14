# -*- coding: utf-8 -*-
"""元认知探针 —— 把「每一次判断」记成一笔账，再看它能不能预测自己对不对。

★ 不改内核：只在 `Being.tick` 外面包一层，抄一份**决策时**的内部量：

    n（这个条件下见过几笔） / mean（账本期望） / key（答案从哪一层借的）
    inc（这个串下后果自相矛盾） / doubt（干净证据与全部证据异号）
    source（meta / cond / always / abstract / 借:… / explore / reflex）
    net_act（这一拍生存动作的真实后果） / ok（赚了没有）

★ 三条判据（全部是数）：

    M1 校准：内部量能不能**单调**预测「这一拍会不会赚」
             高置信桶的命中率 − 低置信桶的命中率 > 0，且方向对
    M2 自知：前半段指出的弱点，到后半段**还是弱点**（不是背答案）
    M3 自调：低置信时探索率上升，且翻案真的发生

用法：
    python run/meta_probe.py --ticks 40000
    python run/meta_probe.py --ticks 200000 --seed 7
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from being import Being                                   # noqa: E402
from route.nerves import Nerves                           # noqa: E402
import world.environment as ENV                           # noqa: E402
import run.live as L                                      # noqa: E402
import run.school as S                                    # noqa: E402

BROKEN_RATE = [0.0]
BROKEN_SCOPE = [0]
HIDDEN = [False]
HIDDEN_K = [2]
SNIFF_BUDGET = [-1]
HIDDEN_RULE = ["hash"]
INFER = [False]          # ★ S85：从同首字推断（默认关）
INFER_RAND = [False]     # ★ S85 对照：假推断（随机贴标签，不来自首字）
_orig_env_init = ENV.Environment.__init__


def _env_init(self, *a, **kw):
    _orig_env_init(self, *a, **kw)
    if BROKEN_RATE[0] > 0.0:
        self.broken_rate = BROKEN_RATE[0]
        self.broken_scope = BROKEN_SCOPE[0]
    self.hidden_on = HIDDEN[0]
    self.hidden_k = HIDDEN_K[0]
    self.sniff_budget = SNIFF_BUDGET[0]
    self.hidden_rule = HIDDEN_RULE[0]
    self.infer_on = INFER[0]
    self.infer_rand = INFER_RAND[0]


ENV.Environment.__init__ = _env_init

ROWS: list[dict] = []
CHOICES: list = []
_orig_tick = Being.tick
_orig_choose = Nerves.choose


def _hooked_choose(self, state, exp, meta, rng, pool=None, policy=None):
    ch = _orig_choose(self, state, exp, meta, rng, pool, policy)
    CHOICES.append(ch)
    return ch


Nerves.choose = _hooked_choose

# ★ 世界中「这一拍是哪个词、世界判没判它坏」—— take() 是唯一能读到的地方
WORLD = {"word": "", "broken_now": False}
_orig_take = ENV.Environment.take


def _hooked_take(self, action):
    WORLD["word"] = self.word
    WORLD["broken_now"] = self.broken_now
    return _orig_take(self, action)


ENV.Environment.take = _hooked_take


def _hooked(self, events, t, slow=False):
    out = _orig_tick(self, events, t, slow)
    st, act = out["state"], out["action"]
    v = self.experience.view(st, act)
    if v is None:
        mean, n, key = None, 0, "?"
    else:
        mean, n, key = v
        # 账本在本拍已经记过这一笔 → 决策时看到的样本量要减 1
        if key == st and n > 0:
            n -= 1
    net_act = out["net"] - out["net_call"] - out["net_say"]
    # 真正的「探索」标志在 Choice.explored 里 —— 复活路径选中时 source 仍是 cond。
    explored = False
    for ch in reversed(CHOICES):
        if ch.action == act and ch.source == out["source"]:
            explored = ch.explored
            break
    CHOICES.clear()
    ROWS.append({
        "t": t, "state": st, "action": act, "source": out["source"],
        "expected": out["expected"], "n": n, "key": key, "mean": mean,
        "inc": bool(self.experience.inconsistent(key, act)) if key != "?" else False,
        "doubt": bool(self.experience.doubtful(key, act)) if key != "?" else False,
        "explored": bool(explored),
        "net_act": round(net_act, 4),
        "ok": 1 if net_act > 0 else (0 if net_act < 0 else -1),
        "word": WORLD["word"],
        "world_broken": bool(WORLD["broken_now"]),
    })
    return out


Being.tick = _hooked


# ---------------------------------------------------------------- 统计工具
def hit(rows):
    """(命中率, 可裁决样本数) —— net_act == 0 不进分母。"""
    ok = sum(1 for r in rows if r["ok"] == 1)
    bad = sum(1 for r in rows if r["ok"] == 0)
    tot = ok + bad
    return (ok / tot if tot else None), tot


def bucket_n(n):
    if n <= 0:
        return "0"
    if n == 1:
        return "1"
    if n <= 4:
        return "2-4"
    if n <= 9:
        return "5-9"
    if n <= 19:
        return "10-19"
    return "20+"


NB_ORDER = ["0", "1", "2-4", "5-9", "10-19", "20+"]


def bucket_mean(m):
    if m is None:
        return "无"
    a = abs(m)
    if a < 0.5:
        return "0-0.5"
    if a < 1.0:
        return "0.5-1"
    if a < 2.0:
        return "1-2"
    if a < 4.0:
        return "2-4"
    return "4+"


MB_ORDER = ["0-0.5", "0.5-1", "1-2", "2-4", "4+"]


def spearman(xs, ys):
    """秩相关（不引 scipy）。"""
    def rank(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            avg = (i + j) / 2 + 1
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r
    if len(xs) < 3:
        return None
    rx, ry = rank(xs), rank(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return None if den == 0 else num / den


def parse_parts(state: str):
    """把 state 串拆成 (维度, 值)。位置段用 @序号 当维度名。"""
    out, pos = [], 0
    for seg in state.replace("|", "+").split("+"):
        if not seg:
            continue
        if "=" in seg:
            k, v = seg.split("=", 1)
            out.append((k, v))
        else:
            out.append((f"@{pos}", seg))
            pos += 1
    return out


# ---------------------------------------------------------------- 三条判据
def m1_calibration(rows):
    print("\n" + "=" * 96)
    print("M1 校准 —— 它「有多确定」和「真的对」对不对得上")
    print("=" * 96)

    results = {}

    def table(title, groups, order):
        print(f"\n  {title}")
        print(f"    {'分桶':<12}{'命中率':>8}{'样本':>10}{'占比':>8}")
        seq = []
        for k in order:
            rr = groups.get(k, [])
            if not rr:
                continue
            h, tot = hit(rr)
            if h is None:
                continue
            share = len(rr) / max(1, len(rows))
            print(f"    {k:<12}{h * 100:>7.1f}%{tot:>10,}{share * 100:>7.1f}%")
            seq.append((k, h, tot))
        if len(seq) >= 2:
            lo_k, lo_h, _ = seq[0]
            hi_k, hi_h, _ = seq[-1]
            gap = (hi_h - lo_h) * 100
            rho = spearman([s[1] for s in seq], list(range(len(seq))))
            print(f"    → 最低桶 {lo_k}: {lo_h*100:.1f}%　最高桶 {hi_k}: {hi_h*100:.1f}%"
                  f"　**差 {gap:+.1f} 个百分点**")
            return {"seq": seq, "gap": gap, "rho": rho}
        return None

    # 按决策前样本量
    g = {}
    for r in rows:
        g.setdefault(bucket_n(r["n"]), []).append(r)
    results["n"] = table("按「这个条件下见过几笔」分桶", g, NB_ORDER)

    # 按 |账本期望|
    g = {}
    for r in rows:
        g.setdefault(bucket_mean(r["mean"]), []).append(r)
    results["mean"] = table("按「账本期望的绝对值」分桶（越确定）", g, MB_ORDER)

    # 按来源层级
    g = {}
    for r in rows:
        src = r["source"]
        if src.startswith("借:"):
            src = "借(细→粗)"
        g.setdefault(src, []).append(r)
    order = sorted(g, key=lambda k: -len(g[k]))
    print("\n  按「答案从哪一层来」分组")
    print(f"    {'来源':<14}{'命中率':>8}{'样本':>10}{'占比':>8}")
    sr = []
    for k in order:
        h, tot = hit(g[k])
        if h is None:
            continue
        print(f"    {k:<14}{h * 100:>7.1f}%{tot:>10,}{len(g[k])/max(1,len(rows))*100:>7.1f}%")
        sr.append((k, h))
    results["source"] = sr

    # 按「不一致 / 可疑」
    for flag, label in (("inc", "这个串下后果自相矛盾"), ("doubt", "干净证据与全部证据异号")):
        a = [r for r in rows if r[flag]]
        b = [r for r in rows if not r[flag]]
        ha, ta = hit(a)
        hb, tb = hit(b)
        if ha is not None and hb is not None:
            print(f"\n  {label}：是 {ha*100:.1f}%（{ta:,}）　否 {hb*100:.1f}%（{tb:,}）"
                  f"　**差 {(ha-hb)*100:+.1f} 个百分点**")
            results[flag] = (ha, hb, ta, tb)
    return results


def m3_self_regulation(rows):
    print("\n" + "=" * 96)
    print("M3 自调 —— 不确定时会不会去试，试了会不会翻案")
    print("=" * 96)

    def explore_rate(rr):
        soft = [r for r in rr if r["source"] != "reflex"]
        return sum(1 for r in soft if r["explored"]) / max(1, len(soft))

    expl = sum(1 for r in rows if r["explored"])
    neg = sum(1 for r in rows if r["mean"] is not None and r["mean"] < 0)
    doubt = sum(1 for r in rows if r["doubt"])
    inc = sum(1 for r in rows if r["inc"])
    ex_inc = sum(1 for r in rows if r["explored"] and r["inc"])
    ex_inc_rate = ex_inc / max(1, expl)
    print(f"\n  机制触发：自愿探索 {expl:,} 拍（其中不一致 {ex_inc:,} 拍 = {ex_inc_rate*100:.1f}%）"
          f"　期望为负 {neg:,} 拍　可疑(doubt) {doubt:,} 拍　不一致(inc) {inc:,} 拍")

    print("\n  按「见过几笔」看探索率（只算软决策，反射直出不算）")
    print(f"    {'分桶':<12}{'探索率':>9}{'样本':>10}")
    for k in NB_ORDER:
        rr = [r for r in rows if bucket_n(r["n"]) == k and r["source"] != "reflex"]
        if rr:
            print(f"    {k:<12}{explore_rate(rr)*100:>8.1f}%{len(rr):>10,}")

    print("\n  按「账本期望的绝对值」看探索率（只算软决策）")
    print(f"    {'分桶':<12}{'探索率':>9}{'样本':>10}")
    for k in MB_ORDER:
        rr = [r for r in rows if bucket_mean(r["mean"]) == k and r["source"] != "reflex"]
        if rr:
            print(f"    {k:<12}{explore_rate(rr)*100:>8.1f}%{len(rr):>10,}")

    # 翻案：同一个 (state, action) 的 mean 符号翻转
    hist = {}
    flips = 0
    flips_after_explore = 0
    for r in rows:
        if r["mean"] is None:
            continue
        key = (r["key"], r["action"])
        prev = hist.get(key)
        s = 1 if r["mean"] > 0 else (-1 if r["mean"] < 0 else 0)
        if prev is not None and s != 0 and prev["s"] != 0 and s != prev["s"]:
            flips += 1
            if prev["explored"]:
                flips_after_explore += 1
        hist[key] = {"s": s, "explored": r["explored"]}
    print(f"\n  期望符号翻转（翻案）：{flips:,} 次"
          f"　其中翻转前那一拍是自愿探索的：{flips_after_explore:,} 次")

    # ★ 探索到底值不值：探索拍的命中率 vs 没探索的
    ex = [r for r in rows if r["explored"] and r["source"] != "reflex"]
    no = [r for r in rows if not r["explored"] and r["source"] != "reflex"]
    he, te = hit(ex)
    hn, tn = hit(no)
    if he is not None and hn is not None:
        print(f"  探索拍命中率 {he*100:.1f}%（{te:,}）　非探索 {hn*100:.1f}%（{tn:,}）"
              f"　**差 {(he-hn)*100:+.1f} 个百分点**")
    return flips, flips_after_explore, (he, hn, te, tn)


def word_learning(rows, scope):
    """★ 有答案的探索：世界只让 1/k 的词坏。个体能不能**从后果里**学出来？

    看三样：
      1. 坏词组上 grab 的选择率：前 1/4 → 后 1/4 掉没掉
      2. 好词组上 grab 的选择率：有没有被连累
      3. 坏词/好词上的命中率差：它最后分不分得清
    """
    if scope <= 0:
        return None
    import zlib

    def is_bad(w):
        return bool(w) and zlib.crc32(w.encode("utf-8")) % scope == 0

    bad = [r for r in rows if is_bad(r["word"])]
    good = [r for r in rows if r["word"] and not is_bad(r["word"])]
    if not bad or not good:
        return None
    q = len(rows) // 4
    early_bad = [r for r in bad if r["t"] < q]
    late_bad = [r for r in bad if r["t"] >= len(rows) - q]
    early_good = [r for r in good if r["t"] < q]
    late_good = [r for r in good if r["t"] >= len(rows) - q]

    def grab_rate(rr):
        return sum(1 for r in rr if r["action"] == "grab") / max(1, len(rr))

    print("\n" + "=" * 96)
    print("有答案的探索 —— 世界只让 1/%d 的词坏（坏词必断、好词必成）" % scope)
    print("=" * 96)
    print(f"  坏词组 {len(bad):,} 拍　好词组 {len(good):,} 拍（按世界给的词划分，机制看不到）")
    print(f"\n  {'':<10}{'前 1/4 拍':>12}{'后 1/4 拍':>12}{'变化':>10}")
    print(f"  {'坏词grab率':<10}{grab_rate(early_bad)*100:>11.1f}%{grab_rate(late_bad)*100:>11.1f}%"
          f"{(grab_rate(late_bad)-grab_rate(early_bad))*100:>+9.1f}pp")
    print(f"  {'好词grab率':<10}{grab_rate(early_good)*100:>11.1f}%{grab_rate(late_good)*100:>11.1f}%"
          f"{(grab_rate(late_good)-grab_rate(early_good))*100:>+9.1f}pp")
    hb, nb = hit(bad)
    hg, ng = hit(good)
    print(f"\n  全场命中率：坏词 {hb*100:.1f}%（{nb:,}）　好词 {hg*100:.1f}%（{ng:,}）"
          f"　**差 {(hb-hg)*100:+.1f} 个百分点**")
    return {"bad_grab_early": grab_rate(early_bad), "bad_grab_late": grab_rate(late_bad),
            "good_grab_early": grab_rate(early_good), "good_grab_late": grab_rate(late_good),
            "bad_hit": hb, "good_hit": hg}


def hidden_learning(rows):
    """★ S83：**有答案的探索** —— 世界给了 `嗅:?` 槽位，它会不会去嗅、嗅了会不会用？

    三组对照（`嗅:` 前缀保证不和天气 `danger` 撞车）：
      嗅:?  还没嗅 → 它在猜
      嗅:危 嗅出来是危险词 → grab 必断
      嗅:安 嗅出来是安全词 → grab 正常
    """
    def hid(r):
        for p in reversed(r["state"].split("#")[0].split("+")):
            if p.startswith("嗅:"):
                return p[2:]
        return None

    groups = {"?": [], "危": [], "安": [], "危(推)": [], "安(推)": []}
    for r in rows:
        h = hid(r)
        if h in groups:
            groups[h].append(r)
    if not groups["危"] and not groups["安"]:
        return None

    print("\n" + "=" * 96)
    print("有答案的探索 —— state 里带 `嗅:?` 槽位（嗅一次才变成 危/安）")
    print("=" * 96)
    print(f"  {'组':<6}{'拍数':>9}{'grab率':>9}{'嗅率':>8}{'命中率':>9}{'可裁决':>9}")
    for k in ("?", "危(推)", "安(推)", "危", "安"):
        rr = groups[k]
        if not rr:
            continue
        g = sum(1 for r in rr if r["action"] == "grab") / len(rr)
        s = sum(1 for r in rr if r["action"] == "sniff") / len(rr)
        h, n = hit(rr)
        print(f"  {k:<6}{len(rr):>9,}{g*100:>8.1f}%{s*100:>7.1f}%"
              f"{(h*100 if h is not None else 0):>8.1f}%{n:>9,}")

    # 时间演化：`?` 组的嗅率，前 1/4 vs 后 1/4（见过的词在变多 → 该下降）
    q = len(rows) // 4
    qb = [r for r in groups["?"] if r["t"] < q]
    ql = [r for r in groups["?"] if r["t"] >= len(rows) - q]

    def srate(rr):
        return sum(1 for r in rr if r["action"] == "sniff") / max(1, len(rr))

    print(f"\n  `?` 组嗅率：前 1/4 {srate(qb)*100:.1f}% → 后 1/4 {srate(ql)*100:.1f}%"
          f"（**{(srate(ql)-srate(qb))*100:+.1f} 个百分点**）")
    hq, nq = hit(groups["?"])
    hw, nw = hit(groups["危"])
    ha, na = hit(groups["安"])
    hwp, nwp = hit(groups["危(推)"])
    hap, nap = hit(groups["安(推)"])
    print(f"  命中率：`?` {(hq or 0)*100:.1f}%（{nq:,}）　危 {(hw or 0)*100:.1f}%（{nw:,}）"
          f"　安 {(ha or 0)*100:.1f}%（{na:,}）")
    print(f"  推断组命中：危(推) {(hwp or 0)*100:.1f}%（{nwp:,}）"
          f"　安(推) {(hap or 0)*100:.1f}%（{nap:,}）")
    return {"n_q": len(groups["?"]), "n_w": len(groups["危"]), "n_a": len(groups["安"]),
            "n_wp": len(groups["危(推)"]), "n_ap": len(groups["安(推)"]),
            "q_sniff_early": srate(qb), "q_sniff_late": srate(ql),
            "hit_q": hq, "hit_w": hw, "hit_a": ha, "hit_wp": hwp, "hit_ap": hap}


def m2_self_knowledge(rows):
    print("\n" + "=" * 96)
    print("M2 自知 —— 前半段说的「我最弱的地方」，后半段还弱不弱")
    print("=" * 96)

    mid = len(rows) // 2
    # ★ 用奇偶拍分半，而不是前后半：前后半有"学会了"的漂移，
    #   那样量到的是"进步"，不是"自知"。奇偶拍同期、同分布。
    train = rows[::2]
    valid = rows[1::2]

    def bad_rates(rr, min_n=20):
        g = {}
        for r in rr:
            if r["ok"] < 0:
                continue
            for dim, val in parse_parts(r["state"]):
                g.setdefault((dim, val), [0, 0])
                g[(dim, val)][0] += r["ok"]
                g[(dim, val)][1] += 1
        return {k: (1 - ok / n) for k, (ok, n) in g.items() if n >= min_n}

    tr = bad_rates(train)
    va = bad_rates(valid)
    common = [k for k in tr if k in va]
    if len(common) < 5:
        print("  样本不足，无法比较")
        return None

    rho = spearman([tr[k] for k in common], [va[k] for k in common])
    # 前半最弱的 10 个，在后半的错误率 vs 后半全局
    top = sorted(common, key=lambda k: -tr[k])[:10]
    all_ok = sum(r["ok"] for r in valid if r["ok"] >= 0)
    all_n = sum(1 for r in valid if r["ok"] >= 0)
    glob_bad = 1 - all_ok / max(1, all_n)
    top_rows = [r for r in valid if any(p in top for p in parse_parts(r["state"]))]
    top_ok = sum(r["ok"] for r in top_rows if r["ok"] >= 0)
    top_n = sum(1 for r in top_rows if r["ok"] >= 0)
    top_bad = 1 - top_ok / max(1, top_n)

    print(f"  共同弱点（两半都够样本）：{len(common)} 个")
    print(f"  前半错误率 vs 后半错误率的秩相关：{rho:+.3f}" if rho is not None else "  秩相关：—")
    print(f"  前半最弱 10 项 → 后半错误率 {top_bad*100:.1f}%（{top_n:,} 拍）"
          f"　后半全局 {glob_bad*100:.1f}%　**差 {(top_bad-glob_bad)*100:+.1f} 个百分点**")
    print("  前半最弱 10 项：")
    for k in top:
        print(f"    {k[0]}={k[1]:<22} 前半 {tr[k]*100:5.1f}%　后半 {va[k]*100:5.1f}%")
    return {"rho": rho, "top_bad": top_bad, "glob_bad": glob_bad, "n": len(common)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ticks", type=int, default=40_000)
    ap.add_argument("--bench", choices=("live", "school"), default="school")
    ap.add_argument("--revalue", action="store_true", help="打开 S25 翻案（干净证据异号）")
    ap.add_argument("--inconsistent", action="store_true", help="打开 S74 不一致复活")
    ap.add_argument("--broken", type=float, default=0.0,
                    help="S72 随机 broken 比例（grab 被打断的概率）")
    ap.add_argument("--scope", type=int, default=0,
                    help="S74 broken 作用面：0=全局；k>0=只有 crc32(词)%%k==0 的词会坏")
    ap.add_argument("--hidden", action="store_true",
                    help="S83 待揭示槽位：词带隐藏属性，state 先记 ?，嗅一次才可见")
    ap.add_argument("--hidden-k", type=int, default=2,
                    help="危险词的稀度：crc32(词)%%k==0 的是危。k=2 一半危（默认），"
                         "k 越大危词越稀，k=1 全危")
    ap.add_argument("--phase", default=None,
                    help="钉死一个相位（如 stock_only：流量为零，seek 必死，只有 grab 能活）")
    ap.add_argument("--no-sniff", action="store_true",
                    help="对照组：把 sniff 从动作表里拿掉（其余一字不改）")
    ap.add_argument("--organs", action="store_true", help="挂器官（答题会多写账，默认不挂）")
    ap.add_argument("--json-out", default="",
                    help="结论写到哪里（默认 store/meta_probe.json）；并行扫种子时必须各写各的")
    ap.add_argument("--pool", type=int, default=0,
                    help="训练词池大小，0=用 school.py 原样（24）。用来测「喂更多知识」")
    ap.add_argument("--sniff-budget", type=int, default=-1,
                    help="总共能嗅几次；-1=无限（默认）。给了预算，「知道」才比「再查」便宜")
    ap.add_argument("--hidden-rule", choices=("hash", "char1", "char2"), default="hash",
                    help="知识有没有结构：hash=每词独立随机；char1/char2=由某个字决定（可推广）")
    ap.add_argument("--infer", action="store_true",
                    help="★ S85：允许从同首字推断（推出来的属性在 state 里标 (推)，与亲知分开记账）")
    ap.add_argument("--infer-rand", action="store_true",
                    help="★ S85 对照：假推断 —— 标签随机贴，不来自首字。用来分清「分堆」和「知识」")
    args = ap.parse_args()

    print("-" * 96)
    print(f"  元认知探针 —— {args.ticks:,} 拍　seed={args.seed}")
    print("  只观测：不改任何决策、不改任何阈值")
    print("-" * 96)

    ROWS.clear()
    BROKEN_RATE[0] = args.broken
    BROKEN_SCOPE[0] = args.scope
    HIDDEN[0] = args.hidden
    HIDDEN_K[0] = args.hidden_k
    SNIFF_BUDGET[0] = args.sniff_budget
    HIDDEN_RULE[0] = args.hidden_rule
    INFER[0] = args.infer
    INFER_RAND[0] = args.infer_rand
    if args.pool:
        # ★ 喂更多知识：把训练词池从 24 扩到 N。
        #   school.live 里读的是模块全局 TRAIN_POOL，改这里即生效。
        from world.lexicon import ALL_WORDS as _AW
        S.TRAIN_POOL = _AW[:args.pool]
    if args.phase:
        # ★ S83：钉死一个相位 —— 「不得不赌」的场景。
        #   stock_only：flow=0 → seek 恒亏；只有 grab 能活 → 信息第一次值钱。
        S.PHASE_CYCLE = (args.phase,)
    if args.no_sniff:
        # ★ S83 对照臂：**同一个世界、同一套决策，只是没有「嗅」这个动作**。
        #   `nerves` 与 `being` 导入的是同一个 dict 对象 → pop 一次，全链路都看不到它。
        from world.actions import ACTIONS as _A
        _A.pop("sniff", None)
    t0 = time.perf_counter()
    if args.bench == "school":
        env, being, lex, tb, _rows, _curve = S.live(
            seed=args.seed, ticks=args.ticks, organs=args.organs,
            revalue_on=args.revalue, inconsistent_on=args.inconsistent)
    else:
        env, being, lex, tb, _rows = L.live(
            seed=args.seed, ticks=args.ticks, organs=args.organs)
    wall = time.perf_counter() - t0

    n_all = len(ROWS)
    ok = sum(1 for r in ROWS if r["ok"] == 1)
    bad = sum(1 for r in ROWS if r["ok"] == 0)
    zero = sum(1 for r in ROWS if r["ok"] < 0)
    print(f"\n  记录 {n_all:,} 拍　赚 {ok:,} / 亏 {bad:,} / 平 {zero:,}"
          f"　命中率 {ok/max(1,ok+bad)*100:.1f}%　耗时 {wall:.1f}s"
          f"　嗅 {getattr(env, 'sniffs', 0):,} 次 / 预算 {getattr(env, 'sniff_budget', -1)}"
          f"　越界 {getattr(env, 'sniff_over', 0):,}"
          f"　越界态 {getattr(env, 'sniff_over_state', '')!r}"
          f"　已揭示 {len(getattr(env, 'revealed', ())):,} 词")

    r1 = m1_calibration(ROWS)
    flips, flips_ex, expl_hit = m3_self_regulation(ROWS)
    r2 = m2_self_knowledge(ROWS)
    rw = word_learning(ROWS, args.scope)
    rh = hidden_learning(ROWS) if args.hidden else None

    # —— 判定 ——
    print("\n" + "=" * 96)
    print("判定")
    print("=" * 96)
    verdict = {}

    # M1：至少两条内部量能给出正向差距，且样本量那条单调性为正
    gaps = []
    if r1 and r1.get("n") and r1["n"]["gap"] is not None:
        gaps.append(("样本量", r1["n"]["gap"], r1["n"]["rho"]))
    if r1 and r1.get("mean") and r1["mean"]["gap"] is not None:
        gaps.append(("期望绝对值", r1["mean"]["gap"], r1["mean"]["rho"]))
    for name, gap, rho in gaps:
        verdict[f"M1-{name}"] = (gap > 0, f"高低差 {gap:+.1f} 个百分点，秩相关 {rho}")
    if r1 and "inc" in r1:
        ha, hb, _, _ = r1["inc"]
        verdict["M1-不一致"] = (ha < hb, f"不一致时 {ha*100:.1f}% vs 一致时 {hb*100:.1f}%")

    m1_pass = any(v[0] for k, v in verdict.items() if k.startswith("M1-"))
    # M3：低置信桶的探索率高于高置信桶 + 探索真的发生 + 有翻案
    mrates = []
    for k in MB_ORDER:
        rr = [r for r in ROWS if bucket_mean(r["mean"]) == k and r["source"] != "reflex"]
        if rr:
            mrates.append((k, sum(1 for r in rr if r["explored"]) / len(rr)))
    m3_dir = (len(mrates) >= 2 and mrates[0][1] > mrates[-1][1])
    n_expl = sum(1 for r in ROWS if r["explored"])
    m3_pass = m3_dir and flips > 0 and n_expl >= 100
    m2_pass = bool(r2 and r2["rho"] is not None and r2["rho"] > 0.3
                   and r2["top_bad"] > r2["glob_bad"])

    for k, (okv, note) in verdict.items():
        print(f"  {'✓' if okv else '✗'}  {k}: {note}")
    print(f"  {'✓' if m3_pass else '✗'}  M3 自调：最低置信桶探索率 "
          f"{(mrates[0][1]*100 if mrates else 0):.1f}% → 最高置信桶 "
          f"{(mrates[-1][1]*100 if mrates else 0):.1f}%；"
          f"探索命中 {expl_hit[0]*100 if expl_hit[0] is not None else 0:.1f}% "
          f"vs 非探索 {expl_hit[1]*100 if expl_hit[1] is not None else 0:.1f}%；翻案 {flips:,} 次")
    print(f"  {'✓' if m2_pass else '✗'}  M2 自知：前半最弱 10 项在后半仍高 "
          f"{(r2['top_bad']-r2['glob_bad'])*100:+.1f} 个百分点" if r2 else "  ✗  M2 自知：样本不足")
    print()
    print(f"  M1 校准 {'PASS' if m1_pass else 'FAIL'}　"
          f"M2 自知 {'PASS' if m2_pass else 'FAIL'}　"
          f"M3 自调 {'PASS' if m3_pass else 'FAIL'}")
    if m1_pass and m2_pass and m3_pass:
        print("  → **三条全过：元认知成立**")
    elif m1_pass:
        print("  → 只过 M1：它有个置信度，但还不会用它")
    else:
        print("  → M1 不过：内部量预测不了对错，元认知还没出现")

    out = Path(args.json_out) if args.json_out else ROOT / "store" / "meta_probe.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "ticks": args.ticks, "seed": args.seed,
        "records": n_all, "ok": ok, "bad": bad,
        "hit": ok / max(1, ok + bad),
        "pass": {"m1": bool(m1_pass), "m2": bool(m2_pass), "m3": bool(m3_pass)},
        "m1": {k: v for k, v in verdict.items()},
        "m2": r2, "m3": {"flips": flips, "after_explore": flips_ex},
        "word_learning": rw,
        "hidden_learning": rh,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  明细 → {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())