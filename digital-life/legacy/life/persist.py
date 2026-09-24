"""睡觉与唤醒 —— 「长期活着」的工程形态。（公理 4 / 铁律 ② / §5）

一句话：**身体可以整组换掉，账本不行。**

公理 4 说记忆是唯一连续性载体。那么「它活得比一次进程长」就不该靠
进程不死，而该靠：睡（账本落盘）→ 身体消失 → 醒（账本装回新身体）。
器官纪元在醒来时自然重开，§17 的「有了新本事就重开旧账」自动生效。

存什么 / 不存什么（分级，对齐「该忘的忘」）：

存（身份与学到的）：
    情景记忆        EpisodicMemory.items
    语义记忆        SemanticMemory.facts
    自评表          EfficacyLedger.records（+ 三个性格计数）
    通路账          RouteLedger.routes（学到的路 = 肌肉）
    判断经验        Judge.exp
    待核实账        PendingLedger.cands（醒来接着核）
    目标表          GoalStore.goals + born（惦记的事不因关机消失）
    反射原型/权重   ReflexArc.protos / W（程序记忆）
    事实卡          FactLedger.cards（§25.1 学过的知识 —— 睡一觉忘掉
                    学过的东西，等于白学）
    撞墙台账/经验卡 LessonLedger.misses / cards（§25.3 复盘的原料与产出）
    自长的细桶      classify._GROWN（§25.2 桶是骨头，骨头随人走）
    复盘否决        RouteLedger.vetoes（否决的是路，路也随人走）

    （以上四样在场才存 —— 老身体没装这些器官就跳过，不报错。）

    不存（一时状态，像人睡醒不带昨天的情绪）：
        驱力 / 情感场 / 工作记忆（在场念头）/ 观测仪 / 纯观测计数器

梦（sleep 里的固化）：`replay()` 挑 |效价|×活力 最大的经历重燃活力 ——
半衰期 ~10 秒的情景记忆靠这个把「重要的」续到下一次清醒。
遗忘继续存在（特征不是 bug），但重要的有一条通往长久的路。

落盘形态（铁律 ②「只追加、禁回滚」）：每次睡觉写一个**新**快照文件，
不改旧档；唤醒永远取最新。保留最近 KEEP=5 份，老档过期——这不是回滚，
是 attic 的容量管理。
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import asdict

from layers.l1_reflex import Prototype
from layers.l2_memory import EpisodicMemory, SemanticMemory
from life.goals import Goal
from mind import classify as _classify
from mind.efficacy import EfficacyLedger, Record
from mind.judge import Judge
from mind.pending import Candidate, PendingLedger
from mind.routes import Route

SEP = "\x1f"          # 复合键分隔符：单元分隔符，正常文本里不会出现
KEEP = 5              # 留最近 5 份快照
SNAP_VERSION = 1


# ═══════════════════ 账本 → JSON ═══════════════════

def _dump(life) -> dict:
    snap = {
        "version": SNAP_VERSION,
        "saved_at": time.time(),
        "life_t": getattr(life, "t", 0.0),
        # ---- 记忆 ----
        "episodic": life.memory.items,
        "semantic": life.semantic.facts,
        # ---- 学到的 ----
        "efficacy": {
            "records": {sig: {"tries": r.tries, "wins": r.wins}
                        for sig, r in life.efficacy.records.items()},
            "asked_help": life.efficacy.asked_help,
            "solo_wins": life.efficacy.solo_wins,
            "self_admitted": life.efficacy.self_admitted,
        },
        "routes": [{"sig": r.sig, "tool": r.tool, "tries": r.tries,
                    "wins": r.wins} for r in life.routes.routes.values()],
        "judge": [[sig, src, ok, bad]
                  for (sig, src), (ok, bad) in life.judge.exp.items()],
        "pending": {cid: {**asdict(c), "topics": sorted(c.topics)}
                    for cid, c in life.pending.cands.items()},
        "goals": {"next_n": life.goals._n,
                  "born": life.goals.born,
                  "goals": {gid: asdict(g)
                            for gid, g in life.goals.goals.items()}},
        "reflex": {"protos": [asdict(p) for p in life.reflex.protos],
                   "W": {k + SEP + v: w for (k, v), w in life.reflex.W.items()},
                   "next_n": life.reflex._n},
    }
    # ---- §25 自主学习（在场才存）----
    facts = getattr(life, "facts", None)
    if facts is not None:
        snap["facts"] = facts.to_json()
        snap["facts_obs"] = {"learned": facts.learned, "uses": facts.uses,
                             "blocked": facts.blocked}
    lessons = getattr(life, "lessons", None)
    if lessons is not None:
        snap["lessons"] = {"misses": dict(lessons.misses),
                           "cards": list(lessons.cards),
                           "reflections": lessons.reflections,
                           "vetoes": lessons.vetoes,
                           "grown": lessons.grown,
                           "miss_count": lessons.miss_count}
    if _classify._GROWN:
        snap["grown_buckets"] = {name: dict(info)
                                 for name, info in _classify._GROWN.items()}
    vetoes = getattr(getattr(life, "routes", None), "vetoes", None)
    if vetoes:
        snap["route_vetoes"] = [[s, t] for s, t in vetoes]
    return snap


def _restore(life, snap: dict) -> None:
    # ---- 记忆 ----
    life.memory.items = [dict(it) for it in snap.get("episodic", [])]
    life.semantic.facts = dict(snap.get("semantic", {}))
    # ---- 学到的 ----
    eff = snap.get("efficacy", {})
    life.efficacy.records = {sig: Record(sig=sig, **d)
                             for sig, d in eff.get("records", {}).items()}
    life.efficacy.asked_help = eff.get("asked_help", 0)
    life.efficacy.solo_wins = eff.get("solo_wins", 0)
    life.efficacy.self_admitted = eff.get("self_admitted", 0)
    life.routes.routes = {(r["sig"], r["tool"]): Route(**r)
                          for r in snap.get("routes", [])}
    life.judge.exp = {(sig, src): [ok, bad]
                      for sig, src, ok, bad in snap.get("judge", [])}
    life.pending.cands = {}
    for cid, d in snap.get("pending", {}).items():
        d = dict(d)
        d["topics"] = frozenset(d.get("topics", []))
        life.pending.cands[cid] = Candidate(**d)
    g = snap.get("goals", {})
    life.goals._n = g.get("next_n", 0)
    life.goals.born = dict(g.get("born", {}))
    life.goals.goals = {gid: Goal(**d) for gid, d in g.get("goals", {}).items()}
    rf = snap.get("reflex", {})
    life.reflex.protos = [Prototype(**p) for p in rf.get("protos", [])]
    life.reflex.W = {tuple(k.split(SEP, 1)): w
                     for k, w in rf.get("W", {}).items()}
    life.reflex._n = rf.get("next_n", 0)
    # ---- §25 自主学习（在场才装回）----
    if "facts" in snap and getattr(life, "facts", None) is not None:
        from mind.facts import FactCard
        life.facts.cards = {d["key"]: FactCard(**d) for d in snap["facts"]}
        fo = snap.get("facts_obs", {})
        life.facts.learned = fo.get("learned", 0)
        life.facts.uses = fo.get("uses", 0)
        life.facts.blocked = fo.get("blocked", 0)
    if "lessons" in snap and getattr(life, "lessons", None) is not None:
        ls = snap["lessons"]
        life.lessons.misses = {k: list(v) for k, v in ls.get("misses", {}).items()}
        life.lessons.cards = list(ls.get("cards", []))
        life.lessons.reflections = ls.get("reflections", 0)
        life.lessons.vetoes = ls.get("vetoes", 0)
        life.lessons.grown = ls.get("grown", 0)
        life.lessons.miss_count = ls.get("miss_count", 0)
    if "grown_buckets" in snap:
        for name, info in snap["grown_buckets"].items():
            # §26：桶可能有多条命中词（`kws`）；旧存档没有这个字段 → 退回单主词
            _classify.grow(name, info.get("kw", ""), info.get("parent", ""),
                           kws=info.get("kws"))
    if "route_vetoes" in snap and getattr(life, "routes", None) is not None:
        life.routes.vetoes = {(s, t) for s, t in snap["route_vetoes"]}


# ═══════════════════ 睡 / 醒 ═══════════════════

def dream(life, k: int = 8, boost: float = 0.8) -> list[dict]:
    """睡梦回放：重要的经历重燃活力（半衰期 ~10s 的解药）。

    `replay()` 早就画好了蓝图 —— |效价|×活力 最大的多回放。
    这里补上没人走的那一步：回放到的，活力重燃。
    返回梦到的经历（给 demo / 观测用）。
    """
    seen = life.memory.replay(k=k)
    for it in seen:
        it["vitality"] = min(2.0, it["vitality"] + boost)
        it["dreams"] = it.get("dreams", 0) + 1
    return seen


def sleep(life, save_dir: str, k: int = 8) -> dict:
    """睡觉 = 梦（固化）+ 存档。返回报告。

    ⚠️ 每次睡觉写**新**文件（只追加）；唤醒永远取最新；
       超过 KEEP 份清最老的 —— 容量管理，不是回滚。
    """
    os.makedirs(save_dir, exist_ok=True)
    dreamed = dream(life, k=k)
    snap = _dump(life)
    name = f"sleep_{int(snap['saved_at'])}.json"
    path = os.path.join(save_dir, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False)
    # attic：只留最近 KEEP 份
    olds = sorted(f for f in os.listdir(save_dir) if f.startswith("sleep_"))
    for old in olds[:-KEEP]:
        try:
            os.remove(os.path.join(save_dir, old))
        except OSError:
            pass
    return {"file": path, "bytes": os.path.getsize(path),
            "dreamed": len(dreamed), "episodes": len(life.memory.items)}


def wake(life, save_dir: str):
    """唤醒：装回最近一份快照。没有就返回 None（第一次睁眼）。"""
    if not os.path.isdir(save_dir):
        return None
    files = sorted(f for f in os.listdir(save_dir) if f.startswith("sleep_"))
    if not files:
        return None
    path = os.path.join(save_dir, files[-1])
    with open(path, encoding="utf-8") as f:
        snap = json.load(f)
    _restore(life, snap)
    return {"file": path, "saved_at": snap.get("saved_at", 0),
            "life_t": snap.get("life_t", 0.0)}
