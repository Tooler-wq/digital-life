"""把大连理工情感词汇本体 CSV 转成运行时词典（一次性的器官侧脚本）。

用法：
    python layers/build_affect_lexicon.py 情感词汇本体.csv

来源与许可（必须保留在本文件头）：
    大连理工大学信息检索研究室《情感词汇本体库》
    （徐琳宏,林鸿飞,潘宇,等.情感词汇本体的构造[J].情报学报,2008,27(2):180-185.）
    许可：学术研究用途免费（本项目为研究用途）；商业使用需联系 irlab@dlut.edu.cn。

列语义（实测自 CSV，不是猜的）：
    情感分类  21 小类码，首字母 P=正性情绪大类（乐/好）、N=负性（怒/哀/惧/恶/惊）
    强度      1–9
    极性      1=褒、2=贬、0=不褒不贬 —— ⚠️ 注意 0 ≠ 情感中性：
              「愤怒」极性 0 但它是负性情绪；正负要看分类首字母兜底。
    沮丧一行还带**辅助分类**（NJ 极性0 / NB 强度5 极性2）—— 取|max valence|那个义项。

产出 `layers/affect_lexicon.json`：{"词": [valence, arousal]}，运行时纯标准库加载。
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict

MAXLEN = 6          # 词典里最长词（截断用，不信任超长条目）
JUNK_POL = {"3.0", "5.0", "7.0"}   # 极性超出 {0,1,2} 的脏行，丢弃
NEUTRAL_DAMP = 0.7  # 极性=0 时靠 P/N 字母兜底的折扣（不如明确褒贬自信）


def _sense(rows: list[tuple[str, str, str, str]]) -> tuple[float, float]:
    """一个词的多个义项 → 取 |valence| 最大的那个（情感读法压过中性读法）。"""
    best = (0.0, 0.0)
    for _cat, inten, pol, _aux in rows:
        i = float(inten) / 9.0
        if pol == "1.0":
            sign = 1.0
        elif pol == "2.0":
            sign = -1.0
        else:
            sign = NEUTRAL_DAMP if _cat.startswith("P") else (
                -NEUTRAL_DAMP if _cat.startswith("N") else 0.0)
        v = sign * i
        if abs(v) > abs(best[0]):
            best = (v, i)
    return best


def main() -> None:
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    rows = list(csv.reader(open(sys.argv[1], encoding="utf-8")))[1:]
    by_word: dict[str, list[tuple[str, str, str, str]]] = defaultdict(list)
    skipped = 0
    for r in rows:
        if len(r) < 7:
            skipped += 1
            continue
        cat = r[4].strip()
        if not cat or cat[0] not in "PN":        # '1.0' 之类脏行
            skipped += 1
            continue
        pol = r[6].strip()
        if pol in JUNK_POL:
            skipped += 1
            continue
        word = r[0].strip()
        if not (1 < len(word) <= MAXLEN):        # 词典全是 ≥2 字词
            skipped += 1
            continue
        aux_cat = r[7].strip() if len(r) > 7 else ""
        aux_i = r[8].strip() if len(r) > 8 else ""
        aux_p = r[9].strip() if len(r) > 9 else ""
        by_word[word].append((cat, r[5].strip(), pol, ""))
        if aux_cat and aux_p not in ("", "0.0"):
            by_word[word].append((aux_cat, aux_i, aux_p, "aux"))

    lex = {}
    for word, senses in by_word.items():
        v, a = _sense(senses)
        if v == 0.0:
            continue                              # 没读出情感的条目不要
        lex[word] = [round(v, 2), round(a, 2)]

    out = {
        "source": "大连理工大学信息检索研究室《情感词汇本体库》"
                  "（徐琳宏,林鸿飞,潘宇,等.情感词汇本体的构造[J].情报学报,2008,27(2):180-185）"
                  " —— 学术用途；商业使用需联系 irlab@dlut.edu.cn",
        "format": "word -> [valence(-1..1), arousal(0..1)]；"
                  "valence=极性(或P/N字母兜底)×强度/9；arousal=强度/9；"
                  "多义项取|valence|最大者",
        "words": len(lex),
        "skipped_rows": skipped,
        "lex": dict(sorted(lex.items())),
    }
    import os
    dest = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "affect_lexicon.json")
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"词目 {out['words']} 条（跳过 {skipped} 行）→ {dest}"
          f"（{os.path.getsize(dest) // 1024} KB）")


if __name__ == "__main__":
    main()
