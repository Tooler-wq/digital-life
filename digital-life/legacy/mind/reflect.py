"""自主复盘反思 —— 空闲时回头看自己是怎么撞墙的。（规格 §25.3，经验卡）

═══════════════════════════════════════════════════════════════════
  §21 学的是"当场记账"，这一章学的是"回头想"
═══════════════════════════════════════════════════════════════════

§21 的通路账本是**事中**的：每次用器官，通没通当场记一笔。
它有一个天然盲区 —— **账上有数，没人看**：

    「纪年事件」走 web 连败 3 次 —— 三条记录静静地躺在账本里，
    权重慢慢掉，可下次 candidates() 还是会把它排进候选，
    还是会先撞一次再退。**记账不等于复盘。**

活物会在闲下来的时候回头想：我最近老在哪儿摔倒？
摔倒的地方有没有共同点？下次怎么办？

本模块就是那个"回头想"。它做三件事，产出**经验卡**：

    ① 否决    某类问题走某条路连试零通 → 复盘后拉黑这条路
              （⚠️ 只改排序不改信任 —— reliability 一分不动，
               §21/§22 那条铁律在这里原样生效）
    ② 长桶    同一个粗桶反复撞墙、撞墙的问题共享一个实词 → 长出新细桶
              （⚠️ 分类函数照旧只看题面 —— 长桶的决定**看**了结果，
               但长出来的分类器查的还是词，够不着任何结果。
               §25.7：长出来的桶是**叶子**，父只能是固定粗桶 ——
               禁自我级联，共同词也不许跨词边界。）
    ③ 记卡    把上面两件事写成一句人读得懂的经验卡 —— 复盘必须有产出，
              不能只是"想了想"

触发时机：**空闲时**（run_live 的 idle 分支隔一阵调一次 `reflect()`）。
它不该在有人提问时跑 —— 复盘是安静时的活动。
"""
from __future__ import annotations

# 长桶判据：同一个桶下攒够这么多次撞墙，才值得回头找共同词。
# 太小（1~2 次）会把偶见的长成桶 —— 桶是骨头，长错了要靠遗忘才能拆。
GROW_MIN = 3
# 否决判据：一条路连试这么多次、一次没通过，才算"这条路真的不行"。
# 1 次失败不否决 —— 手气差不是路的错（§23 待定问题里"一次就关门"的反例）。
VETO_AFTER = 2
MAX_MISSES = 60        # 每个桶记最近这么多个撞墙问题（复盘不是无限回放）


def _grams(q: str) -> set[str]:
    """一句话的候选词（2~4 字 gram，**不跨词边界**）。

    ⚠️ 两个坑，缺一个就会长出难看的桶名，缺两个就会长错桶：

    ① 只取 2-gram，「马拉松」会被拆成「马拉」「拉松」——
       长桶名就变成「拉松类问题」。所以取 2~4 字、**挑最长共同词**。

    ② 剥模板字必须**换成边界**，不能直接删。直接删会把被剥掉的字
       两侧粘起来：「马拉松为什么叫马拉松」→ 删「为什么」→
       「马拉松叫马拉松」→ 凭空多出 4-gram「松叫马拉」。
       一小时裸身长跑就是这么长出「松叫马拉类问题」的（§25.7）。
       换成分隔符后，gram 只在词内生成，跨不过去。

    两条合起来，「马拉松」整个能被认出来，而「松叫马拉」不可能存在。
    """
    import re as _re
    from mind.pending import _TEMPLATE

    t = str(q or "")
    t = _re.sub(r"[\s，。、,.!！?？;；:：\"'「」『』（）()\[\]【】0-9a-zA-Z]+",
                " ", t)
    # 模板字 → 分隔符（不是删除）—— 见坑 ②
    t = "".join(" " if ch in _TEMPLATE else ch for ch in t)
    out: set[str] = set()
    for tok in t.split():
        for n in (2, 3, 4):
            for i in range(len(tok) - n + 1):
                out.add(tok[i:i + n])
    return out


def _shared_word(queries: list[str]) -> str:
    """一串撞墙的问题里，有没有**一簇**问题共享一个实词。

    ⚠️ 这里返回的是"**最大那一簇**的共同词"，不是"所有问题的共同词" ——
    这是 §26 长跑踩出来的第二个坑，而且它一开始是**错的方向**：

        原写法求**所有**问法的 gram 交集（`set.intersection(*per)`）。
        一个粗桶里混着好几个话题时（马拉松 + 鲸鱼 + 光合作用），
        交集恒为空 → 复盘一辈子长不出桶。
        一开始没看出来，是因为**重复的问句**把列表灌满了同一话题，
        交偶尔非空 —— 靠 bug 撑着。

        §25.2 原话是"撞墙的问题**共享一个实词**"，主语是**那一簇**问题，
        不是"全体"。所以判据应该是"覆盖了多少个问法"，而不是"是不是全都有"。

    排序 `(覆盖问法数, 词长)`：覆盖广 = 这确实是个类别的边；
    同覆盖挑最长 = 更具体。两个都够不着 GROW_MIN 就返回空串（不长桶）。
    """
    from mind.pending import _COMMON

    uniq = list(dict.fromkeys(str(q or "") for q in queries))
    if len(uniq) < GROW_MIN:
        return ""
    cnt: dict[str, int] = {}
    for q in uniq:
        for w in _grams(q) - _COMMON:
            cnt[w] = cnt.get(w, 0) + 1
    ok = [w for w, c in cnt.items() if c >= GROW_MIN]
    if not ok:
        return ""
    return max(ok, key=lambda w: (cnt[w], len(w)))


def _covered(queries: list[str], kw: str) -> tuple[list[str], list[str]]:
    """按共同词把这批撞墙问题分成 (被它覆盖的, 剩下的)。

    ⚠️ 用 `_grams` 判命中，不是 `kw in q` —— 共同词是**剥掉模板字之后**
    取的，直接拿它在原文里找会漏（「马拉松 怎么 练」这类带空格的写法）。
    """
    hit, rest = [], []
    for q in queries:
        (hit if kw in _grams(q) else rest).append(q)
    return hit, rest


class LessonLedger:
    """经验卡账本 —— 复盘的唯一入口，也是唯一产出。

    `attached` 是拔掉开关：拔掉后 note_miss 照记（撞墙是事实），
    但 `reflect()` 不再产出任何东西 —— 它不再"回头想"。
    （对照实验：同一段经历，拔掉复盘，行为退化但不死。）
    """

    def __init__(self, attached: bool = True):
        self.attached = attached
        # 撞墙台账：sig → 最近的问题原文（给复盘找共同词用）
        self.misses: dict[str, list[str]] = {}
        # 经验卡（人读的句子）。复盘的产出必须能被读出来 ——
        # 不能只是内部计数器变了，那和"想了想但什么都没想出来"没法区分。
        self.cards: list[str] = []
        # ---- 观测 ----
        self.miss_count = 0     # 撞墙总数（记账口径，去重前）
        self.reflections = 0    # ★ 回头想过几次
        self.vetoes = 0         # ★ 否决的路数
        self.grown = 0          # ★ 长出来的细桶数

    # ---------------- 拔掉开关（§15.2） ----------------
    def detach(self) -> None:
        self.attached = False

    def attach(self) -> None:
        self.attached = True

    # ---------------- 记撞墙 ----------------
    def note_miss(self, sig: str, query: str) -> None:
        """一次撞墙（弃答 / 问人 / 工具全败）。照记 —— 哪怕复盘被拔了。

        ⚠️ 它只记**题面**，不记结果到分类上 —— 结果记在 RouteLedger
        和 efficacy 那两本现成的账里，这里不复制第二份（§23 的教训：
        同一份证据摆在两个地方，迟早被算两遍）。
        """
        if not sig:
            return
        self.miss_count += 1
        lst = self.misses.setdefault(sig, [])
        q = str(query or "")
        # ⚠️ §26：同一个**问法**只留一条。它不是"又撞了一次"，
        #    是同一堵墙又撞了一次 —— 记账要，但复盘不能把它当成
        #    "这一类的多个样本"（那会让共同词退化成碎片，见 _shared_word）。
        if q in lst:
            lst.remove(q)
        lst.append(q)
        if len(lst) > MAX_MISSES:
            del lst[0]

    # ---------------- 复盘（空闲时调） ----------------
    def reflect(self, routes=None, now: float = 0.0) -> list[str]:
        """回头想一次。返回这次写下的经验卡（也是本次的"想了什么"）。

        ⚠️ 只许在空闲时调：复盘要读全本撞墙台账 + 全本通路账，
        是这批模块里最重的一次扫描 —— 被提问时跑它会挡住应答。
        """
        if not self.attached:
            return []
        self.reflections += 1
        out: list[str] = []

        # ---- ① 否决全败的路（只改排序，不改信任）----
        if routes is not None:
            for (sig, tool), r in list(routes.routes.items()):
                if r.tries < VETO_AFTER or r.wins > 0:
                    continue
                if routes.vetoed(sig, tool):
                    continue
                routes.veto(sig, tool)
                self.vetoes += 1
                card = (f"「{sig}」走 {tool} 连试 {r.tries} 次零通过 → "
                        f"复盘否决：同类问题把它排到最后"
                        f"（可靠度账一分没动 —— 否决不等于它坏了）")
                self.cards.append(card)
                out.append(card)

        # ---- ② 同类反复撞墙 → 长细桶 ----
        from mind import classify
        for sig in sorted(self.misses):
            # ⚠️ §25.7：长出来的桶是**叶子**，它不再分裂。
            #    曾放行"长桶再当父"，结果自我级联成 12 个碎桶 + 撞墙 3335 次。
            #    这里先跳过，别让复盘每轮都白试一次（grow() 里还有第二道闸）。
            if classify.is_grown(sig):
                continue
            qs = self.misses.get(sig)
            if not qs or len(qs) < GROW_MIN:
                continue
            kw = _shared_word(qs)
            if not kw:
                continue
            name = f"{kw}类问题"
            if not classify.grow(name, kw, sig):
                continue                     # 已经有了 / 名字撞了 → 不重复长
            self.grown += 1
            hit, rest = _covered(qs, kw)
            card = (f"「{sig}」里 {len(hit)} 个问法都撞（台账共 {len(qs)} 个），"
                    f"共享实词「{kw}」→ 长出新细桶「{name}」"
                    f"（分类函数照旧只看题面，偷看结果的次数仍然恒为 "
                    f"{classify.peeks()}）")
            self.cards.append(card)
            out.append(card)
            # ⚠️ §26：只清**被这个词覆盖的**问法，剩下的属于别的簇，留着。
            #    原来是无条件 `del self.misses[sig]` —— 一个桶里混着好几个
            #    话题时，长第一个桶会把其他簇的台账一起丢掉，再也长不出来。
            if rest:
                self.misses[sig] = rest
            else:
                self.misses.pop(sig, None)

        return out

    # ---------------- 观测 ----------------
    def stats(self) -> dict:
        return {
            "learn_misses": self.miss_count,      # 撞墙总数
            "learn_pending": sum(len(v) for v in self.misses.values()),
            "learn_reflections": self.reflections,  # ★ 复盘次数
            "learn_lessons": len(self.cards),       # ★ 经验卡张数
            "learn_vetoes": self.vetoes,            # ★ 否决的路数
            "learn_grown": self.grown,              # ★ 长出的细桶数
        }

    def dump(self) -> list[str]:
        return list(self.cards)
