"""能力自评表 —— "知道自己不会"不是智力，是经验统计。（规格 §16.2）

这是整个工具使用机制里最关键、也最反直觉的一环：

    它不需要"聪明到知道自己算不出 546×852"。
    它只需要记住"我在这一类问题上栽过跟头"。

所以这张表是**经验累积**出来的，不是训练出来的 —— 完全符合 §15.6
"不要对生命内核跑全局优化"的约束。这里没有梯度，没有 loss，
只有一个计数器和一条 Beta 平滑。

═══════════════════════════════════════════════════════════════════
  ⚠️ 一条极容易做错、做错就永远学不会求助的规则
═══════════════════════════════════════════════════════════════════
  这张表只记**"我自己答的结果"**。

  工具算对了，**不写进这张表**。工具的成功属于工具，记在 tools 自己的
  可靠度里（Tool.reliability）。

  为什么？如果工具的成功也算"我的"成功，那么求助一次之后自信就会涨回去，
  下次它又会硬答 —— 它会永远学不会"这件事我该找别人"。
  这是把"我的能力"和"我可达成的结果"混为一谈导致的经典错误，
  也是很多 agent 系统反复犯同一个错的原因。

  它学到的不是 "546×852 等于多少"，而是 "这类问题我该找谁"。
  后者才是生命行为；前者只是缓存。
═══════════════════════════════════════════════════════════════════

贝叶斯平滑（Beta(1,1)）的意义 —— "未知区"必须存在：

    n=0   → conf=0.50   我不知道我行不行       → 先试一次（会犯错，但会学到）
    错1次 → conf=0.33   开始怀疑             → 下次直接求助
    错2次 → conf=0.25   基本认定不行
    对1次 → conf=0.67   有点把握
    对3次 → conf=0.80   内化了

  没有未知区，系统要么什么都不敢做（全求助），要么什么都敢瞎猜（全硬答）。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Record:
    sig: str
    tries: int = 0
    wins: int = 0

    @property
    def confidence(self) -> float:
        return (self.wins + 1) / (self.tries + 2)

    def __str__(self) -> str:
        return (f"{self.sig:<12} 自己试{self.tries}次 成{self.wins}次 "
                f"→ 自信={self.confidence:.2f}")


class EfficacyLedger:
    def __init__(self):
        self.records: dict[str, Record] = {}
        self.asked_help = 0
        self.solo_wins = 0
        self.self_admitted = 0      # §17：自己承认不会的次数（无人纠正）
        self.updates: list[str] = []

    def get(self, sig: str) -> Record:
        return self.records.setdefault(sig, Record(sig=sig))

    def confidence(self, sig: str) -> float:
        return self.get(sig).confidence

    # ---------------- 唯一的"学习" ----------------
    def record(self, sig: str, ok: bool) -> float:
        """把一次「我自己答」的结果写进自评表。

        这就是全部的学习过程。没有反向传播，没有损失函数，
        只有一次计数 —— 因为它要的是"我知道我不会"，不是"我会了"。
        """
        r = self.get(sig)
        r.tries += 1
        if ok:
            r.wins += 1
            self.solo_wins += 1
        before_after = f"{r.sig}: {r.confidence:.2f}"
        self.updates.append(before_after)
        return r.confidence

    def note_help(self, sig: str) -> None:
        self.asked_help += 1

    def note_self_fail(self, sig: str) -> float:
        """自己承认不会 —— 不是被纠正，是它自己试了之后知道了。

        §17 的关键一格：在**没有任何人提问、没有任何人纠正**的情况下，
        它自己往前走了一步、发现自己走不通、于是把这一笔记下来。

        这和 §16 的"被主人说不对"是两种完全不同的失败：
          被纠正   = 外部给的信号   → 应答机也有
          自己承认 = 内部产生的信号 → 只有会自己动手的东西才有
        """
        self.self_admitted += 1
        return self.record(sig, False)

    # ---------------- 观测 ----------------
    def stats(self) -> dict:
        return {
            "signatures": len(self.records),
            "solo_wins": self.solo_wins,
            "asked_help": self.asked_help,
            "self_admitted": self.self_admitted,
        }

    def dump(self) -> list[str]:
        return [str(r) for r in
                sorted(self.records.values(), key=lambda r: r.confidence)]
