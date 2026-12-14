# -*- coding: utf-8 -*-
"""真实世界最小内核：世界 / 账本 / 决策 / 个体。

推断单位可调：key_len=1 用首字，2 用前两字。
"""
from __future__ import annotations

import random
from collections import Counter, defaultdict

CLASSES = ("食", "兽", "植", "具", "兵", "病", "地")
ACTIONS = ("eat", "use", "flee", "ignore")

GAIN = {
    "eat":    {"食": 3, "植": 2, "兽": -5, "具": -3, "兵": -4, "病": -5, "地": -3},
    "use":    {"食": 0, "植": 0, "兽": -2, "具": 3, "兵": 1, "病": 0, "地": 0},
    "flee":   {"食": 0, "植": 0, "兽": 2, "具": 0, "兵": 1, "病": 2, "地": 0},
    "ignore": {c: 0 for c in CLASSES},
}
COST = 1.0


def optimals(cls: str) -> tuple[str, ...]:
    bv = max(GAIN[a][cls] - COST for a in ACTIONS)
    return tuple(a for a in ACTIONS if GAIN[a][cls] - COST == bv)


class Ledger:
    __slots__ = ("_live",)

    def __init__(self) -> None:
        self._live: dict[tuple[str, str], list] = {}

    def record(self, state: str, action: str, gain: float) -> None:
        k = (state, action)
        st = self._live.get(k)
        if st is None:
            st = [0, 0, 0, 0.0]
            self._live[k] = st
        st[0] += 1
        if gain > 0:
            st[1] += 1
        elif gain < 0:
            st[2] += 1
        st[3] += gain

    def view(self, state: str, action: str):
        st = self._live.get((state, action))
        if st is None or st[0] == 0:
            return None
        return st[3] / st[0], st[0]

    def __len__(self) -> int:
        return len(self._live)

    def export(self) -> dict:
        return {f"{s}\x00{a}": list(st) for (s, a), st in self._live.items()}

    def merge_from(self, rows: dict) -> int:
        got = 0
        for k, st in rows.items():
            s, a = k.split("\x00", 1)
            cur = self._live.get((s, a))
            if cur is None:
                self._live[(s, a)] = list(st)
            else:
                for i in range(4):
                    cur[i] += st[i]
            got += 1
        return got


BASE = 0.6


def choose(state: str, ledger: Ledger, rng=None, actions=ACTIONS):
    ws, picks = [], []
    for a in actions:
        v = ledger.view(state, a)
        if v is None:
            w = BASE
        else:
            mean, _n = v
            if mean < 0:
                continue
            w = BASE + mean
        if w > 0:
            ws.append(w)
            picks.append(a)
    if picks:
        if rng is None:
            return max(zip(ws, picks))[1]
        return rng.choices(picks, weights=ws, k=1)[0]
    best, bv = None, None
    for a in actions:
        v = ledger.view(state, a)
        if v is None:
            continue
        if bv is None or v[0] > bv:
            best, bv = a, v[0]
    return best


def best_known(state: str, ledger: Ledger, actions=ACTIONS):
    best, bv = None, None
    for a in actions:
        v = ledger.view(state, a)
        if v is None:
            continue
        if bv is None or v[0] > bv:
            best, bv = a, v[0]
    return best


class RealWorld:
    def __init__(self, terms, seed: int, switch_p: float = 0.12,
                 sniff_cap: int = 60, sniff_regen: int = 120,
                 class_balanced: bool = True, key_len: int = 1):
        self.rng = random.Random(seed)
        self.switch_p = switch_p
        self.class_balanced = class_balanced
        self.key_len = key_len
        self.by_cls: dict[str, list] = defaultdict(list)
        for w, cls in terms:
            self.by_cls[cls].append(w)
        self.classes = [c for c in CLASSES if c in self.by_cls]
        self.known: set[str] = set()
        self.cls_of = {w: c for w, c in terms}
        self.char_seen: dict[str, Counter] = defaultdict(Counter)
        self.sniff_left = sniff_cap
        self.sniff_cap = sniff_cap
        self.sniff_regen = sniff_regen
        self.sniff_used = 0
        self.cur = self._pick()
        self._t = 0

    def _pick(self):
        if self.class_balanced:
            c = self.rng.choice(self.classes)
            return self.rng.choice(self.by_cls[c])
        return self.rng.choice(list(self.cls_of))

    def key(self, w: str) -> str:
        return w[:self.key_len]

    @property
    def word(self) -> str:
        return self.cur

    @property
    def cls(self) -> str:
        return self.cls_of[self.cur]

    def infer(self, k: str):
        c = self.char_seen.get(k)
        return c.most_common(1)[0][0] if c else None

    def percept(self):
        if self.word in self.known:
            return "知", self.cls
        c = self.infer(self.key(self.word))
        if c is not None:
            return "推", c
        return "?", None

    def tick(self) -> None:
        self._t += 1
        if self._t % self.sniff_regen == 0 and self.sniff_left < self.sniff_cap:
            self.sniff_left += 1
        if self.rng.random() < self.switch_p:
            self.cur = self._pick()

    def sniff(self) -> bool:
        if self.sniff_left <= 0:
            return False
        self.sniff_left -= 1
        self.sniff_used += 1
        self.known.add(self.word)
        self.char_seen[self.key(self.word)][self.cls] += 1
        return True

    def gain(self, action: str) -> float:
        return GAIN[action][self.cls] - COST


def state_from(word: str, kind: str, cls, key_len: int = 1) -> str:
    if kind == "知":
        return f"{word}|知:{cls}"
    if kind == "推":
        return f"{word[:key_len]}*|推:{cls}"
    return "?|?"


class Being:
    def __init__(self, world: RealWorld, ledger=None, seed: int = 0,
                 p_sniff: float = 0.5, verify_p: float = 0.12):
        self.world = world
        self.ledger = ledger if ledger is not None else Ledger()
        self.rng = random.Random(seed ^ 0x5EED)
        self.p_sniff = p_sniff
        self.verify_p = verify_p
        self.total = 0.0
        self.n_sniff = 0
        self.last = None

    def tick(self) -> float:
        self.world.tick()
        kind, c = self.world.percept()
        if kind == "?" and self.world.sniff_left > 0 and self.rng.random() < self.p_sniff:
            self.world.sniff()
            self.n_sniff += 1
            return 0.0
        if kind == "推" and self.world.sniff_left > 0 and self.rng.random() < self.verify_p:
            self.world.sniff()
            self.n_sniff += 1
            return 0.0
        state = state_from(self.world.word, kind, c, self.world.key_len)
        a = choose(state, self.ledger, self.rng)
        if a is None:
            a = "ignore"
        g = self.world.gain(a)
        self.ledger.record(state, a, g)
        self.total += g
        self.last = (kind, c, a, g, self.world.word)
        return g


def exam(being: Being, terms, n: int = 400, seed: int = 12345) -> dict:
    """按类等概率抽词，问该做什么。不执行、不记账。"""
    all_by = defaultdict(list)
    for w, cls in terms:
        all_by[cls].append(w)
    rng = random.Random(seed)
    per = max(1, n // max(1, len(all_by)))
    pool = []
    for cls, ws in all_by.items():
        fresh = [w for w in ws if w not in being.world.known]
        src = fresh if len(fresh) >= per else ws
        pool.extend(rng.sample(src, min(per, len(src))))
    kl = being.world.key_len
    ok = 0
    by_kind = {"推": [0, 0], "?": [0, 0]}
    infer_ok = infer_n = 0
    for w in pool:
        cls = being.world.cls_of[w]
        c = being.world.infer(w[:kl])
        kind = "推" if c else "?"
        if c:
            infer_n += 1
            if c == cls:
                infer_ok += 1
        a = best_known(state_from(w, kind, c, kl), being.ledger)
        if a is None:
            a = "ignore"
        hit = 1 if a in optimals(cls) else 0
        ok += hit
        by_kind[kind][0] += hit
        by_kind[kind][1] += 1
    return {
        "n": len(pool),
        "hit": ok / len(pool) if pool else 0.0,
        "infer_hit": (by_kind["推"][0] / by_kind["推"][1]) if by_kind["推"][1] else None,
        "infer_n": by_kind["推"][1],
        "infer_acc": (infer_ok / infer_n) if infer_n else None,
    }