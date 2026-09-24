# -*- coding: utf-8 -*-
"""个体指纹与距离 —— 让「个体化距离」第一次能被量出来。（§15.3 / §26 实验）

═══════════════════════════════════════════════════════════════════
  一条一直没接线的指标
═══════════════════════════════════════════════════════════════════

观测仪里躺着一条 `individuation`（个体化距离），从 §15 起就是 `wired=False`，
规格自己给它写的理由是：

    「同 replay_free：需要双实例 + 长跑。这是**最便宜也最有说服力**的一条
     证据（跑两个实例就行），但前提是实例能活过很多个驱力周期。」

本模块补上前半截（指纹 + 距离），长跑驱动 `run_grow.py` 补上后半截（双实例）。

⚠️ **不接进实时观测仪、只做实验级度量** —— 观仪是单实例的，硬画一条
   "个体化距离"只会得到一条恒 0 的假线，那是铁律 ② 明令禁止的。
   它只在"跑两个实例再比对"的场合有意义，所以它属于实验台，不属于仪表盘。

═══════════════════════════════════════════════════════════════════
  指纹取什么：只取**判断**那几层
═══════════════════════════════════════════════════════════════════

不取整个身体。情景记忆、驱力、心情都会随时间自然漂移 —— 把它们算进来，
"两个个体有多不一样"就退化成"它们活了多久"了。

取这八格，因为它们**只由经历决定**：

    road    走过的路（§21 通路账）          走过就走过了
    veto    拉黑的路（§25.3 复盘否决）       撞够两次零通过才有
    judge   记过战绩的来源（§22 判断账）     案子结了才记
    bucket  自己长出来的细桶（§25.2）        反复撞同一堵墙才长
    fact    事实卡（§25.1）                 有人点过头才有
    lesson  经验卡（§25.3）                 回头想过才有
    miss    撞过的墙（最生的经历）           撞了就记
    wait    悬着的待核实（§18）             说不准的事

「复制账本」这件事，动到的就是这八格全部。所以它对这个度量是**正中靶心**的。

═══════════════════════════════════════════════════════════════════
  距离 = 逐格 Jaccard，再平均
═══════════════════════════════════════════════════════════════════

⚠️ 两格都空时**不计入**平均（`parts[k] = None`）——

    不然会出现这种荒唐读数：两个个体都还没有过否决，于是"否决那一格
    完全一样"，把总距离**拉小**。空对空不是"相同经历"，是"这一格
    还没有过经历"。宁可少比一格，也不要一个好看的假数。
"""
from __future__ import annotations

SLICES = ("road", "veto", "judge", "bucket", "fact", "lesson", "miss", "wait")

SLICE_CN = {
    "road": "走过的路（通路账 §21）",
    "veto": "拉黑的路（复盘否决 §25.3）",
    "judge": "记过战绩的来源（判断账 §22）",
    "bucket": "自己长出来的细桶（§25.2）",
    "fact": "事实卡（知识 §25.1）",
    "lesson": "经验卡（复盘的话 §25.3）",
    "miss": "撞过的墙（最生的经历 §25.3）",
    "wait": "悬着的待核实（§18）",
}


def _attr(obj, name, default=None):
    return getattr(obj, name, default) if obj is not None else default


def fingerprint(life) -> dict[str, set[str]]:
    """把一个个体身上**只由经历决定**的那些东西取成指纹（八格）。"""
    fp: dict[str, set[str]] = {k: set() for k in SLICES}

    rl = _attr(life, "routes")
    if rl is not None:
        fp["road"] = {f"{s}|{n}" for (s, n) in (_attr(rl, "routes", {}) or {})}
        fp["veto"] = {f"{s}|{n}" for (s, n) in (_attr(rl, "vetoes", set()) or set())}

    jd = _attr(life, "judge")
    if jd is not None:
        fp["judge"] = {f"{s}|{src}" for (s, src) in (_attr(jd, "exp", {}) or {})}

    try:                                   # 自长桶是**模块级**的（全系统共用一张表）
        from mind import classify
        for name, info in classify._GROWN.items():
            kws = info.get("kws") or [info.get("kw", "")]
            fp["bucket"].add(f"{name}|{'/'.join(k for k in kws if k)}")
    except Exception:
        pass

    fl = _attr(life, "facts")
    if fl is not None:
        fp["fact"] = {f"{c.key}|{c.source}"
                      for c in (_attr(fl, "cards", {}) or {}).values()}

    ll = _attr(life, "lessons")
    if ll is not None:
        fp["lesson"] = set(_attr(ll, "cards", []) or [])
        fp["miss"] = {f"{s}|{q}"
                      for s, qs in (_attr(ll, "misses", {}) or {}).items()
                      for q in qs}

    pl = _attr(life, "pending")
    if pl is not None:
        fp["wait"] = {f"{c.origin}|{c.sig}"
                      for c in (_attr(pl, "cands", {}) or {}).values()}

    return fp


def counts(fp: dict) -> dict[str, int]:
    return {k: len(fp.get(k) or ()) for k in SLICES}


def distance(a: dict, b: dict) -> dict:
    """两个个体的距离。逐格 Jaccard 距离，再对**有内容**的格取平均。

    返回：
        total   总距离（0 = 八格全部逐字相同；1 = 没有一格有交集）
        slices  真正参与平均的格数（两边都空的不算）
        parts   逐格距离（None = 这一格两边都空，没比）
        shared  八格里的交集总量（"有多少经历是共有的"）
    """
    parts: dict[str, float | None] = {}
    tot = 0.0
    used = 0
    shared = 0
    for k in SLICES:
        A = set(a.get(k) or ())
        B = set(b.get(k) or ())
        if not A and not B:
            parts[k] = None
            continue
        u = len(A | B)
        inter = len(A & B)
        shared += inter
        d = 0.0 if u == 0 else 1.0 - inter / u
        parts[k] = round(d, 4)
        tot += d
        used += 1
    return {"total": round(tot / used, 4) if used else 0.0,
            "slices": used, "shared": shared,
            "parts": {k: parts[k] for k in SLICES}}


def explain(dist: dict) -> str:
    """把距离翻成人话 —— 报告里要用，也防止读数被误读。"""
    t = dist["total"]
    if dist["slices"] == 0:
        return "两边都还没有任何判断层的经历 —— 无从比较（不是『完全一样』）"
    if t == 0.0:
        return f"{dist['slices']} 格有内容，**每一格都逐字相同** → 距离 0（同一个人）"
    if t < 0.3:
        return f"{dist['slices']} 格有内容，绝大部分相同（距离 {t}）"
    if t < 0.7:
        return f"{dist['slices']} 格有内容，一半左右不同（距离 {t}）"
    return f"{dist['slices']} 格有内容，几乎没有交集（距离 {t}）"


# ═══════════════════ 孤儿理由 —— 「理由必须与事实逐字对得上」的反面 ═══════════════════
#
# 这是本模块最锋利的一把尺。项目反复守着一条不变量：
#
#     **账本里的每一条理由，都必须对应一次真的发生过的经历。**
#
# （§21「别拿 bias() 反推来路」、§23「来源不许合并」、§25.7「撞墙数不许
#   去抖」—— 三条修的都是同一件事：让账本说的话和事实一致。）
#
# 复制账本干的正是**把这条不变量撞破**：它一次性塞进来一批"结论"，
# 而那个个体从来没有过对应的经历。于是账本会替它说出几句它没资格说的话：
#
#     ① 孤儿否决   「这一类你别走 X 了」—— 可它从来没走过 X
#     ② 孤儿细桶   「X 是一类」        —— 可它从来没在 X 上撞过
#     ③ 孤儿战绩   「这一类上 Y 靠不住」 —— 可 Y 从来没被它问过
#     ④ 孤儿经验卡 一句话摆在那儿，但它没想过
#
# ⚠️ 判据是**出生时就带着**，不是"问过没有" —— 这一点踩过：
#
#     第一版用"这个话题词有没有在它问过的话里出现过"来判孤儿桶。
#     结果复制臂一条都判不出来 —— 因为 B 出生后**确实又听到了同样的问题**。
#     可它听到的是**别人给它分好类的问题**：那些问题一进门就被复制来的桶
#     接走了，它再也没机会自己长出这个桶。
#
#     "听过"不等于"经历过"。**能证明它自己挣过的，只有"出生时没有"** ——
#     所以判据是拿它**出生那一刻**的账本指纹做对照。
#     （这也顺带覆盖了"唤醒"：睡一觉装回旧账本，继承的同样是别人替它攒的理由。）

def orphan_reasons(life, buckets: dict | None = None,
                   adopted_fp: dict | None = None) -> dict[str, list[str]]:
    """账本里那些**对应的事实不在它自己的经历里**的条目。

    两类来源，分开列：

        结构性  账本**自相矛盾**：拉黑了一条它从没走过的路
                （这条不需要任何外部信息就能判，是所有臂都能查的）
        继承性  这条理由在它**出生时就带着了** —— 它没撞过、没想过、没问过
    """
    got = lambda k: set((adopted_fp or {}).get(k) or ())          # noqa: E731
    out: dict[str, list[str]] = {"veto": [], "bucket": [], "record": [],
                                 "lesson": []}

    rl = _attr(life, "routes")
    if rl is not None:
        roads = set((_attr(rl, "routes", {}) or {}))
        for entry in (_attr(rl, "vetoes", set()) or set()):
            try:
                sig, tool = entry
            except Exception:
                continue
            key = f"{sig}|{tool}"
            if (sig, tool) not in roads:
                out["veto"].append(f"{sig}→{tool}（它从没走过这条路）")
            elif key in got("veto"):
                out["veto"].append(f"{sig}→{tool}（出生就带着的否决）")

    for name, info in (buckets or {}).items():
        kws = [k for k in (info.get("kws") or [info.get("kw", "")]) if k]
        key = f"{name}|{'/'.join(kws)}"
        if key in got("bucket") or any(k.startswith(f"{name}|") for k in got("bucket")):
            out["bucket"].append(f"{name}（出生就带着的桶，它没撞过）")

    jd = _attr(life, "judge")
    tb = _attr(life, "toolbox")
    if jd is not None and tb is not None:
        for (sig, src) in (_attr(jd, "exp", {}) or {}):
            t = tb.get(src) if hasattr(tb, "get") else None
            if t is not None and getattr(t, "calls", 0) == 0:
                out["record"].append(f"{sig}|{src}（它从没问过 {src}）")

    ll = _attr(life, "lessons")
    if ll is not None:
        for card in (_attr(ll, "cards", []) or []):
            if card in got("lesson"):
                out["lesson"].append(f"{str(card)[:44]}…（出生就带着的经验卡）")

    return out


def orphan_total(orphans: dict) -> int:
    return sum(len(v) for v in orphans.values())
