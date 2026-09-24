# -*- coding: utf-8 -*-
"""world —— 规则 A：环境法则（写死的，不是经历）。

这里的一切都是"你给的"，不是"它长的"。
    稀缺、状态、不可逆     —— 三条机制，缺一即退化成空转（总纲 §5）
    动作的收益结构         —— 由世界给，不由个体定义

★ 边界：world 不评价个体对错，也不替个体做决定。
  它只负责"法则运行"，以及把运行结果如实交给个体。
"""

from .actions import ACTIONS, BASE_METABOLISM, SPEECH, net_of, spec_of
from .echo import answer, answer_of
from .environment import CAP, ENOUGH, PHASES, Environment
from .event import Event
from .factory import Factory
from .weather import WEATHERS, best_actions, hint_of, mod_of

__all__ = [
    "ACTIONS", "BASE_METABOLISM", "SPEECH", "net_of", "spec_of",
    "answer", "answer_of",
    "CAP", "ENOUGH", "PHASES", "Environment",
    "Event", "Factory",
    "WEATHERS", "best_actions", "hint_of", "mod_of",
]
