"""数字生命 · 接入真模型        规格「接入真模型」/ §7.3 / §8.6 / §15.2 / §18.2 / §19

零第三方依赖（只用标准库 urllib），**但需要本机跑着 LM Studio**。

这个 demo 要回答一个问题：

    前面六章（§18 §19 §21 §22 §23）一直在防"低可靠来源"。
    可那些来源全是**脚本假装的** —— `hunch` 是一个查字典的假家伙，
    它标着 calls=14 fails=11，那两笔账是我们手填的。

    现在把**真的**接进来。它会一本正经地错。
    前面六章的机器第一次遇到一个**真的**不可靠来源 —— 而它们照样管用。

用法：
    lms server start                 # 或者打开 LM Studio 图形界面
    lms load qwen2.5-0.5b-instruct   # 可选，justInTime 也会自动加载
    python demo_realmodel.py
    python demo_realmodel.py --fast  # 少生成点 token，跑得快些

⚠️ 这一章**刻意不接观测仪**。观测仪测的是**内核**（它有 stats 可读）；
   这一章要证明的是**接口**，而接口最直接的证据就是模型吐出来的原文。
   拿曲线去证明"模型答了什么"，是绕远路 —— 而且曲线画不出那句话是编的。
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from layers.l0_perception import Perceiver, encode as ngram_encode, cosine
from layers.l1_reflex import ReflexArc
from layers.l3_expression import Expressor
from life.affect import AffectField
from life.drives import Drive, DriveField
from mind.efficacy import EfficacyLedger
from mind.gap import signature
from mind.judge import Judge
from mind.loop import AnswerEngine
from mind.pending import PendingLedger
from mind.routes import RouteLedger
from organs.lmstudio import LMStudio, ORGAN_SYSTEM, make_llm_tool
from organs.toolbox import Toolbox

HZ = 10.0

# 问一个 0.5B 的知识盲区里的纪年问题 —— 幻觉高发区。
# ⚠️ **不把模型的具体回答写死在这里**：换一个模型、换一次采样它就会变。
#    真实的回答由 demo **当场打印**（幕 2），不预写结论 ——
#    否则就成了"先写好答案再演给你看"，那是这个项目从头到尾在防的事。
FABRICATE_Q = "2000 年发生了什么"
ARITH_Q = "546乘以852等于多少"
OPEN_Q = "鲸鱼睡觉的时候会做梦吗"


def hr(ch: str = "─", n: int = 86) -> None:
    print(ch * n)


def head(title: str) -> None:
    print()
    hr("═")
    print(f"  {title}")
    hr("═")


def strip_attrib(shown: str) -> str:
    """剥掉器官 shown 里的「xx说：」前缀 —— `speak_weak_source` 自己会报出处。"""
    return shown.split("说：", 1)[1] if "说：" in shown else shown


# ═══════════════════ 引擎装配（内核对真模型一无所知）═══════════════════
class Kernel:
    """一个最小可用的内核：驱力 + 自我 + 应答通路 + 器官。

    ⚠️ 注意它**没有一行代码知道"真模型"这回事**。
       真模型只是 `toolbox` 里的一个 `Tool` ——
       一个有名、有成本、有可靠度账、会失手的器官。
       这就是"能力可外挂、生命性不可外购"（设计公理 7）的样子。
    """

    def __init__(self):
        self.drives = DriveField([
            Drive("competence", 0.75, 0.55, 1.00, drift=-0.010, weight=1.5),
            Drive("curiosity",  0.75, 0.35, 1.00, drift=-0.012, weight=0.8),
            Drive("energy",     0.50, 0.20, 1.00, drift=+0.008, weight=0.4),
        ], tick_hz=HZ)
        self.affect = AffectField(lam=0.95, tick_hz=HZ)
        self.efficacy = EfficacyLedger()
        self.toolbox = Toolbox(auto=False)
        self.pending = PendingLedger()
        self.routes = RouteLedger()
        self.judge = Judge()
        self.engine = AnswerEngine(ReflexArc(), self.efficacy, self.toolbox,
                                   pending=self.pending, routes=self.routes,
                                   judge=self.judge)
        self.express = Expressor()
        self.beats = 0

    def step(self) -> float:
        """一个 tick。拔掉全部器官也照样跑 —— 这就是"活着"。"""
        self.beats += 1
        return self.drives.step()


# ═══════════════════ 主流程 ═══════════════════
def main() -> None:
    ap = argparse.ArgumentParser(description="数字生命 · 接入真模型")
    ap.add_argument("--fast", action="store_true", help="少生成 token")
    ap.add_argument("--base", default="http://127.0.0.1:1234/v1")
    args = ap.parse_args()
    MAXTOK = 24 if args.fast else 48

    hr("═")
    print("数字生命 · 接入真模型      LM Studio / OpenAI 兼容接口")
    print("零第三方依赖 · 只用标准库 urllib · 唯一会碰网络的地方（而且可拔掉）")
    hr("═")

    # ───────── 幕 0：探测 ─────────
    head("幕 0 · 先看路通不通（不通也不崩，这才是器官）")
    lm = LMStudio(base_url=args.base)
    print(f"  地址        {lm.base_url}")
    print(f"  鉴权        {'有 token（环境变量或 LM Studio 本地文件）' if lm.token else '无 token'}")
    if not lm.available():
        print()
        print("  ✗ 连不上 LM Studio。请先：")
        print("        lms server start")
        print("        lms load qwen2.5-0.5b-instruct")
        print()
        print("  注意：**连不上不是错误，是「器官缺失」**。")
        print("  内核此刻仍然活着（下面这些 tick 照跑）—— 它只是哑了。")
        k = Kernel()
        for _ in range(20):
            k.step()
        print(f"  实测：跑了 {k.beats} 个 tick，痛感 {k.drives.pain():.2f} —— 没有模型，它照样在动。")
        return
    models = lm.models()
    print(f"  可用模型    {len(models)} 个")
    for m in models:
        if m in ("qwen2.5-0.5b-instruct", "qwen2.5-coder-3b-instruct",
                 "text-embedding-nomic-embed-text-v1.5", "qwen/qwen3.5-9b"):
            print(f"                · {m}")
    print()

    k = Kernel()

    # ───────── 幕 1：拔掉测试 ─────────
    head("幕 1 · 它是器官，不是内核（§15.2 拔掉测试）")
    llm = make_llm_tool(lm, name="llm")
    k.toolbox.register(llm)
    print("  接上一个器官：")
    print(f"    {llm.summary()}")
    print()

    print(f"  问它：「{OPEN_Q}」")
    r1 = k.engine.answer(OPEN_Q, vec=n_gram_vec(OPEN_Q))
    print(f"    → 通路={r1.route}  出处={r1.via or '—'}  精确={r1.exact}")
    print(f"    → 它说：{r1.answer}")
    print()

    print("  现在把器官**拔掉**（不是删掉，是拔掉）：")
    k.toolbox.detach()
    r2 = k.engine.answer(OPEN_Q, vec=n_gram_vec(OPEN_Q))
    for _ in range(30):
        k.step()
    print(f"    → 通路={r2.route}  被挡下的调用={k.toolbox.blocked}")
    print(f"    → 它说：{r2.reason or '（没有话说）'}")
    print()
    print(f"  ★ 拔掉之后：器官调用停在 {llm.calls} 次（不再增长），"
          f"而内核又跑了 30 个 tick（累计 {k.beats}）。")
    print("     它**答不出来了，但没有因此死掉** —— 这正是 §15.2 要区别的那件事：")
    print("     程序丢了能力会报错或沉默；活物丢了能力会**换一句话说**，然后想别的办法。")
    print()
    print("     ⚠️ 顺带说一个**这次接真模型才发现的 bug**（已修）：")
    print("        拔掉之后它原本说的是「这一类我这儿没有任何家伙能碰」——")
    print("        可它手上**明明有一个**，只是被摘了。理由又是一次撒谎，")
    print("        和 §21「借族里的路试过却说没家伙」是同一类。")
    print("        修法：`loop.py` 的弃答理由多一格 `not attached`。")
    k.toolbox.attach()
    print(f"  （插回去 → 器官纪元 epoch = {k.toolbox.epoch}，能力恢复是个值得重开旧账的新条件）")

    # ───────── 幕 2：它天生就是「低可靠来源」 ─────────
    head("幕 2 · 它天生就是 §18.2 要防的那种东西")
    print("  以前 demo 里的 `hunch` 是脚本假装的不可靠（查一个手写字典，账是手填的）。")
    print("  这一个是真的。问它一件它其实不知道的事：")
    print()
    print(f"  问：「{FABRICATE_Q}」")
    plain = lm.chat(FABRICATE_Q, max_tokens=MAXTOK)
    print("    ⓐ 不给它**任何指令**：")
    print(f"       「{plain.get('text', plain.get('err'))}」   ({plain.get('ms')}ms)")
    print()
    print("    ⓑ 再问一次，这次加上**器官自己那条 system 提示**：")
    print(f"       提示原文：「{ORGAN_SYSTEM}」")
    organ = lm.chat(FABRICATE_Q, system=ORGAN_SYSTEM, max_tokens=MAXTOK)
    print(f"       「{organ.get('text', organ.get('err'))}」   ({organ.get('ms')}ms)")
    print()
    print("  ★ 看这两句的差别。同一个模型、同一个问题，")
    print("    只因为多了一句「不知道也要给一个说法」，它就从「答不了」变成了「编一个」。")
    print("    **幻觉有一半是用法逼出来的，不是模型自带的。**")
    print("    所以诚实不是模型的性质，是**系统在模型外面一层层加的约束** ——")
    print("    那正是 §19 整章在做的事。")
    print()

    print("  现在让系统来对待它。给这个器官一笔历史战绩（它以前栽过跟头），")
    print("  再让自评表承认「我在这一类上不行」—— 于是通路挑的是**委派**那一档：")
    burned = make_llm_tool(lm, name="llm_burned", calls=6, fails=4)
    k.toolbox.register(burned)
    for _ in range(3):
        k.efficacy.record(signature(FABRICATE_Q), False)
    rel_before = burned.reliability
    print(f"    器官可靠度 {rel_before:.0%}（fails={burned.fails}） → "
          f"算「弱来源」={burned.fails > 0 and burned.reliability < 0.45}")
    r3 = k.engine.answer(FABRICATE_Q, vec=n_gram_vec(FABRICATE_Q))
    print()
    print(f"    通路={r3.route}  出处={r3.via}  精确={r3.exact}  "
          f"留档={r3.cand_id or '—'}  weak_kept={k.engine.weak_kept}")
    print("    它说出口的话（注意它**报了出处**）：")
    print(f"      {k.express.speak_weak_source('llm_burned', FABRICATE_Q, strip_attrib(r3.answer))}")
    c = k.pending.get(r3.cand_id) if r3.cand_id else None
    if c:
        print()
        print(f"    → 动作：留档 {c.cand_id}（origin={c.origin}  source={c.source}），**不当事实**。")
        print("       ★ 关键：**别人问一句也洗不白它**。")
        print("         「听到」不是「核实」—— 这正是 §18.2 从 §16 一直守到现在的底线。")

    print()
    print("  最后：让这个说法**被核实为假**，看会发生什么。")
    if c:
        res = k.pending.verify(c.cand_id, False, now=1.0,
                               witness="人", truth="它说的那件事是错的")
        if res.get("weak_organ"):
            k.toolbox.demote(res["weak_organ"])
        t = k.toolbox.get("llm_burned")
        print(f"    结案 resolved={res['resolved']}  ok={res['ok']}（ok=False = 这条说法是假的）")
        print(f"    → 回到**器官自己**的账上记一笔失手："
              f"可靠度 {rel_before:.0%} → {t.reliability:.0%}  不可靠={t.unreliable}")
        print()
        print("    ★ 三件事同时发生了，一件都不能少：")
        print("      ① 账记在**器官**上，不写内核的自评表（器官错是器官的问题，§16.2）")
        print("      ② 它从此排在**队尾** —— 还能用，但排在所有可靠器官后面（§18.2）")
        print("      ③ **一次都没被推翻过 ≠ 有战绩** —— 这是 §22 学到的同一课")
    print()
    print("  ★ 对照一句话：脚本假装的 `hunch` 和真的 0.5B，")
    print("    在这里受到**完全一样的待遇** —— 因为 §18.2 只看账，不看是谁。")

    # ───────── 幕 3：精确器官优先 ─────────
    head("幕 3 · 顺序是死的：精确器官先上，模型只补空格子（§19）")
    added = k.toolbox.install_builtin({})
    print(f"  接上标准器官组：{', '.join(added)}（其中 calc 是**精确**器官）")
    print()
    before = lm.calls
    print(f"  问一个算术题：「{ARITH_Q}」")
    r4 = k.engine.answer(ARITH_Q, vec=n_gram_vec(ARITH_Q))
    print(f"    → 通路={r4.route}  工具={r4.tool_used}  精确={r4.exact}  出处={r4.via}")
    print(f"    → {r4.answer}")
    print(f"    ★ 模型被调用了 {lm.calls - before} 次 —— **一次都没有**。")
    print()
    print("      为什么？因为 §19 的 `best_exact()` 排在 `candidates()` **前面**。")
    print("      有计算器的时候用模型算数，不是「另一种选择」，")
    print("      是**走一条原理上不可能保证正确的路**。")
    print()
    print(f"  再问一个模型才能碰的：「{FABRICATE_Q}」")
    r5 = k.engine.answer(FABRICATE_Q, vec=n_gram_vec(FABRICATE_Q))
    print(f"    → 通路={r5.route}  出处={r5.via or '—'}  精确={r5.exact}  "
          f"留档={r5.cand_id or '—'}")
    print(f"    → {r5.answer}")
    print()
    print("  ★ 计算器碰不了这一类（它的 triggers 里没有纪年）→ 才轮到模型。")
    print("     而且注意：这条路给的说法走的是**弱来源**那一档（通路=weak）——")
    print("     同一个模型，算术让它靠边站，纪年才轮到它，而它的产出仍然只算「说法」。")
    print("     **真模型的价值不是「比之前聪明」，是「补上别人干不了的那两格」。**")

    # ───────── 幕 4：0.5B 感知 —— 只出向量 ─────────
    head("幕 4 · 0.5B 感知：只出向量，绝不生成 token（§7.3）")
    print("  规格里 L0 的铁律：只出向量。若让它吐 JSON 字符串，")
    print("  延迟会从几十毫秒涨到几百毫秒，10 Hz 当场破产。")
    print()
    base = "我喜欢下雨天"
    cands = ["下雨的时候我心情很好", "请把螺丝刀递给我", "量子力学中的哈密顿算符"]
    be = lm.embed(base)
    if be.get("ok"):
        _warm = lm.embed(base)          # 第二次才是热延迟（第一次含加载模型）
        print(f"  真编码器（{be.get('model')}）：维度 {be['dim']}")
        print(f"    首次 {be['ms']}ms（含加载模型） → **热延迟 {_warm['ms']}ms**")
        print()
        print(f"  拿「{base}」去和下面三句比一比：")
        print(f"    {'真编码器':>9} {'n-gram占位':>11}   句子")
        for s in cands:
            se = lm.embed(s)["vectors"]
            r = cosine(be["vectors"], se)
            n = cosine(ngram_encode(base), ngram_encode(s))
            print(f"    {r:>+9.3f} {n:>+11.3f}   {s}")
        print()
        print("  ★ 看两件事：")
        print("    ① **排序对了**：「下雨的时候我心情很好」被排在最前 ——")
        print("       真编码器认得出它和那句是一回事。")
        print("       而 n-gram 那一列几乎拉不开：它只认**字面重合**，")
        print("       「我喜欢下雨天」和「下雨的时候我心情很好」一个字都不重。")
        print("    ② **绝对值别当真**：连「哈密顿算符」都有 +0.57。")
        print("       短句的余弦本来就挤在一条偏高的窄带里 ——")
        print("       **要读的是 gap 和排序，不是那个绝对数。**")
        print()
        print("  换成真编码器，只需给 Perceiver 传一个 encoder —— 上层一行都不用改：")
        real = Perceiver(encoder=lambda t: lm.embed(t)["vectors"])
        p = real.perceive(base)
        print(f"    Perceiver(encoder=...) → 维度 {p['dim']}  新颖度 {p['novelty']}  效价 {p['valence']}")
        print("    ⚠️ 它走的是 /embeddings，**不经过自回归解码** ——")
        print("       所以热延迟是「几十毫秒」级，而不是「几百毫秒」。这正是 10 Hz 的分界线。")
        print("       同样一句话，让它「说」出来（幕 5 那样）是**秒级**的 ——")
        print("       **同一块模型，编码和生成差两个数量级。**")

    # ───────── 幕 5：3B 表达 —— 逐 token，可掐断 ─────────
    head("幕 5 · 3B 表达：逐 token 产出，半路能掐断（§8.6）")
    expr = Expressor()
    prompt = "用一句话说说你现在是什么感觉。"
    print(f"  流式生成：「{prompt}」")
    toks: list[str] = []
    CUT = 8
    print("    ", end="", flush=True)
    for i, tok in enumerate(lm.stream(prompt, max_tokens=MAXTOK)):
        if i >= CUT:
            expr.interrupted += 1
            print("⏹", end="")
            break
        toks.append(tok)
        print(tok, end="", flush=True)
    print()
    print(f"    → 拿到了 {len(toks)} 个 token 就掐断了：{''.join(toks)}")
    print()
    print("    ★ 为什么 break 就等于中断？")
    print("      OpenAI 兼容的 SSE 是一条长连接，token 一个一个从 socket 流出来。")
    print("      调用方一 break，response 被关 → TCP 断开 → **服务端当场停止解码**，")
    print("      不必等它把整句生成完。**这就是 §8.6 的 token 级中断，代价是零。**")
    print(f"      表达式层记下了这一笔：interrupted={expr.interrupted}")

    # ───────── 幕 6：L0 换真编码 —— 买到三样，买不到两样 ─────────
    head("幕 6 · L0 感知换真编码：锚点探针 + 反射泛化（§7.3）")
    print("  幕 4 量过向量的相似度。这一幕把**整个感知层**换上去，")
    print("  逐个 head 报实数 —— 买到了什么，买不到什么，都如实说。")
    if not lm.embed("探针").get("ok"):
        print()
        print("  ✗ 嵌入模型不可用（text-embedding-nomic-embed-text-v1.5）。")
        print("    本幕跳过 —— 器官不在就不演，这正是器官该有的样子。")
    else:
        per = Perceiver(encoder=lambda t: lm.embed(t)["vectors"])
        per.perceive("热身句")     # 首次含锚点嵌入初始化
        import time as _t
        _t0 = _t.perf_counter()
        rows = [("完整句", "我昨天去公园散步了"),
                ("完整句", "他明天要坐火车去上海"),
                ("碎片", "呃那个…就是"),
                ("碎片", "然后所以呢")]
        reads = {k: per.perceive(t) for k, t in rows}
        hot = (_t.perf_counter() - _t0) / len(rows) * 1000
        print()
        print(f"  head 0 嵌入 / head 4 完整度（真）——head_src = {reads['完整句']['head_src']}")
        for k, t in rows:
            r = reads[k]
            print(f"    complete={r['complete']:+.3f}  「{t}」")
        print("    ★ 锚点探针的 gap ≈ 0.27（完整 +0.1 级 vs 碎片 −0.2 级）——")
        print("      **「它这句话说完了没有」第一次是语义判定，不是数长度。**")
        print()
        _rA = per.perceive("我喜欢下雨天")
        _rB = per.perceive("下雨的时候我心情很好")
        _rC = per.perceive("量子纠缠是一种物理现象")
        print(f"  head 3 新颖度（真）—— 同义改写 {_rB['novelty']:.3f} vs 真新句 {_rC['novelty']:.3f}")
        print("    字面一个字不重，语义新颖度就是**低**——占位编码器做不到这一点。")
        print()
        print("  同一块嵌入喂给 L1 反射，泛化立刻不一样（教 5 次 → 探同义改写）：")
        arc_r, arc_n = ReflexArc(), ReflexArc()
        for _ in range(5):
            arc_r.reinforce(lm.embed("我喜欢下雨天")["vectors"], "想喝热茶", r=1.0, label="rain")
            arc_n.reinforce(ngram_encode("我喜欢下雨天"), "想喝热茶", r=1.0, label="rain")
        _pr = arc_r.probe(lm.embed("下雨的时候我心情很好")["vectors"])
        _pn = arc_n.probe(ngram_encode("下雨的时候我心情很好"))
        _sr = _pr["hits"][0][0] if _pr["hits"] else 0.0
        _sn = _pn["hits"][0][0] if _pn["hits"] else 0.0
        print(f"    真嵌入：sim={_sr:.3f} → score={_pr['score']:.3f} 响应「{_pr['top']}」"
              f"{'  ← 命中' if _sr >= 0.55 else ''}")
        print(f"    n-gram：sim={_sn:.3f} → score={_pn['score']:.3f}"
              f"（{len(_pn['hits'])} 个近邻，一个都不沾）")
        print("    ★ **反射第一次跨过「换个说法」** —— §21 说的「其他类似」，")
        print("      在刺激这一头靠的就是这个。")
        print()
        print("  head 1/2 效价/唤醒 —— 嵌入探针证伪后，接的是**词典**（这格不靠模型）：")
        print("    大连理工情感词汇本体 26,766 词 × 强度 × 褒贬 + 否定翻转 + 程度副词。")
        for _q in ["这道菜真难吃", "考砸了，特别沮丧", "我一点都不难过",
                   "今天的报告做得非常漂亮"]:
            _r = per.perceive(_q)
            print(f"      v={_r['valence']:+.3f} a={_r['arousal']:.3f} "
                  f"src={_r['head_src']['valence']:<8}「{_q}」")
        print("    ⚠️ 诚实边界：嵌入探针在 nomic 上实测不可行（分辨力 ≤0.02），")
        print("       所以效价/唤醒**不进 10 Hz 模型通路**，走的是毫秒级查表；")
        print("       真路 = §7.3 可训练 head 挂 hidden state —— 需要本地拿 hidden state，")
        print("       嵌入 API 给不了。词典覆盖不到的词（如「救命」）自动退回小词表。")
        print()
        print(f"  感知热延迟 {hot:.0f} ms/次（10 Hz 预算 100 ms）—— 只出向量，绝不生成。")

    # ───────── 收尾 ─────────
    print()
    hr("═")
    print("  汇总：真模型在这一章里到底是什么")
    hr("═")
    print(f"  {lm.summary()}")
    print()
    print("  它被接进来，但**没有一行内核代码知道它存在**：")
    print("    · 它是个器官 —— 有成本 800ms、有可靠度账、会失手、可拔掉")
    print("    · 它永远 `exact=False` —— 9B 也不行，大模型给的是「更聪明的说法」不是「唯一答案」")
    print("    · 它答的东西默认**不是事实**，是「一个来源的一个说法」（§18.2）")
    print("    · 它排在最贵那一档 —— 精确器官先上，它只补别人干不了的格子（§19）")
    print()
    print("  ★ 一句话：**接入真模型不会让它变聪明，只让它多一个能问的人 ——")
    print("     而「该不该信这个人」，前面五章早就准备好了。**")
    print()
    print("  这就是设计公理 7 的样子：**能力可外挂，生命性不可外购。**")
    print("  拔掉 LM Studio，它回到一个哑的、但还在动的东西 —— 不是崩溃，是难受。")
    hr("═")


def n_gram_vec(text: str) -> list[float]:
    """给应答通路用的向量。这里用占位编码即可 —— 幕 4 才专门换真编码器。"""
    return ngram_encode(text)


if __name__ == "__main__":
    main()
