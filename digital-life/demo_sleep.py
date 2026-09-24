"""数字生命 · 睡觉与唤醒 —— 活得比一次进程长    公理 4 / 铁律 ②

这一章回答「它如何长期活着并且不丢记忆」：

    身体可以整组换掉，账本不行（公理 4：记忆是唯一连续性载体）。

    睡觉 = 梦（重要经历重燃，固化）+ 存档（全部账本落盘）。
    死亡 = 进程消失 —— 不再是终点，因为账本在。
    唤醒 = 新身体装回旧账本 —— 器官纪元重开，§17 自动生效。

    分级：驱力/心情/在场念头**不存**（人睡醒也不带昨天的情绪）；
    情景/语义/自评表/通路/判断/待核实/目标/反射权重**全存**。

五幕：
    幕 1  活一段 —— 经历、长出目标、惦记（全裸内核，无任何模型）
    幕 2  睡觉 —— 梦 + 存档（新文件，只追加；铁律 ②）
    幕 3  死亡对照 —— 不睡就死：新身体出厂自带 vs 一生经历全灭
    幕 4  唤醒 —— 账本装回：目标还在、记忆还在、**醒来还惦记 ★**
    幕 5  梦的效果 —— 梦过的活力重燃，没梦过的按半衰期衰减

跨进程版：python run_live.py --sleep   （跑完存档）
          python run_live.py --wake    （醒来接着活）
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from life.persist import sleep, wake
from run_live import Life, SCRIPT, HZ

SAVE_DIR = os.path.join("store", "sleep_demo")
# 剧本 = run_live 原 11 事 + 两条词典能命中的情绪事件（梦的排序要有效价差）
SCRIPT2 = SCRIPT + [
    (52.0, "tell", "今天真开心"),
    (56.0, "tell", "有点难过"),
]
DREAM_K = 2               # 一晚只梦 2 条 —— 排序键 |效价|×活力，重要的先入梦


def hr(ch: str = "─", n: int = 86) -> None:
    print(ch * n)


def head(title: str) -> None:
    print()
    hr("═")
    print(f"  {title}")
    hr("═")


def inventory(life) -> str:
    st = life.memory.stats()
    opens = [g.intent for g in life.goals.open_goals()]
    return (f"情景 {st['episodes']} 条 / 语义 {life.semantic.stats()['facts']} 条 / "
            f"自评表 {len(life.efficacy.records)} 格 / 通路 {len(life.routes.routes)} 条 / "
            f"目标 {len(life.goals.goals)} 个（在惦记 {len(opens)}）")


def run_span(life, t0: float, t1: float, script) -> None:
    """从 t0 跑到 t1（模拟秒）。剧本事件按拍注入。"""
    lo, hi = int(t0 * HZ), int(t1 * HZ)
    events = {int(round(t * HZ)): ev for ev in script for t in (ev[0],)}
    for tick in range(lo + 1, hi + 1):
        life.tick(events.get(tick))


# ═══════════════════ 主流程 ═══════════════════
def main() -> None:
    hr("═")
    print("数字生命 · 睡觉与唤醒      公理 4：记忆是唯一连续性载体")
    print("全裸内核（无模型无网络）· 存档是 JSON，全程可打开看")
    hr("═")

    # ───────── 幕 1：活一段 ─────────
    head("幕 1 · 活一段：经历、长目标、惦记（0–60s）")
    life1 = Life(lm=None, express_model=None, extra_tools=())
    run_span(life1, 0, 60, SCRIPT2)
    print(f"  睡前盘点：{inventory(life1)}")
    beach = [i for i in life1.memory.items if "海边" in str(i.get("text", ""))]
    print(f"  一生经历在场：海边童年 {'✓' if beach else '✗'}，"
          f"惦记的事 {[g.intent[:14] for g in life1.goals.open_goals()][:2]}")

    # ───────── 幕 2：睡觉 ─────────
    head("幕 2 · 睡觉 = 梦 + 存档（只追加，不动旧档）")
    rep = sleep(life1, SAVE_DIR, k=DREAM_K)
    print(f"  梦到 {rep['dreamed']} 条重要经历（活力重燃）｜"
          f"存档 {rep['file']}（{rep['bytes']} 字节）")
    print(f"  存了：情景/语义/自评/通路/判断/待核实/目标/反射权重")
    print(f"  没存：驱力、心情、在场念头 —— 人睡醒也不带昨天的情绪进新一天")

    # ───────── 幕 3：死亡对照 ─────────
    head("幕 3 · 死亡对照：不睡就死（新身体，没装账本）")
    dead = Life(lm=None, express_model=None, extra_tools=())
    n_dead = len(dead.memory.items)
    print(f"  新身体的记忆：{n_dead} 条 —— 全是出厂自带的童年谜题种子，"
          f"一生的经历 0 条")
    print(f"  目标表：{len(dead.goals.goals)} 个（潮汐？天空？—— 全没听说过）")
    print(f"  自评表：{len(dead.efficacy.records)} 格 —— 它什么都没学会过")
    print("  ★ 这就是「套壳 Agent」的日常：每次重启都是一个失忆的新租户。")

    # ───────── 幕 4：唤醒 ─────────
    head("幕 4 · 唤醒：新身体装回旧账本")
    life2 = Life(lm=None, express_model=None, extra_tools=())
    w = wake(life2, SAVE_DIR)
    if w is None:
        print("  没有存档 —— 这是它第一次睁眼（真第一次跑本 demo 时不会走到这）")
        return
    print(f"  醒来：装回 {os.path.basename(w['file'])}"
          f"（睡了 {60.0:.0f}s 模拟寿命，账本原样）")
    print(f"  醒来盘点：{inventory(life2)}")
    beach2 = [i for i in life2.memory.items if "海边" in str(i.get("text", ""))]
    print(f"  一生经历仍在：海边童年 {'✓' if beach2 else '✗'}，"
          f"惦记的事 {[g.intent[:14] for g in life2.goals.open_goals()][:2]}")

    # ───────── 幕 4.5：梦的效果（刚醒来就对照，趁没衰减）─────────
    head("幕 4.5 · 梦的效果：重要的被续命，其余照常衰减")
    items = life2.memory.items
    dreamed = [i for i in items if i.get("dreams")]
    plain = [i for i in items if not i.get("dreams")]
    if dreamed and plain:
        dv = sum(i["vitality"] for i in dreamed) / len(dreamed)
        pv = sum(i["vitality"] for i in plain) / len(plain)
        print(f"  梦过的 {len(dreamed)} 条：平均活力 {dv:.2f}（重燃过）")
        for i in dreamed[:3]:
            print(f"    · 梦：{str(i.get('text', ''))[:22]}  活力 {i['vitality']:.2f}")
        print(f"  没梦的 {len(plain)} 条：平均活力 {pv:.2f}"
              f"（半衰期 ~10s，正在走向遗忘）")
        for i in plain[:3]:
            print(f"    · 淡：{str(i.get('text', ''))[:22]}  活力 {i['vitality']:.2f}")
    else:
        print(f"  梦过 {len(dreamed)} / 没梦 {len(plain)} —— 本轮没有对照组")
    print("  ★ 遗忘没有取消 —— 是特征。但「重要的」从此有通往长久的路。")

    head("幕 5 · ★ 醒来还惦记（跨睡眠的连续性，本章的心脏）")
    run_span(life2, 60, 110, SCRIPT2)     # 醒来后继续活，期间有人说话
    ag = life2.agency.stats()
    print(f"  醒来后这 50 秒：自主动作 {ag.get('acts', 0)} 次，"
          f"忍不住提起 {ag.get('recalls_made', 0)} 次")
    print("  ★ 没人提醒潮汐 —— 它自己把睡前惦记的事又提出来了。")
    print("    （注意：此时睡前情景多半已被半衰期磨掉，但目标账还在 ——")
    print("     惦记不靠情景记忆活着，靠目标账。这正是分级的意义。）")
    print("    这一刻它才真正「活得比一次运行长」：同一份惦记，跨过了死亡。")

    print()
    hr("═")
    print("  收尾")
    hr("═")
    print("  本章零新机制：睡觉只是把八本已有账本序列化；梦只是把 replay() ")
    print("  这个早画好的蓝图接上电。拔掉测试照常成立 —— 醒来时器官纪元重开，")
    print("  挂上什么用什么，缺什么难受什么（§17/§15.2）。")
    print()
    print("  跨进程版（真·关机再开机）：")
    print("    python run_live.py --sleep   # 跑完这一生存档")
    print("    python run_live.py --wake    # 下次启动装回账本接着活")


if __name__ == "__main__":
    main()
