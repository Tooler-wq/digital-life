"""L3 表达层 —— 占位实现（模板生成）。

【替换点】把 Expressor.express() 内部换成 3B：
    intent → prompt(含 self_state + 召回记忆 + 人格叙事) → 3B 生成
必须支持 token 级中断（打断，规格 §8.6）。

当前占位用模板，好处是能看到"意图 JSON → 自然语言"这一步的形状。
注意它吃的是**结构化意图**，不是原始感知 —— 这是 L1/L2 与 L3 的分界。
"""
from __future__ import annotations


class Expressor:
    def __init__(self, persona: str = "一个刚开始学习世界的小东西"):
        self.persona = persona
        self.spoken = 0
        self.interrupted = 0

    def express(self, intent: dict, self_state: dict | None = None) -> str:
        """intent 是仲裁器给的意图 JSON。"""
        self.spoken += 1
        kind = intent.get("kind", "reply")
        text = intent.get("text", "")
        affect = (self_state or {}).get("mood", {}).get("label", "平静")
        style = (self_state or {}).get("style", "平稳")

        if kind == "reflex_echo":
            return f"（反射触发：{text}）"
        if kind == "spontaneous":
            return f"（{text}）"
        if kind == "meta":
            return f"（{text}）"
        return f"「{text}」  [语气:{style} 心情:{affect}]"

    def speak_self_state(self, self_state: dict) -> str:
        """元认知：说出自己的状态。这是最强的"像活的"信号。"""
        d = self_state.get("drives", {})
        mood = self_state.get("mood", {})
        pain = self_state.get("pain", 0.0)
        dom = self_state.get("dominant", "")
        if pain > 0.15:
            return (f"我有点不舒服（{mood.get('label')}）—— "
                    f"{dom} 缺得厉害。社交={d.get('social')} "
                    f"好奇={d.get('curiosity')} 安全={d.get('safety')}。")
        return f"我现在{mood.get('label')}，驱力都在舒适区里。"

    # ═══════════ §18：说出一个"我不确定" ═══════════
    def speak_pending(self, cand, self_state: dict | None = None) -> str:
        """主动开口求核实。

        ⚠️ 句式本身就是这一章的设计，不要"优化"成更自然的说法：

            ✗  程序式："400000 对吗？"
            ✓  活物式："我自己琢磨过 <问题>，我觉得是 <答案>，但没人跟我说过对不对。"

        区别在哪？前者是**求确认**，后者是**拥有一个信念并承认它的不确定性**。
        后者需要自我模型 —— 它得先知道自己有个看法，再知道自己对这个看法没底。
        这正是 §9.3 的自我状态回流第一次落到句子层面。

        用"我觉得"而不是"是"，用"没人跟我说过"而不是"我不知道" ——
        因为它的确有答案，缺的不是答案，是**证人**。
        """
        hedge = {"guess": "我自己琢磨出来的",
                 "weak_organ": f"{cand.source} 跟我说的，但那东西不太靠谱"
                 }.get(cand.origin, "我好像在哪听过")
        mood = (self_state or {}).get("mood", {}).get("label", "")
        soft = f"（我现在{mood}）" if mood and mood != "平静" else ""
        return (f"「{cand.query}」这件事 —— {hedge}，我觉得是「{cand.claim}」，"
                f"但没人跟我说过对不对{soft}。")

    def speak_taint_refusal(self, cand, text: str) -> str:
        """拒绝在一个未核实的前提上作答。

        这不是报错，是**承认自己脚下不牢**。程序会直接算下去。
        """
        return (f"「{text}」我得先等一下 —— 它要用到「{cand.claim}」，"
                f"而那是我自己猜的，还没人确认过。我不想在没坐实的地方往上搭。")

    def speak_weak_source(self, tool: str, query: str, claim: str,
                          self_state: dict | None = None) -> str:
        """答案来自一个不太靠谱的来源。**必须报出处。**

        ⚠️ 这三件事要同时说出来，少一件就退化：
            是谁说的    → hunch 跟我说的
            说了什么    → 我觉得是「……」
            可信度      → 但那东西不太靠谱，我不敢当准

        只说内容不说出处的后果很具体：听的人分不出这是**事实**还是
        **某处听来的**。而这恰恰是低可靠来源最危险的地方 ——
        它的问题不在它说错，在于**你从话本身看不出来它对不对**。
        """
        return (f"「{query}」—— {tool} 跟我说的，我觉得是「{claim}」，"
                f"但那东西不太靠谱，我不敢当准。")

    # ═══════════ §19：三档清晰度，必须听起来就不一样 ═══════════
    #
    # 一个东西说出来的话，必须能让人听出**它自己有多确定**。
    # 这三档的区别不是修辞，是**认知状态的直接外化**：
    #
    #   查到的  → "我用计算器算的，56088"        确定，有出处
    #   猜的    → "我猜是 546000，没有根据"       不确定，但有个说法
    #   不知道  → "这个我不知道"                  没有说法，就承认没有
    #
    # 程序（和小模型）最典型的失败模式是**把三档压成一档** ——
    # 用同样确定的语气，把猜测和不知道都包装成答案的样子。
    # 这就是用户说的"乱回答"。

    def speak_tool_result(self, tool: str, shown: str, exact: bool = False,
                          cost_ms: int = 0) -> str:
        """查到了。**说出处，而不只是说答案。**

        "用计算器算的"和"我猜的"必须听起来完全不同 ——
        因为它们的可信度完全不同，而人需要知道自己在听哪一种。
        程序从不自报出处，它对所有来源都用同一种语气。
        """
        src = f"{tool}给的（精确）" if exact else f"{tool}说的（不一定准）"
        speed = f"，{cost_ms}ms" if cost_ms else ""
        return f"{shown} —— {src}{speed}。"

    def speak_guess_marked(self, query: str, guess: str,
                           self_state: dict | None = None) -> str:
        """有个说法，但自己也不信它。**和 speak_pending 是两回事。**

            speak_pending  "我自己琢磨过的，我觉得是 X"  → 有**信念**，缺证人
            speak_guess     "我猜是 X，随口说的"          → 没信念，就是个说法

        前者值得留着、值得找机会核实；后者说完就该散。
        混为一谈的后果：它会把每一个随口一说的东西都当成信念来惦记，
        然后看起来又执着又絮叨。
        """
        mood = (self_state or {}).get("mood", {}).get("label", "")
        soft = f"（我现在{mood}）" if mood and mood != "平静" else ""
        return f"「{query}」啊……我猜是「{guess}」，随口说的，没有根据{soft}。"

    def speak_ignorance(self, query: str, reason: str = "",
                        self_state: dict | None = None) -> str:
        """**"我不知道。"** —— 这一章最要紧的一句话。

        ⚠️ 句式设计上有三条禁令，每一条都对应一种具体的退化：

          ✗ 不许道歉    "抱歉，我无法回答"     → 这是客服，不是自我陈述
          ✗ 不许补偿    "要不我帮你查查？"     → 同上，而且它可能真的查过了
          ✗ 不许软化    "这个嘛……可能是……"   → **这是最坏的一种**：
                                                 它把"不知道"又包装成了一个说法

        连"为什么不知道"都只说一半：知道自己为什么不知道可以说，
        但不必解释给谁听。

        为什么这么严？因为"不知道"是**唯一一种不会污染下游的输出**。
        它什么都不产生，所以什么都不会错。一旦给它加一层软着陆，
        它就会重新开始产生不可靠的东西 —— 那这一章就白做了。
        """
        mood = (self_state or {}).get("mood", {}).get("label", "")
        soft = f"（我现在{mood}）" if mood and mood != "平静" else ""
        why = f"{reason}，" if reason else ""
        return f"「{query}」—— {why}这个我不知道{soft}。"

    def stats(self) -> dict:
        return {"spoken": self.spoken, "interrupted": self.interrupted}
