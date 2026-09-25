# -*- coding: utf-8 -*-
"""叫词 —— 世界对「它说出的那件事」的回应（S14）。

上一版（S6）它说出的是**自己的内在状态**（「我饿」），后果来自一张我们编的回声表
（`world/echo.py`）。那种"说"和生存是**两座孤岛** ——
审计（`docs/审计-什么写死了什么长出来.md`）把它点名为越界：

> **凡是对世界没有物理作用的行为，它的「后果」必然是我们编的。**

这一版它说出的是**一件关于世界的事**：一个「词」，一个东西的名字。
世界的回应只有一条 ——

    **它叫的那个东西，真的到场。**

而"叫了之后它是赚是亏"，不由这里给，由**那个东西的脾气**
（`world/lexicon.py` 里写死的物理常数）自己算：

    net_call = 脾气(叫来的词)[这一拍它要做的动作] − 脾气(原来的词)[这一拍它要做的动作]

★★ 所以这一版**没有往上加任何一个我们编的收益数**。只做了两件事：

    ① 把「说的内容」从内在状态换成**它自己见过的词**；
    ② 让世界的当下词真的被它说的那个替换掉。

剩下的（赚还是亏、要不要继续叫）全部由法则与疼自己走。
审计给出的药方前半句正是这个：**「说什么由它自己造的『词』决定」**。

★ 它改变了世界：叫来的词成为**当下这个词** —— 它自己的情境、它下一拍能看见的东西
  都跟着变。这是"说"第一次有**物理作用**，也是它第一次能用知识为自己换到东西
  （"知识换生存优势"的第一块砖）。

⚠️ 如实记两条边界：

    ① 世界点头之后继续走自己的路 —— 下一拍世界自己换词，叫来的东西就被覆盖了。
    ② 这一版做的是"**说什么**"；"说了会怎样"要等**真听者**（镜像个体）——
       那时后果才由**对方的账**给，而不是由物理常数给。
"""

from __future__ import annotations


def knows(word: str, lexicon=None) -> bool:
    """世界认不认得这个词。

    ★ 词表是**世界的**（`world/lexicon.py`）—— 它认得的，世界都认得；
      世界认得的，它不一定叫得出（叫不出没见过的，见 `Being._see_word`）。
    """
    if not word:
        return False
    if lexicon is not None:
        return lexicon.knows(word)
    from world.lexicon import WORDS_SET
    return word in WORDS_SET


def traits_of(word: str, lexicon=None) -> dict[str, float]:
    """这个词的脾气 —— 它对各个动作的净收益修正（世界的物理常数）。"""
    if lexicon is not None:
        return lexicon.mod_of_word(word)
    from world.lexicon import mod_of_word
    return mod_of_word(word)


def margin(old_word: str, new_word: str, action: str, lexicon=None) -> float:
    """叫了这一声，为它自己挣来（或亏掉）多少 —— 由法则算的**边际后果**。

    ★★ 这里不编任何一个数：词只改"法则的额外修正"，不改"拿到多少"，
       所以前后差分就是这一句话的**全部**因果贡献。

    ⚠️ 这是**独立复算**（不经过 `Environment`），专门给验收台用：
       它要是和 `Being` 记在账上的那一笔对不上，就是拆账错了。
    """
    t_new = traits_of(new_word, lexicon).get(action, 0.0)
    t_old = traits_of(old_word, lexicon).get(action, 0.0)
    return t_new - t_old
