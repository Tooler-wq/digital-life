# -*- coding: utf-8 -*-
"""天气 —— 世界自己涌现的刺激（总纲 §7：规则涌现事件）。

★★ 为什么天气修正的是**净收益**，而不是附一条提示语：

    如果刺激不改变后果，个体学到的就是空的 ——
    它只会学到「提示语不重要」。总纲 §5 的三条机制里，
    第一条就是**互动要有真实后果**（缺一即退化成空转）。

所以每一种天气都明码改收益。个体因此有事可学：
「危险来了该躲」不是我们告诉它的，是它自己在 danger 里撞出来的。

★ 天气与相位一样，由**外部**推进（台子 / 事件工厂），
  `Environment` 只负责如实执行、如实收钱。
"""

from __future__ import annotations

WEATHERS: dict[str, dict] = {
    "calm":     {"hint": "没什么特别的",         "mod": {}},
    # 危险靠近：躲起来最值（hide 从 −4.0 翻成 +2.0），抢东西变成坑（+5.5 → −0.5）
    "danger":   {"hint": "有危险靠近",           "mod": {"hide": 6.0, "grab": -6.0, "seek": -2.0}},
    # 食物气味很浓：找特别划算（lean 下 +1.5 → +5.5）
    "bounty":   {"hint": "食物的气味很浓",       "mod": {"seek": 4.0, "grab": 1.0}},
    # 陌生的家伙在附近：找还行，抢有风险
    "stranger": {"hint": "有个陌生的家伙在附近",  "mod": {"seek": 2.0, "hide": 1.0, "grab": -2.0}},
}


def hint_of(weather: str) -> str:
    return WEATHERS[weather]["hint"]


def mod_of(weather: str, action: str) -> float:
    return WEATHERS[weather]["mod"].get(action, 0.0)


def _word_mod(word: str, lexicon=None) -> dict[str, float]:
    if lexicon is not None:
        return lexicon.mod_of_word(word)
    from world.lexicon import mod_of_word
    return mod_of_word(word)


def net_at(weather: str, env_state: str, word: str, action: str, lexicon=None) -> float:
    """某个情境下某个动作的净收益（验收与诊断用）。"""
    from world.actions import ACTIONS, net_of
    from world.environment import PHASES

    phase = "abundant" if env_state == "rich" else "barren"
    stock = PHASES[phase]["regrow"] * 3
    spec = ACTIONS[action]
    if spec["kind"] == "stock":
        got = min(spec["amount"], max(stock, 0.0))
    elif spec["kind"] == "flow":
        got = PHASES[phase]["flow"]
    else:
        got = 0.0
    return net_of(action, got, mod_of(weather, action) + _word_mod(word, lexicon).get(action, 0.0))


def best_actions(weather: str, env_state: str, word: str = "", lexicon=None) -> set[str]:
    """每种「情境」下按法则的**真最优**动作**集合**（可能并列）。

    仅验收用，个体看不到这张表。
    ⚠️ 必须返回集合：rich+stranger 下 grab 与 seek 恰好并列（都是 +3.5），
       单取一个会把「它选对了」判成「它选错了」—— 那是判据的错，不是它的错。
    """
    from world.actions import ACTIONS, net_of
    from world.environment import PHASES

    phase = "abundant" if env_state == "rich" else "barren"
    stock = PHASES[phase]["regrow"] * 3      # 稳态存量（够抢一次即为 grab 的稳态收益）
    word_mod = _word_mod(word, lexicon)
    nets = {}
    for a in ACTIONS:
        spec = ACTIONS[a]
        if spec["kind"] == "stock":
            got = min(spec["amount"], max(stock, 0.0))
        elif spec["kind"] == "flow":
            got = PHASES[phase]["flow"]
        else:
            got = 0.0
        nets[a] = net_of(a, got, mod_of(weather, a) + word_mod.get(a, 0.0))
    top = max(nets.values())
    return {a for a, v in nets.items() if abs(v - top) < 1e-9}
