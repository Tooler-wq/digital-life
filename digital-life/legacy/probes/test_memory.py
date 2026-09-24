"""内存泄漏长测 —— 全栈长跑 + 持续事件压力，纯标准库（含 RSS 采样）。

和 run_live 的差别：
  ① 不等剧本喂饭 —— 每 5 秒模拟时间就从短语池里来一句（say/tell 轮流），
     让记忆/应答/判断/效率账本这些「事件驱动」的容器真的被反复踩；
  ② 每 1,000 tick 采样一次进程 RSS（Windows psapi，纯 ctypes），
     连同各嫌疑容器的 len() 一起打成一张表 —— 泄漏要能指认到具体容器；
  ③ 不写观测报告（几万行曲线没意义），只出泄漏判定。

用法：
    python test_memory.py               # 60,000 tick = 100 分钟模拟时间
    python test_memory.py --ticks 120000
"""
from __future__ import annotations

import argparse
import ctypes
import gc
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from run_live import Life, W

# ---- 环境压力：短语池轮播（够多样，让 protos / 记忆条目持续生长）----
SAY = ["光合作用是什么", "400 的一半是多少", "鲸鱼睡觉会做梦吗",
       "2000 年发生了什么", "猫住在哪里", "影子为什么白天和晚上不一样",
       "潮汐是怎么来的", "天空为什么是蓝色的", "梦是怎么产生的",
       "今天星期几", "水烧开了会怎样", "蚂蚁为什么排队走"]
TELL = ["今天天气真好", "我小时候住在海边", "明天可能有雨",
        "隔壁在装修，有点吵", "晚饭吃的是面条", "记得多喝水",
        "公园里的花开了", "昨天的球赛真精彩"]


def rss_mb() -> float:
    """进程工作集（MB）。Windows psapi，纯 ctypes。

    坑：GetCurrentProcess 的伪句柄是 (HANDLE)-1 —— 64 位下若让 ctypes
    用默认 32 位 restype 接它，会截成 0xFFFFFFFF 传下去，API 报错 6。
    直接构造 HANDLE(-1) 传入即可。
    """
    class PMC(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_uint32), ("PageFaultCount", ctypes.c_uint32),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t)]
    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    handle = ctypes.c_void_p(-1)             # 伪句柄，等价 GetCurrentProcess()
    if not ctypes.windll.psapi.GetProcessMemoryInfo(
            handle, ctypes.byref(pmc), pmc.cb):
        raise OSError(f"GetProcessMemoryInfo failed, err={ctypes.GetLastError()}")
    return pmc.WorkingSetSize / 1048576.0


def probe(life: Life) -> dict:
    """嫌疑容器的规模 —— 泄漏要指认到具体是谁在长。"""
    return {
        "instr": len(life.instrument.rows),   # 观测仪：窗口内行数（嫌疑 1）
        "stride": life.instrument._stride,    # 观测仪当前采样步长
        "mem": len(life.memory.items),        # 情景记忆：每次写入一行
        "effup": len(life.efficacy.updates),  # 效率账本流水（嫌疑 2）
        "protos": len(life.reflex.protos),    # 反射原型：新刺激才长
        "judge": len(life.judge.exp),         # 判断经验：(kind,桶) 有界?
        "routes": len(life.routes.routes),    # 路由账：(kind,粒度) 有界?
        "goals": len(life.goals.goals),       # 目标表
        "pend": len(life.pending.cands),      # 挂起账
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticks", type=int, default=60000,
                    help="模拟时长（tick 数，10 tick = 1 秒模拟时间）")
    ap.add_argument("--stride", type=int, default=1000, help="采样间隔 tick")
    args = ap.parse_args()

    print("═" * W)
    print(f"数字生命 · 内存泄漏长测（{args.ticks} tick = {args.ticks // 10 // 60} 分钟模拟时间，快进）")
    print("═" * W)
    life = Life(lm=None)          # 泄漏测的是内核；LM 是外挂网络器官，不掺和
    print("器官：不装（内核长测，外挂排除在外）\n")

    # ---- 事件表：剧本原句保留 + 短语池每 5 秒模拟时间轮播一句 ----
    events: dict[int, tuple[str, str]] = {}
    pool = [("say", x) for x in SAY]
    pool += [("tell", x) for x in TELL]
    i = 0
    for tick in range(200, args.ticks, 50):        # 5 秒模拟一句，持续喂
        kind, text = pool[i % len(pool)]
        events[tick] = (kind, text)
        i += 1

    rows: list[tuple[int, float, dict]] = []
    print(f"{'tick':>7} {'sim':>7} {'RSS MB':>8} {'ΔMB':>6}  "
          f"instr   mem  effup  protos judge routes goals pend")
    for t in range(1, args.ticks + 1):
        ev = events.get(t)
        life.tick((0.0, ev[0], ev[1]) if ev else None)
        if t % args.stride == 0:
            gc.collect()
            mb = rss_mb()
            p = probe(life)
            prev = rows[-1][1] if rows else mb
            rows.append((t, mb, p))
            print(f"{t:>7} {t / 10:>6.0f}s {mb:>8.1f} {mb - prev:>+6.1f}  "
                  f"{p['instr']:>6} {p['mem']:>5} {p['effup']:>6} "
                  f"{p['protos']:>6} {p['judge']:>5} {p['routes']:>6} "
                  f"{p['goals']:>5} {p['pend']:>4}")

    # ---- 判定：前半段 vs 后半段的 RSS 斜率 ----
    half = len(rows) // 2
    a, b = rows[:half], rows[half:]

    def slope(seg: list[tuple[int, float, dict]]) -> float:
        n = len(seg)
        sx = sum(r[0] for r in seg)
        sy = sum(r[1] for r in seg)
        sxy = sum(r[0] * r[1] for r in seg)
        sxx = sum(r[0] * r[0] for r in seg)
        return (n * sxy - sx * sy) / (n * sxx - sx * sx) if n > 1 else 0.0

    sa, sb = slope(a), slope(b)
    end = rows[-1]
    total = end[1] - rows[0][1]
    # 判定：**恒定斜率 = 线性无界**（不是平台），长跑必炸 —— 上一轮的教训。
    leak = sb > 0.1        # MB/tick：后半仍以 >0.1 MB/千tick 稳定爬升
    print()
    print("═" * W)
    print("泄漏判定")
    print("═" * W)
    print(f"  总增长：{total:+.1f} MB（{rows[0][1]:.1f} → {end[1]:.1f}）"
          f" over {args.ticks} tick")
    print(f"  斜率：前半 {sa * 1000:+.2f} MB/ktick → 后半 {sb * 1000:+.2f} MB/ktick"
          f"（{'★ 线性无界，长跑必炸' if leak else '收敛到平台（有界）'}）")
    verdict = ("★ 有泄漏：增长线性不收敛，往上看哪一列在同步涨 —— 那就是嫌疑人"
               if leak else
               "无泄漏：增长收敛到平台 —— 容器有界，内存封顶")
    print(f"  → {verdict}")
    last = end[2]
    print(f"  终态容器：instr={last['instr']}(步长{last['stride']}) "
          f"mem={last['mem']} effup={last['effup']} protos={last['protos']} "
          f"judge={last['judge']} routes={last['routes']} "
          f"goals={last['goals']} pend={last['pend']}")

    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "store", "memcheck.txt")
    with open(out, "w", encoding="utf-8") as f:
        f.write(f"ticks={args.ticks} rss0={rows[0][1]:.1f}MB "
                f"rss_end={end[1]:.1f}MB slope_half1={sa * 1000:+.2f} "
                f"slope_half2={sb * 1000:+.2f} MB/ktick leak={leak}\n")
    print(f"\n  摘要已写入 {os.path.relpath(out, os.path.dirname(out))}")


if __name__ == "__main__":
    main()
