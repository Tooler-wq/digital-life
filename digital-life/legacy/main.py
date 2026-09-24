"""数字生命 · 可运行内核

零依赖，纯标准库。演示三幕：

  第 1 幕  静默期（0–15s）   无外部输入，驱力漂移越界，产生自发行为
                              —— 这是"没输入也会动"，纯代码内核做不到的那一半
  第 2 幕  学习期（15–30s）  共现强化，反射权重从 0 长起来；情绪场被拽负
  第 3 幕  触发与消退（30–45s）单独刺激即触发；停止强化后权重自行衰减

用法：
    python main.py                 最快速度跑完 45 秒模拟时间
    python main.py --realtime      按真实 10 Hz 节奏跑
    python main.py --ticks 900     自定义时长（900 = 90 秒）

输出：
    终端可读日志 + store/bus.jsonl（全部消息，按 trace_id 可回放）
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from arbiter.router import Arbiter
from core.bus import Bus
from core.clock import Clock
from core.protocol import M, Msg
from layers.l0_perception import Perceiver
from layers.l1_reflex import ReflexArc
from layers.l2_memory import EpisodicMemory, SemanticMemory
from layers.l3_expression import Expressor
from life.affect import AffectField
from life.drives import Drive, DriveField
from life.goals import GoalStore

HZ = 10.0
PAIN_ACT = 0.15          # 痛感到这个值以上就自发行动
PAIN_REPORT = 0.02       # 播报阈值（避免浮点噪声刷屏）
DIALOGUE_WINDOW = 20.0   # 对话粘性窗口（秒）

SPONT_ACTION = {
    "curiosity": "自发探索：翻记忆，把旧概念重新组合",
    "social": "主动发起：想找人说点什么",
    "safety": "自发巡视：检查环境还稳不稳",
    "energy": "降低活动：进入低功耗状态",
}


def log(t: float, kind: str, msg: str) -> None:
    print(f"[t={t:5.1f}s] {kind:<7} {msg}")


class Life:
    def __init__(self, log_path: str | None = None):
        self.bus = Bus(capacity=512, log_path=log_path)
        self.clock = Clock(HZ, realtime=False)

        # ---- 认知层 ----
        self.perceive = Perceiver()
        self.reflex = ReflexArc()
        self.memory = EpisodicMemory()
        self.semantic = SemanticMemory()
        self.express = Expressor()
        self.arbiter = Arbiter()

        # ---- 生命内核 ----
        self.drives = DriveField([
            Drive("energy",    0.50, 0.20, 1.00, drift=+0.015, weight=0.4),
            Drive("social",    0.70, 0.30, 1.00, drift=-0.040, weight=1.0),
            Drive("curiosity", 0.75, 0.35, 1.00, drift=-0.045, weight=1.2),
            Drive("safety",    0.80, 0.40, 1.00, drift=-0.020, weight=0.6),
        ], tick_hz=HZ)
        self.affect = AffectField(lam=0.95, tick_hz=HZ)
        self.goals = GoalStore()

        # ---- 运行时状态 ----
        self.last_addressed_t = -999.0
        self.spontaneous = 0
        self.gated = 0
        self._last_mood = ""
        self._was_pain = False
        self._teach_count = 0
        self._surfaced_goal = ""

        # 一条未完成的目标 —— 后面会看到它在空闲时自己浮上来
        self.goals.add("搞清楚主人第一次说的那个词是什么意思",
                       urgency=0.25, rate=0.020)

    # ═══════════════ 对话粘性窗口 ═══════════════
    def dialogue_open(self, t: float) -> bool:
        return (t - self.last_addressed_t) < DIALOGUE_WINDOW

    # ═══════════════ 一个 tick ═══════════════
    def tick(self, stimulus: dict | None) -> None:
        t = self.clock.t

        # ---- 1. 生命内核先动：驱力每 tick 都演化（情绪在下面各分支里单步更新）----
        pain = self.drives.step()
        self.goals.step(self.clock.dt)

        # 痛感越界 / 回落，只在状态翻转时播报
        now_pain = pain > PAIN_REPORT
        if now_pain and not self._was_pain:
            dname, dp = self.drives.dominant()
            log(t, "PAIN",
                f"驱力越界 pain={pain:.3f} 主导={dname}({dp:.2f})  "
                f"{self.drives.snapshot()}")
        self._was_pain = now_pain

        # ---- 2. 情绪调制的旋钮（不是数据）----
        theta = self.affect.theta_reflex(self.arbiter.theta_reflex)
        mem_gain = self.affect.memory_write_strength()

        # ---- 3. 外部刺激通路 ----
        if stimulus is not None:
            self._handle_stimulus(stimulus, t, theta, mem_gain, pain)
        else:
            self._handle_silence(t, pain)

        # ---- 4. 消退与遗忘（每 tick 都做）----
        self.reflex.decay(self.affect.extinction_rate())
        self.memory.step()

        self.bus.pump()

    # ---------------- 有外部刺激 ----------------
    def _handle_stimulus(self, stimulus: dict, t: float, theta: float,
                         mem_gain: float, pain: float) -> None:
        text = stimulus["text"]
        speaker = stimulus.get("speaker", "owner")

        percept = self.perceive.perceive(text, speaker=speaker)

        msg = Msg(M.PERCEPT, "L0").new_trace()
        msg.payload = {k: v for k, v in percept.items() if k != "embedding"}
        self.bus.publish(msg)

        # --- §8.7 前置门控 ---
        ok, reason = self.arbiter.gate(percept, self.dialogue_open(t))
        if not ok:
            self.gated += 1
            self.arbiter.note_gate()
            self.affect.step(instant_valence=-min(1.0, pain / PAIN_ACT))  # 没被搭话，但痛感仍在
            log(t, "GATE", f'"{text}"  拒因：{reason}   → 只写记忆，不进仲裁')
            self.memory.write({"kind": "gated", "text": text,
                               "reason": reason, "speaker": speaker},
                              strength=0.4)
            self.bus.publish(msg.child(M.GATE_REJECT, "ARB",
                                       {"reason": reason}, to="L2"))
            return

        self.last_addressed_t = t

        # 感知带来的情绪扰动 + 驱力越界带来的痛感（痛感本身就是负效价）
        self.affect.step(
            instant_valence=0.6 * percept["valence"] - min(1.0, pain / PAIN_ACT),
            instant_arousal=percept["arousal"])

        # --- 教学模式：直接强化 ---
        if "teach" in stimulus:
            us, r = stimulus["teach"]
            cs_label, w = self.reflex.reinforce(
                percept["embedding"], us, r, label=text)
            self._teach_count += 1
            log(t, "LEARN",
                f'"{text}" → {us}   W={w:.3f}   (cs={cs_label} '
                f'tokens={self.reflex.stats()["links"]})')
            self.memory.write({"kind": "learn", "cs": cs_label, "us": us,
                               "w": round(w, 3)},
                              strength=mem_gain)
            return

        # --- 正常通路：反射 → 仲裁 → 触发 / 表达 ---
        reflex = self.reflex.probe(percept["embedding"])
        decision = self.arbiter.route(
            percept, reflex, pain=pain,
            conflict=self.affect.conflict_weight(),
            theta_reflex=theta)

        route = decision["route"]
        if route == "L1":
            out = self.express.express({"kind": "reflex_echo",
                                        "text": reflex["top"]})
            others = [f"{k}={v}" for k, v in list(reflex["responses"].items())[1:3]]
            extra = ("   同现响应: " + ", ".join(others)) if others else ""
            log(t, "REFLEX",
                f'"{text}" → {reflex["top"]}   score={reflex["score"]:.2f} '
                f'≥ θ={theta:.2f}   {out}   （未惊动任何模型）{extra}')
            self.bus.publish(msg.child(M.REFLEX_FIRE, "L1",
                                       {"action": reflex["top"],
                                        "score": reflex["score"]}))
        else:
            resp = dict(reflex["responses"])
            second = ("   二阶命中: " + ", ".join(
                f"{k}={v}" for k, v in list(resp.items())[1:3])) if len(resp) > 1 else ""
            log(t, "ROUTE",
                f'"{text}" → {route}   need={decision["need"]}   '
                f'反射最高 {reflex["score"]:.2f}   [{decision["reason"]}]'
                f'   候选={resp}{second}')
            self.bus.publish(msg.child(M.INTENT, "ARB", {"route": route}))

        self.memory.write({"kind": "percept", "text": text,
                           "route": route, "novelty": percept["novelty"],
                           "valence_delta": percept["valence"]},
                          strength=mem_gain)

    # ---------------- 无外部刺激 ----------------
    def _handle_silence(self, t: float, pain: float) -> None:
        self.affect.step(instant_valence=-min(1.0, pain / PAIN_ACT))  # 痛感即负效价
        if pain < PAIN_ACT:
            return

        dname, dp = self.drives.dominant()
        action = SPONT_ACTION.get(dname, "自发行动")
        self.spontaneous += 1

        log(t, "SPONT",
            f"pain={pain:.2f} 主导={dname}  → {action}   ★ 内生，无任何外部输入")

        # 行动成功 → 驱力回落（稳态闭环），但要消耗能量
        self.drives.satisfy(dname, 0.60)
        self.drives.nudge("energy", -0.060)
        self.affect.step(instant_valence=+0.15, instant_arousal=0.5)

        # 自我状态回流：让它能说出自己的状态（规格 §9.3）
        self_state = {
            "drives": self.drives.snapshot(),
            "mood": self.affect.snapshot(),
            "pain": round(pain, 3),
            "dominant": dname,
            "style": self.affect.style_hint(),
        }
        utterance = self.express.speak_self_state(self_state)
        log(t, "META", f"自我状态回流 → L3：{utterance}")
        self.bus.publish(Msg(M.SELF_STATE, "LIFE",
                             payload=self_state).new_trace())

        # 空闲时未完成目标会自己浮上来 —— "惦记"
        g = self.goals.surface(threshold=0.60)
        if g and g.goal_id != self._surfaced_goal:
            self._surfaced_goal = g.goal_id
            log(t, "GOAL",
                f"未完成目标浮上意识（urgency={g.urgency:.2f}）：{g.intent}")

        self.memory.write({"kind": "spontaneous", "drive": dname,
                           "pain": round(pain, 3), "action": action},
                          strength=1.0 + 0.8 * max(0.0, -self.affect.valence))

    # ---------------- 心情变化播报 ----------------
    def note_mood(self, t: float) -> None:
        lab = self.affect.label()
        if lab != self._last_mood:
            self._last_mood = lab
            log(t, "AFFECT",
                f"心情 → {lab}  {self.affect.snapshot()}   "
                f"[调制] θ_reflex={self.affect.theta_reflex():.3f}  "
                f"记忆强度={self.affect.memory_write_strength():.2f}  "
                f"语气={self.affect.style_hint()}")


# ═══════════════════ 世界剧本 ═══════════════════
def world(tick: int, t: float) -> dict | None:
    # 第 1 幕：静默期。只有零星的环境噪音，且都不该被响应
    if tick < 150:
        if tick in (30, 90):
            return {"text": "远处餐盘碰撞", "speaker": "ambient"}
        if tick == 110:
            return {"text": "邻桌客人在说话", "speaker": "other"}
        return None

    # 第 2 幕：学习期。反复共现，建立 A→B 与 B→C
    if tick < 300:
        if tick % 10 == 0:
            return {"text": "嘀", "speaker": "owner", "teach": ("危险", 1.0)}
        if tick % 10 == 5:
            return {"text": "危险", "speaker": "owner", "teach": ("后退", 1.0)}
        return None

    # 第 3 幕：触发与消退。只给刺激，不给强化
    if tick == 320:
        return {"text": "这个房间的温度好像变低了", "speaker": "owner"}
    if tick == 340:
        return {"text": "嘀嘀嘀", "speaker": "owner"}
    if tick == 370:
        return {"text": "你刚才为什么会往后退", "speaker": "owner"}
    if tick == 420:
        # 同一句话第二次听到 —— 本地就够，不必再上云
        return {"text": "这个房间的温度好像变低了", "speaker": "owner"}
    if tick % 25 == 0:
        return {"text": "嘀", "speaker": "owner"}
    return None


# ═══════════════════ 主循环 ═══════════════════
def main() -> None:
    ap = argparse.ArgumentParser(description="数字生命 · 可运行内核")
    ap.add_argument("--ticks", type=int, default=450, help="模拟 tick 数（10 tick = 1 秒）")
    ap.add_argument("--realtime", action="store_true", help="按真实 10 Hz 节奏运行")
    ap.add_argument("--log", default="store/bus.jsonl", help="消息日志路径")
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    log_path = os.path.join(here, args.log)
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    if os.path.exists(log_path):
        os.remove(log_path)

    life = Life(log_path=log_path)
    life.clock.realtime = args.realtime

    print("=" * 78)
    print("数字生命 · 可运行内核      M0 总线 + 驱力场 + 情绪场 + 反射弧 + 门控")
    print(f"零模型依赖 · {HZ:.0f} Hz tick · 消息全走 JSON 总线 · 向量只传引用")
    print(f"时长 {args.ticks / HZ:.0f}s   消息日志 → {os.path.relpath(log_path, here)}")
    print("=" * 78)

    for _ in range(args.ticks):
        life.clock.advance()
        t = life.clock.t
        life.tick(world(life.clock.tick - 1, t))

        life.note_mood(t)

        # 关键节点主动播报
        if life.clock.tick == 260:
            n = life.reflex.second_order(factor=0.70, min_w=0.30)
            log(t, "CLOSURE",
                f"二阶条件反射：A→B 与 B→C 已成立，闭包新增 {n} 条链接")
            log(t, "L1", "当前权重 " + "  ".join(life.reflex.dump_links(6)))

        if life.clock.tick % 50 == 0:
            s = life.drives.snapshot()
            log(t, "DRIVE",
                f"energy={s['energy']} social={s['social']} "
                f"curiosity={s['curiosity']} safety={s['safety']}  "
                f"pain={life.drives.pain():.2f}")

    # ═══════════════ 收尾报告 ═══════════════
    print("-" * 78)
    print("运行结束 · 汇总")
    print("-" * 78)
    print(f"时钟      {life.clock.stats()}")
    print(f"总线      发布={life.bus.stats()['published']}  "
          f"丢弃={life.bus.stats()['dropped']}  "
          f"消息类型={len(life.bus.stats()['types'])} 种")
    print(f"驱力      越界次数={life.drives.pain_events}  "
          f"当前={life.drives.snapshot()}  pain={life.drives.pain():.2f}")
    print(f"情绪      {life.affect.snapshot()}  "
          f"峰值={life.affect.peak_valence:.3f}  谷值={life.affect.trough_valence:.3f}")
    print(f"回忆      写入={life.memory.stats()['episodes']} 条  "
          f"已遗忘={life.memory.stats()['forgotten']} 条  "
          f"平均活力={life.memory.stats()['avg_vitality']}")
    print(f"反射      {life.reflex.stats()}")
    print(f"          原型 {life.reflex.dump_protos()}")
    print(f"          权重 {life.reflex.dump_links(8)}")
    print(f"仲裁      分流={life.arbiter.stats()['routes']}")
    print(f"          上云比例 L4={life.arbiter.stats()['L4_ratio']:.1%}  "
          f"（本轮故意注入了全新问题；长期运行应是个位数）")
    print(f"行为      自发={life.spontaneous} 次  门控拦截={life.gated} 次  "
          f"教学={life._teach_count} 次")
    print(f"目标      {life.goals.stats()}")
    print("-" * 78)
    print("看点：")
    print("  1. 第 1 幕全程没有任何有效外部输入，但约 9 秒起它自己开始行动 —— 驱力驱动")
    print("  2. 两处噪音/旁人说话被门控拦下，只写记忆不出声 —— 不乱插嘴")
    print("  3. 第 2 幕 W 从 0 长到 0.98，第 3 幕停止强化后仍在下滑 —— 学会，也在遗忘")
    print("  4. probe '嘀' 时除'危险'外始终跟随'后退' —— 二阶条件反射，从没被直接教过")
    print("  5. 例行刺激(嘀)全部走 L1 零成本；只有全新话题才升到 L4 —— 这就是分层省下的钱")
    print("  6. 回忆有淘汰（已遗忘 > 0）—— 遗忘是特征不是 bug，不遗忘的系统无法抽象")
    print("=" * 78)

    life.bus.close()


if __name__ == "__main__":
    main()
