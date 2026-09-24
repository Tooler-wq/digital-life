"""L1 反射弧 —— 纯数值通路，不含任何模型。（规格 §4）

═══════════════════════════════════════════════════════════════════
  替换成你原来的 SNN / 突触内核时，只需保持下面这个契约
═══════════════════════════════════════════════════════════════════
  1. probe(vec) -> dict        确定性、< 10 ms、不做生成
       返回 {"score": float, "top": str, "responses": {us: score}, ...}
  2. reinforce(vec, us, r, label) -> (str, float)
       在线学习；返回 (cs_label, 更新后的权重)
  3. decay()                  消退：长时间不强化则衰减
  4. second_order()           二阶条件反射（可选，可用突触传递闭包实现）
  5. stats()

  内部表示完全自由：稀疏权重表 / 突触矩阵 / 脉冲神经网络都行。
  只要这五个方法的行为不变，上层（仲裁器 / 记忆 / 表达）一行都不用改。

  硬约束：
    · 全程 CPU，无模型前向
    · 必须确定性（随机性只允许加在 L3 / L4）
    · 必须可观测（stats 能让外部看到它到底记住了什么）
═══════════════════════════════════════════════════════════════════

学习规则（两套，对应经典 / 操作条件反射）：
  经典：W[cs][us] += α·r·(1 − W)      Rescorla-Wagner，由共现驱动
  消退：W *= γ                        每 tick 衰减
  二阶：A→B 且 B→C ⇒ A→C              带衰减的传递闭包
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

ALPHA = 0.25       # 学习率
GAMMA = 0.99995    # 每 tick 消退系数
MATCH_MIN = 0.55   # 近邻匹配下限
MERGE_AT = 0.92    # 高于此相似度视为同一个刺激


def _cos(a: list[float], b: list[float]) -> float:
    s = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(x * x for x in b)) or 1.0
    return s / (na * nb)


@dataclass
class Prototype:
    """一个后天学会的刺激原型。泛化靠它的嵌入近邻自动完成。"""
    label: str
    vec: list[float]
    hits: int = 0


class ReflexArc:
    def __init__(self, alpha: float = ALPHA, gamma: float = GAMMA,
                 top_k: int = 3):
        self.alpha = alpha
        self.gamma = gamma
        self.top_k = top_k
        self.protos: list[Prototype] = []
        self.W: dict[tuple[str, str], float] = {}
        self._n = 0

    # ---------------- 通路：刺激 → 响应 ----------------
    def _match(self, vec: list[float]) -> list[tuple[float, Prototype]]:
        scored = [(_cos(vec, p.vec), p) for p in self.protos]
        scored = [x for x in scored if x[0] >= MATCH_MIN]
        scored.sort(key=lambda x: -x[0])
        return scored[:self.top_k]

    def probe(self, vec: list[float]) -> dict:
        """反射打分。确定性、无生成、< 10 ms。"""
        hits = self._match(vec)
        acc: dict[str, float] = {}
        for sim, p in hits:
            for (cs, us), w in self.W.items():
                if cs == p.label:
                    acc[us] = acc.get(us, 0.0) + w * sim

        if not acc:
            return {"score": 0.0, "top": "", "responses": {}, "hits": hits}

        top = max(acc, key=acc.get)
        return {
            "score": round(min(1.0, acc[top]), 3),
            "top": top,
            "responses": {k: round(min(1.0, v), 3)
                          for k, v in sorted(acc.items(), key=lambda kv: -kv[1])},
            "hits": hits,
        }

    # ---------------- 学习 ----------------
    def _get_or_create(self, vec: list[float], label: str) -> Prototype:
        best, best_s = None, 0.0
        for p in self.protos:
            s = _cos(vec, p.vec)
            if s > best_s:
                best, best_s = p, s
        if best is not None and best_s >= MERGE_AT:
            return best

        self._n += 1
        p = Prototype(label=label or f"cs{self._n:02d}", vec=list(vec))
        self.protos.append(p)
        return p

    def reinforce(self, vec: list[float], us: str, r: float = 1.0,
                  label: str = "") -> tuple[str, float]:
        """Rescorla-Wagner 更新。r>0 强化，r<0 削弱。"""
        p = self._get_or_create(vec, label)
        p.hits += 1
        key = (p.label, us)
        w = self.W.get(key, 0.0)
        if r >= 0:
            w = w + self.alpha * r * (1.0 - w)
        else:
            w = w + self.alpha * r * w
        w = min(1.0, max(0.0, w))
        self.W[key] = w
        return p.label, w

    def decay(self, gamma: float | None = None) -> None:
        """消退：不强化则遗忘。没有消退的系统会被早期经历永久锁死。"""
        g = self.gamma if gamma is None else gamma
        for k in list(self.W):
            v = self.W[k] * g
            if v < 1e-3:
                del self.W[k]
            else:
                self.W[k] = v

    def second_order(self, factor: float = 0.7, min_w: float = 0.30) -> int:
        """二阶条件反射：A→B 且 B→C ⇒ A→C。习惯与直觉的雏形。"""
        by_cs: dict[str, dict[str, float]] = {}
        for (cs, us), w in self.W.items():
            by_cs.setdefault(cs, {})[us] = w

        added = {}
        for cs, m in by_cs.items():
            for b, w1 in m.items():
                if w1 < min_w:
                    continue
                for c, w2 in by_cs.get(b, {}).items():
                    if c == cs or c in m:
                        continue          # 跳过自环和已有直接链接
                    added[(cs, c)] = max(added.get((cs, c), 0.0),
                                         w1 * w2 * factor)

        for k, v in added.items():
            self.W[k] = max(self.W.get(k, 0.0), v)
        return len(added)

    # ---------------- 观测 ----------------
    def stats(self) -> dict:
        return {
            "prototypes": len(self.protos),
            "links": len(self.W),
            "max_w": round(max(self.W.values()), 3) if self.W else 0.0,
        }

    def dump_links(self, top: int = 8) -> list[str]:
        pairs = sorted(self.W.items(), key=lambda kv: -kv[1])[:top]
        return [f"{cs}→{us}:{w:.3f}" for (cs, us), w in pairs]

    def dump_protos(self) -> list[str]:
        return [f"{p.label}(hits={p.hits})" for p in self.protos]
