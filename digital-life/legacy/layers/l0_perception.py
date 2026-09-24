"""L0 感知编码 —— 占位实现，接口形状与真模型完全一致。

【替换点】把 Perceiver.perceive() 内部换成 0.5B 编码器：
    emb = encoder(audio_or_text)          # 一次前向
    heads = multi_head(encoder.hidden)    # 同一份 hidden state 挂 5 个 MLP
其余模块一行都不用改。

当前占位用字符 n-gram 哈希伪造嵌入，好处是零依赖、可离线验证整条链路。

铁律（规格 §7.3）：只出向量，绝不生成 token。
若改成让 0.5B 吐 JSON 字符串，延迟会从 20 ms 涨到 400 ms 以上，10 Hz 立刻不成立。
"""
from __future__ import annotations

import hashlib
import json
import math
import os

DIM = 256  # 占位维度；真模型用 1024 / 2048


def _bucket(s: str, dim: int) -> int:
    h = hashlib.blake2b(s.encode("utf-8"), digest_size=4).digest()
    return int.from_bytes(h, "big") % dim


def encode(text: str, dim: int = DIM) -> list[float]:
    """字符 1/2/3-gram 哈希 + L2 归一化。"""
    v = [0.0] * dim
    t = text.replace(" ", "")
    if not t:
        return v
    for n in (1, 2, 3):
        for i in range(len(t) - n + 1):
            v[_bucket(t[i:i + n], dim)] += 1.0
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b:
        return 0.0
    return sum(x * y for x, y in zip(a, b))


# ---------- head 4 的真实现：完整度锚点探针（§7.3） ----------
# 实测（nomic-embed-text-v1.5，2026-09-19）：完整句到「完整句质心」与「碎片质心」
# 的 cos 差稳定在 +0.09 ~ +0.12（完整）vs -0.18 ~ -0.22（碎片），gap ≈ 0.27，
# 远高于句间噪声。×6 拉满量程后可直接当门控信号用。
COMPLETE_FULL = ("今天天气很好。", "我昨天去公园散步了。",
                 "他明天要坐火车去上海。", "我喜欢在下雨天读书。")
COMPLETE_FRAG = ("呃那个", "嗯就是", "然后所以", "那个…嗯")
_COMPLETE_GAIN = 6.0


class LexiconAffect:
    """head 1/2 的**词典**实现：效价/唤醒由查表得出，不碰模型。

    词表来源：大连理工《情感词汇本体库》26,766 词（见 build_affect_lexicon.py
    文件头的来源与引用声明）。这一步是**词表的升级**，不是真编码 ——
    但它把效价/唤醒从「十几个字」升级到「两万词 × 强度 × 褒贬」，
    并且支持否定翻转与程度副词，是嵌入探针证伪之后最务实的一档。

    匹配：最长匹配（贪心，词长 2–6）；命中前 2 字内有否定词 → 效价翻转；
    前有程度副词 → 效价 ×1.5（封顶）。唤醒 = 各命中词唤醒度的最大值。
    无命中 → 返回 None，调用方退回内置小词表。
    """

    LEXICON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "affect_lexicon.json")
    # ⚠️ 否定/程度都按**紧邻后缀**判定（词根前 1–2 字），不能 any-in：
    #    否则「特别」里的「别」会把「沮丧」翻成正价（实测踩过）。
    NEG_1 = "不没无非未"
    NEG_2 = ("毫无", "并不", "从不", "从未", "毫不", "绝没有")
    DEG_1 = "很太超挺怪"
    DEG_2 = ("特别", "非常", "格外", "极其", "极为", "相当", "十分",
             "异常", "无比", "简直")
    MAXW = 6

    def __init__(self, path: str | None = None):
        self.lex: dict[str, tuple[float, float]] | None = None
        try:
            with open(path or self.LEXICON_PATH, encoding="utf-8") as f:
                data = json.load(f)
            self.lex = {w: (v, a) for w, (v, a) in data["lex"].items()}
        except Exception:
            self.lex = None          # 词典不在 → 静默退回小词表

    @property
    def available(self) -> bool:
        return self.lex is not None

    def score(self, text: str) -> tuple[float, float] | None:
        """→ (valence ∈ [-1,1], arousal ∈ [0,1])；无情感词命中时 None。"""
        if not self.lex:
            return None
        t = text.replace(" ", "")
        hits: list[tuple[float, float]] = []
        i = 0
        while i < len(t):
            matched = False
            for length in range(min(self.MAXW, len(t) - i), 1, -1):
                w = t[i:i + length]
                entry = self.lex.get(w)
                if entry is not None:
                    v, a = entry
                    pre = t[max(0, i - 2):i]
                    neg = (pre.endswith(self.NEG_2)
                           or (pre and pre[-1] in self.NEG_1))
                    if not neg and pre[-1:] == "别":
                        # 「别」只在句首/标点后才是祈使否定：
                        # 「别难过」翻转，「特别沮丧」不许（实测踩过）。
                        j = i - 1                    # 「别」的下标
                        neg = j == 0 or t[j - 1] in "，。！？、；：,.!? "
                    if neg:
                        v = -v                       # 否定 → 翻转
                    elif (pre.endswith(self.DEG_2)
                            or (pre and pre[-1] in self.DEG_1)):
                        v = max(-1.0, min(1.0, v * 1.5))   # 程度 → 加强
                    hits.append((v, a))
                    i += length
                    matched = True
                    break
            if not matched:
                i += 1
        if not hits:
            return None
        valence = sum(v for v, _ in hits) / len(hits)
        arousal = min(1.0, max(a for _, a in hits)
                      + 0.1 * sum(t.count(m) for m in "！!"))
        return max(-1.0, min(1.0, valence)), arousal


class AnchorHeads:
    """冻结嵌入上的**固定锚点探针**。

    形状就是规格 §7.3 说的"一份 hidden state 挂轻量头"的嵌入版：
    探针方向 = 一小把锚点句嵌入的质心，**不训练、纯查表** —— 和分类一样，
    裁量的尺子不许被被裁量者的利益塑造（骨头，不是肌肉）。

    ⚠️ 实测边界（同样 2026-09-19，必须如实写在这里）：
    valence / arousal 探针在 nomic 上**不可行** —— 三种构造
    （单字锚 / 句子锚质心 / 最小对质心）加上官方前缀，句级分辨力全部 ≤ 0.02，
    低于噪声。「这道菜真难吃」+0.001、「天气不错」-0.019。
    原因：nomic 是**检索**嵌入器，情感不是它线性可恢复的方向；
    真正的路是 §7.3 的可训练 head —— 那需要 hidden state，嵌入 API 拿不到。
    所以这两个 head 保留词表占位，**不画假曲线**（§20.2）。
    """

    def __init__(self, encoder):
        self.encoder = encoder
        self._ready = False
        self._cf: list[float] | None = None
        self._cr: list[float] | None = None
        self.error: str | None = None

    def _init(self) -> None:
        if self._ready or self.error:
            return
        try:
            full = [self.encoder(s) for s in COMPLETE_FULL]
            frag = [self.encoder(s) for s in COMPLETE_FRAG]
            if not all(full) or not all(frag):
                raise ValueError("锚点嵌入为空")
            d = len(full[0])
            self._cf = [sum(v[i] for v in full) / len(full) for i in range(d)]
            self._cr = [sum(v[i] for v in frag) / len(frag) for i in range(d)]
            self._ready = True
        except Exception as exc:            # 编码器连不上 → 退回词表
            self.error = f"{type(exc).__name__}: {exc}"

    def complete(self, emb: list[float]) -> float | None:
        """完整度 ∈ [-1, 1]；探针不可用时返回 None（调用方退回词表）。"""
        self._init()
        if not self._ready or self._cf is None or self._cr is None:
            return None
        raw = (sum(x * y for x, y in zip(emb, self._cf))
               - sum(x * y for x, y in zip(emb, self._cr)))
        return max(-1.0, min(1.0, raw * _COMPLETE_GAIN))


class Perceiver:
    """一次"前向"、多头输出。

    真实现里 5 个 head 共用同一份 hidden state，零额外前向开销。

    【接入真模型】传 `encoder=` 即可把字符 n-gram 换成真编码器：

        from organs.lmstudio import LMStudio
        lm = LMStudio()
        p = Perceiver(encoder=lambda t: lm.embed(t)["vectors"])

    换了 encoder 之后各 head 的真实来源（实测结论，2026-09-19）：
        head 0 嵌入    → 真（768 维，语义近邻，反射泛化成立）
        head 3 新颖度  → 真（语义级：同义改写不再算「新」）
        head 4 完整度  → 真（锚点探针，gap ≈ 0.27，见 AnchorHeads）
        head 1 效价 / head 2 唤醒 → **词典**（大连理工 26,766 词，见 LexiconAffect）
                         —— 嵌入探针实测不可行后的务实档；真路仍是
                         §7.3 可训练 head（需要 hidden state，嵌入 API 拿不到）

    ⚠️ encoder 契约：**吃字符串、吐向量**。它**不许生成 token**（§7.3）——
       这正是它和"表达层"的分界线。默认仍用零依赖的哈希占位，
       所以不接真模型时整条链路照跑不误（保持"能离线验证"）。
    """

    def __init__(self, dim: int = DIM, novelty_window: int = 200,
                 encoder=None):
        self.dim = dim
        self.novelty_window = novelty_window
        self.encoder = encoder      # None → 用模块级的 n-gram 哈希占位
        self._seen: list[list[float]] = []
        # 真 head 挂在冻结嵌入上；词表 head 是占位。heads=None 时全部走词表。
        self.heads = AnchorHeads(encoder) if encoder is not None else None
        # 效价/唤醒：先查 26k 词典，词典没命中再退回内置小词表
        self.affect = LexiconAffect()

    def _encode(self, text: str) -> tuple[list[float], int]:
        """返回 (向量, 维度)。真编码器的维度由模型决定，不是 DIM。"""
        if self.encoder is not None:
            v = self.encoder(text)
            if v:
                return list(v), len(v)
        return encode(text, self.dim), self.dim

    def perceive(self, text: str, speaker: str = "owner") -> dict:
        emb, dim = self._encode(text)

        # head 3: 新颖度 = 1 − 与最近记忆的最大相似度
        recent = self._seen[-self.novelty_window:]
        novelty = 1.0 - max((cosine(emb, s) for s in recent), default=0.0)

        self._seen.append(emb)
        if len(self._seen) > self.novelty_window:
            self._seen.pop(0)

        # head 4：语义完整度 —— 有锚点探针就用真的，探针挂了退回词表
        comp = self.heads.complete(emb) if self.heads is not None else None
        comp_src = "anchor" if comp is not None else "lexical"
        if comp is None:
            comp = self._complete(text)

        # head 1/2：效价/唤醒 —— 词典优先（26k 词），没命中退回内置小词表
        aff = self.affect.score(text) if self.affect.available else None
        if aff is not None:
            valence, arousal = aff
            va_src = "lexicon"
        else:
            valence = self._valence(text)
            arousal = self._arousal(text)
            va_src = "lexical"

        return {
            "text": text,
            "speaker": speaker,                       # owner / other / ambient
            "embedding_ref": f"vec://wm/{abs(hash(text)) & 0xffffffff:08x}",
            "embedding": emb,                         # 只在进程内传递，不进总线
            "dim": dim,
            "novelty": round(novelty, 3),
            "valence": round(valence, 3),              # head 1
            "arousal": round(arousal, 3),              # head 2
            "complete": round(comp, 3),                # head 4：语义完整度
            "head_src": {"complete": comp_src,         # 各 head 的真实来源
                         "valence": va_src, "arousal": va_src,
                         "embedding": "real" if self.encoder else "hash"},
        }

    # ---------- 各 head 的占位实现 ----------
    @staticmethod
    def _valence(t: str) -> float:
        neg = sum(w in t for w in ("不", "别", "坏", "烦", "痛", "怕", "错", "危险"))
        pos = sum(w in t for w in ("好", "谢", "喜欢", "开心", "对", "棒"))
        return max(-1.0, min(1.0, (pos - neg) * 0.4))

    @staticmethod
    def _arousal(t: str) -> float:
        em = sum(w in t for w in ("！", "!", "快", "急", "马上", "危险"))
        return min(1.0, 0.25 + 0.25 * em)

    @staticmethod
    def _complete(t: str) -> float:
        """句尾判定用：越长的句子越可能说完了。"""
        return min(1.0, len(t) / 12.0)
