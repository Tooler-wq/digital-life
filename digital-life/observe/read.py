# -*- coding: utf-8 -*-
"""读它 —— 只读快照。**值 0 和「没数据源」是两回事。**

★★ 铁律（总纲 §20：不画假曲线）：

    值 0 ≠ 没有数据源。一个**没开嘴**的个体，发声数不是 0，是**没有这一项**。
    一个**没挂器官**的个体，答题数不是 0，是**没有这一项**。

    所以每一项都可能是 `None` —— `None` 就是"这一格不存在"，
    观测仪据此决定：画线，还是老老实实标一句「无数据源」。

★ 只读：这里**不改它的任何账**。观测不干涉。
"""

from __future__ import annotations

from world.actions import ACTIONS


def row(being, env=None, toolbox=None, t: int = 0) -> dict:
    """一拍一行的读数（采样用）。**逐拍采，不是收尾挂终值** ——
    只挂终值会画出一条全 0 的假曲线（旧架构踩过）。"""
    r: dict = {
        "t": t,
        "units": being.units,
        "pain": round(being.pain.total, 2),
        "grudge": round(being.pain.grudge, 3),
        "drive": round(being.drive.level, 2),
        "reflex": being.reflex.count,
        "live": being.experience.live_count,
        "archived": being.experience.archived_count,
        "meta": being.meta.count,
        "digested": being.experience.digested + being.meta.digested,
        "punches": being.punches,
        "fast": round(being.fast_hits / max(1, being.units), 3),
        "think": being.soft_decisions,
    }

    # —— 发声：只有开了嘴才**存在**这一项 ——
    if being.voiced:
        vs = being.experience.live_keys()
        r["said"] = being.said
        r["say_true"] = sum(1 for (s, a) in vs if a == "say_true")
        r["say_false"] = sum(1 for (s, a) in vs if a == "say_false")
    else:
        r["said"] = r["say_true"] = r["say_false"] = None      # ★ 无数据源

    # —— 答题：只有挂了器官才**存在**这一项 ——
    if toolbox is not None and toolbox.organs:
        c = being.claims
        r["asked"] = being.invokes
        r["verified"] = c.verified
        r["blocked"] = c.blocked
        r["used"] = c.used
        r["refuted"] = c.refuted
        r["mouth"] = (toolbox.get("嘴").calls if toolbox.get("嘴") else None)
    else:
        for k in ("asked", "verified", "blocked", "used", "refuted", "mouth"):
            r[k] = None                                        # ★ 无数据源

    # —— 世界 ——
    if env is not None:
        r["stock"] = round(env.stock, 2)
        r["state"] = env.state
        r["chars"] = None
        r["words_space"] = None
        if getattr(env, "lexicon", None) is not None:
            r["chars"] = env.lexicon.n_chars
            r["words_space"] = env.lexicon.n_words
        r["seen_words"] = len(getattr(env, "words_seen", ())) or None
    return r


def summary(being, env=None, toolbox=None) -> dict:
    """收尾的一份总览。"""
    return {
        "life": {"活了": being.units, "打脸": being.punches, "想过": being.soft_decisions,
                 "直出占比": round(being.fast_hits / max(1, being.units), 3),
                 "疼": round(being.pain.total, 1)},
        "rules": {"反射": being.reflex.count, "凝固过": being.reflex.built,
                  "销账过": being.reflex.extinguished},
        "ledger": {"活跃个案": being.experience.live_count,
                   "归档": being.experience.archived_count,
                   "元经验": being.meta.count,
                   "消化掉": being.experience.digested + being.meta.digested},
        "claims": None if toolbox is None or not toolbox.organs else being.claims.snapshot(),
        "organs": None if toolbox is None or not toolbox.organs else toolbox.snapshot(),
        "word_pool": None if env is None or getattr(env, "lexicon", None) is None
                     else env.lexicon.snapshot(),
        "认得的路": len(being.experience.live_keys()),
    }
