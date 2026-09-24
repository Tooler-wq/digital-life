"""B 实验 · 第 1 步：构建句子池 + 让本地 9B 当标注员打效价分。

这是**器官侧的一次性脚本**（不是运行时代码）：它要回答的问题是——
「嵌入向量的线性探针到底能不能恢复效价？」（§7.3 可训练 head 的前置检验）

流程：
    1. 程序生成句子池：词典情感词模板（正面/负面/否定/程度）+ 手写口语 + 中性 filler
    2. 每句让 qwen3.5-9b 打效价分（-1..1，只输出 JSON）
    3. 存 store/valence_data.json —— 第 2 步（train_valence_probe.py）来训练

诚实约定：9B 标注本身是弱来源（§18.2），所以实验结论只拿它当**相对基准**
（线性探针 vs 词典头，谁跟 9B 更一致），不宣称"真值"。
"""
from __future__ import annotations

import json
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from layers.l0_perception import LexiconAffect
from organs.lmstudio import LMStudio

random.seed(42)

MODEL = "qwen2.5-coder-3b-instruct"   # ⚠️ 标注员实测：9B 是思考型（reasoning_content
                                      # 吃光 token、content 为空，~15s/句太慢）；
                                      # 3B coder 3.8s/句直出 JSON，偶越界 → 夹紧。
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "store", "valence_data.json")

# ---------- 手写口语（不来自词典，避免循环标注） ----------
HAND = [
    ("今天加班到十一点，方案还是被毙了", "neg"),
    ("地铁上抢到座了，一路睡到公司", "pos"),
    ("快递显示派送中，结果又是驿站代收", "neg"),
    ("楼下新开的面馆，味道比想象中好", "pos"),
    ("医生说复查结果一切正常", "pos"),
    ("手机屏幕摔碎了，维修要一千多", "neg"),
    ("周末把房间彻底收拾了一遍，看着舒服多了", "pos"),
    ("领导在会上把我上周的报告夸了一遍", "pos"),
    ("堵在高架上一个小时，一动不动", "neg"),
    ("养的绿萝终于长出新叶子了", "pos"),
    ("刚买的股票第二天就跌停", "neg"),
    ("老朋友十年没见，聊了一整晚", "pos"),
    ("体检报告有两项指标超标", "neg"),
    ("娃第一次自己系好了鞋带", "pos"),
    ("房租又涨了百分之十", "neg"),
    ("这段代码调了三天，终于跑通了", "pos"),
    ("刚洗的车开出去就赶上洒水车", "neg"),
    ("晚饭的糖醋排骨做得特别成功", "pos"),
    ("导师说我这学期进步很大", "pos"),
    ("行李箱在托运时被摔裂了", "neg"),
    ("这部电影票根比电影本身值钱", "neg"),
    ("雨天在家看书，猫在旁边打呼噜", "pos"),
    ("快递员把我名字天天念错", "neg"),
    ("马拉松跑完了，比去年快了八分钟", "pos"),
    ("家里灯泡一周坏了三个", "neg"),
    ("抽奖抽到了演唱会门票", "pos"),
    ("同事把他该做的活儿推给我", "neg"),
    ("公园的樱花开得正好", "pos"),
    ("闹钟没响，迟到被扣了全勤奖", "neg"),
    ("终于把欠了一个月的账还清了", "pos"),
    ("打印机在关键时刻又卡纸了", "neg"),
    ("手工课做的陶碗虽然歪，但是我捏的", "pos"),
    ("会议开到饭点还没结束", "neg"),
    ("小区门口新装的健身器材挺好用", "pos"),
    ("外卖送错单，投诉三天没人理", "neg"),
    ("今天风和日丽，适合出门走走", "pos"),
    ("钥匙锁在屋里，等开锁师傅等了两小时", "neg"),
    ("孩子考了全班前三", "pos"),
    ("笔记本又蓝屏了，文档没保存", "neg"),
    ("阳台种的小番茄结果了", "pos"),
]

NEUTRAL_NOUNS = ["会议", "文件", "表格", "地铁", "钥匙", "水杯", "笔记本",
                 "快递", "日历", "雨伞", "电梯", "走廊", "仓库", "图纸",
                 "信封", "站台", "书架", "抽屉", "货架", "邮筒"]


def build_pool() -> list[str]:
    la = LexiconAffect()
    lex = la.lex or {}
    pos_w = [w for w, (v, _) in lex.items() if v >= 0.5]
    neg_w = [w for w, (v, _) in lex.items() if v <= -0.5]
    random.shuffle(pos_w)
    random.shuffle(neg_w)

    pool: list[str] = []
    # ① 词典词模板（正面 / 负面各 45）
    for w in pos_w[:45]:
        pool.append(random.choice(["这件事让我%s", "今天%s", "感觉%s",
                                   "他显得很%s"]) % w)
    for w in neg_w[:45]:
        pool.append(random.choice(["这件事让我%s", "今天%s", "感觉%s",
                                   "他显得很%s"]) % w)
    # ② 否定 / 程度变换（各 30）
    for w in pos_w[:15] + neg_w[:15]:
        pool.append(random.choice(["一点都不%s", "这并不%s", "毫无%s"]))
    for w in pos_w[:15] + neg_w[:15]:
        pool.append(random.choice(["特别%s", "%s得不得了", "实在太%s了"]))
    # ③ 手写口语
    pool += [s for s, _ in HAND]
    # ④ 中性 filler
    for n in NEUTRAL_NOUNS:
        pool.append(random.choice(["%s在二楼", "我把%s带来了", "%s还没到",
                                   "关于%s的事明天再说"]) % n)
    # 去重保序
    seen, out = set(), []
    for s in pool:
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


PROMPT = ("给这句话里说话者的情绪效价打分：非常负面-1.0，非常正面+1.0，中性 0。"
          "只输出一行 JSON，格式 {\"v\": 数字}，不要解释。\n句子：")


def annotate(lm: LMStudio, sentences: list[str]) -> list[float | None]:
    labels: list[float | None] = []
    for k, s in enumerate(sentences):
        r = lm.chat(PROMPT + s, model=MODEL, max_tokens=40)
        txt = (r.get("text") or "")
        m = re.search(r'-?\d+\.?\d*', txt)
        labels.append(max(-1.0, min(1.0, float(m.group()))) if m else None)
        if (k + 1) % 20 == 0:
            ok = sum(1 for x in labels if x is not None)
            print(f"  标注 {k + 1}/{len(sentences)}（解析成功 {ok}）",
                  flush=True)
    return labels


def main() -> None:
    lm = LMStudio()
    assert lm.available(), "LM Studio 不在线"
    pool = build_pool()
    print(f"句子池 {len(pool)} 句，开始标注（{MODEL}）...")
    labels = annotate(lm, pool)
    ok = [(s, v) for s, v in zip(pool, labels) if v is not None]
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"model": MODEL, "data": ok}, f, ensure_ascii=False)
    print(f"完成：{len(ok)}/{len(pool)} 句拿到标签 → {OUT}")


if __name__ == "__main__":
    main()
